import Foundation
import UIKit
import Display
import SwiftSignalKit
import Postbox
import TelegramCore
import AccountContext
import TelegramPresentationData
import SGSimpleSettings
import SGStrings

enum AyuGramPluginFailure {
    case plugin(String)
    case engine(String)
    case forgery([String])

    var text: String {
        switch self {
        case let .plugin(text):
            return text
        case let .engine(text):
            return "The Python engine is unavailable: " + text
        case let .forgery(names):
            return "The plugin builds fake gifts, payments or balances and is not started: " + names.joined(separator: ", ")
        }
    }
}

public final class AyuGramPluginManager {
    public static let shared = AyuGramPluginManager()
    public static let didChange = Notification.Name("AyuGramPluginsDidChange")

    let consents = AyuGramPluginConsents()
    let dispatcher = AyuGramPluginDispatcher()
    let menu = AyuGramPluginMenu()
    let opener = AyuGramPluginOpener()

    private let lock = NSLock()
    private weak var storedContext: AccountContext?
    private var storedPlugins: [AyuGramPluginInfo] = []
    private var storedPeer: EnginePeer.Id?
    private var storedScreen = CGSize(width: 390.0, height: 844.0)
    private var storedDisplay: (frames: Int, insets: [Double]) = (60, [0.0, 0.0, 0.0, 0.0])
    private var runtimes: [String: AyuGramPluginRuntime] = [:]
    private var closing: [String: AyuGramPluginRuntime] = [:]
    private var logs: [String: [String]] = [:]
    private var storedConnection = false

    private var waiting: [String: [() -> Void]] = [:]
    private var installing = Set<String>()
    private var pendingInstalls: [String: (AyuGramPluginFailure?) -> Void] = [:]
    private var suspects: [String] = []
    private var observers: [NSObjectProtocol] = []
    private let incomingDisposable = MetaDisposable()
    private let presentationDisposable = MetaDisposable()
    private let connectionDisposable = MetaDisposable()
    private var started = false
    private var session = UUID()
    private lazy var crashGuard = AyuGramPluginCrashGuard(url: AyuGramPluginManager.androidDirectory.appendingPathComponent("launch.json"))

    static var baseDirectory: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first ?? FileManager.default.temporaryDirectory
        return base.appendingPathComponent("ayugram-plugins", isDirectory: true)
    }

    static var androidDirectory: URL {
        return AyuGramPluginManager.baseDirectory.deletingLastPathComponent().appendingPathComponent("ayugram-android", isDirectory: true)
    }

    private static var indexURL: URL {
        return AyuGramPluginManager.baseDirectory.appendingPathComponent("plugins.json")
    }

    private init() {
        if let data = try? Data(contentsOf: AyuGramPluginManager.indexURL), let list = try? JSONDecoder().decode([AyuGramPluginInfo].self, from: data) {
            self.storedPlugins = list.filter { AyuGramPluginStorage.validId($0.id) }
        }
        self.consents.manager = self
        self.dispatcher.manager = self
        self.menu.manager = self
        self.opener.manager = self
    }

    private func guarded<T>(_ body: () -> T) -> T {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return body()
    }

    var context: AccountContext? {
        return self.guarded { self.storedContext }
    }

    var accountPeerId: EnginePeer.Id? {
        return self.context?.account.peerId
    }

    public private(set) var plugins: [AyuGramPluginInfo] {
        get {
            return self.guarded { self.storedPlugins }
        }
        set {
            self.guarded {
                self.storedPlugins = newValue
            }
        }
    }

    var currentPeer: EnginePeer.Id? {
        return self.guarded { self.storedPeer }
    }

    var screen: CGSize {
        return self.guarded { self.storedScreen }
    }

    var display: (frames: Int, insets: [Double]) {
        return self.guarded { self.storedDisplay }
    }

    var isConnected: Bool {
        return self.guarded { self.storedConnection }
    }

    var languageCode: String {
        return self.context?.sharedContext.currentPresentationData.with { $0.strings.baseLanguageCode } ?? "en"
    }

    var active: [AyuGramPluginRuntime] {
        let list = self.guarded { Array(self.runtimes.values) }
        return list.sorted(by: { ($0.info.installedAt, $0.info.id) < ($1.info.installedAt, $1.info.id) })
    }

    func runtime(_ id: String) -> AyuGramPluginRuntime? {
        return self.guarded { self.runtimes[id] }
    }

    func isActive(_ runtime: AyuGramPluginRuntime) -> Bool {
        return self.guarded { self.runtimes[runtime.info.id] === runtime || self.closing[runtime.info.id] === runtime }
    }

    func python(_ name: String) -> AyuGramPythonRuntime? {
        return self.guarded {
            for id in [AyuGramPythonRuntime.prefix + name, name] {
                if let runtime = (self.runtimes[id] ?? self.closing[id]) as? AyuGramPythonRuntime {
                    return runtime
                }
            }
            return nil
        }
    }

    public func suspend() {
        self.session = UUID()
        self.incomingDisposable.set(nil)
        self.presentationDisposable.set(nil)
        self.connectionDisposable.set(nil)
        self.context?.engine.ayuPluginAttach(nil)
        let ids = self.guarded { () -> [String] in
            self.storedContext = nil
            self.storedPeer = nil
            return Array(self.runtimes.keys)
        }
        self.suspects.removeAll()
        self.consents.reset()
        for id in ids {
            self.stopRuntime(id)
        }
        let pending = Array(self.pendingInstalls.values)
        self.pendingInstalls.removeAll()
        for finish in pending {
            finish(.plugin("The account changed during installation"))
        }
    }

    public func start(context: AccountContext) {
        if self.context !== context {
            self.suspend()
        }
        let size = UIScreen.main.bounds.size
        let windows = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap { $0.windows }
        let insets = (windows.first(where: { $0.isKeyWindow }) ?? windows.first)?.safeAreaInsets ?? .zero
        let frames = UIScreen.main.maximumFramesPerSecond
        self.guarded {
            self.storedContext = context
            self.storedScreen = size
            self.storedDisplay = (frames, [Double(insets.top), Double(insets.left), Double(insets.bottom), Double(insets.right)])
        }
        self.observe()
        context.engine.ayuPluginAttach(self.dispatcher.traffic)
        self.dispatcher.interestChanged()
        self.follow(context)
        if AyuGramPythonHost.shared.isStarted {
            AyuGramPythonHost.shared.tell("", "refresh")
        }
        var suspects: [String] = []
        for plugin in self.plugins where plugin.enabled && !self.installing.contains(plugin.id.lowercased()) && self.runtime(plugin.id) == nil {
            let failures = self.crashGuard.failures(plugin.id)
            if failures >= 2 {
                self.appendLog(pluginId: plugin.id, level: "error", text: "The app closed twice while this plugin was starting, so it is switched off")
                self.crashGuard.survived(plugin.id)
                self.update(plugin.id, { info in
                    info.enabled = false
                    info.launchFailed = true
                })
            } else if failures > 0 {
                suspects.append(plugin.id)
            } else {
                self.launch(plugin)
            }
        }
        self.suspects = suspects
        self.launchSuspect()
    }

    private func observe() {
        guard !self.started else {
            return
        }
        self.started = true
        let chat: (String, @escaping (EnginePeer.Id) -> Void) -> NSObjectProtocol = { name, body in
            return NotificationCenter.default.addObserver(forName: Notification.Name(name), object: nil, queue: .main, using: { [weak self] notification in
                guard let self, let accountPeerId = notification.userInfo?["accountPeerId"] as? EnginePeer.Id, self.accountPeerId == accountPeerId, let peerId = notification.userInfo?["peerId"] as? EnginePeer.Id else {
                    return
                }
                body(peerId)
            })
        }
        let app: (Notification.Name, @escaping () -> Void) -> NSObjectProtocol = { name, body in
            return NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main, using: { _ in
                body()
            })
        }
        self.observers = [
            chat("AyuGramChatOpened", { [weak self] peerId in
                self?.opened(peerId)
            }),
            chat("AyuGramChatClosed", { [weak self] peerId in
                self?.closed(peerId)
            }),
            app(UIApplication.didBecomeActiveNotification, { [weak self] in
                self?.broadcast(name: "app.foreground", payload: [:])
                self?.consents.resume()
            }),
            app(UIApplication.willResignActiveNotification, { [weak self] in
                self?.crashGuard.paused()
            }),
            app(UIApplication.didEnterBackgroundNotification, { [weak self] in
                self?.broadcast(name: "app.background", payload: [:])
            }),
            app(UIApplication.willTerminateNotification, { [weak self] in
                self?.broadcast(name: "app.stopped", payload: [:])
            })
        ]
        AyuGramPluginHooks.interceptsSending = { [weak self] accountPeerId in
            return self?.interceptsSending(accountPeerId: accountPeerId) ?? false
        }
        AyuGramPluginHooks.beforeSend = { [weak self] outgoing, completion in
            guard let self else {
                completion(.keep)
                return
            }
            self.beforeSend(outgoing, completion: completion)
        }
        AyuGramPluginHooks.openLink = { [weak self] url, isExternal, completion in
            return self?.openLink(url, isExternal: isExternal, completion: completion) ?? false
        }
        AyuGramPluginHooks.didSend = { [weak self] accountPeerId, peerId, text in
            self?.broadcast(name: "message.sent", payload: ["peerId": String(peerId), "dialogId": ayuGramDialogId(EnginePeer.Id(peerId)), "text": text], accountPeerId: accountPeerId)
        }
    }

    private func follow(_ context: AccountContext) {
        let accountPeerId = context.account.peerId
        self.incomingDisposable.set((context.account.stateManager.notificationMessages
        |> deliverOnMainQueue).startStrict(next: { [weak self] list in
            guard let self, self.accountPeerId == accountPeerId else {
                return
            }
            for (messages, _, _, _) in list {
                for message in messages where message.flags.contains(.Incoming) && message.author?.id != accountPeerId {
                    self.broadcast(name: "message.received", payload: ["peerId": String(message.id.peerId.toInt64()), "dialogId": ayuGramDialogId(message.id.peerId), "id": Int(message.id.id), "messageId": Int(message.id.id), "text": message.text, "date": Int(message.timestamp), "authorId": message.author.map { String($0.id.toInt64()) } ?? "", "authorDialogId": message.author.map { ayuGramDialogId($0.id) } ?? 0])
                }
            }
        }))
        self.connectionDisposable.set(context.account.network.connectionStatus.startStrict(next: { [weak self] status in
            self?.guarded {
                if case .online = status {
                    self?.storedConnection = true
                } else {
                    self?.storedConnection = false
                }
            }
        }))
        var known: (String, Bool)?
        self.presentationDisposable.set((context.sharedContext.presentationData
        |> deliverOnMainQueue).startStrict(next: { data in
            AyuGramPluginOverlays.shared.repaint(data.theme)
            let current = (data.strings.baseLanguageCode, data.theme.overallDarkAppearance)
            defer {
                known = current
            }
            guard let known, AyuGramPythonHost.shared.isStarted else {
                return
            }
            if known.0 != current.0 {
                AyuGramPythonHost.shared.tell("", "refresh")
            } else {
                AyuGramPythonHost.shared.tell("", "theme")
            }
        }))
    }

    private func opened(_ peerId: EnginePeer.Id) {
        self.guarded {
            self.storedPeer = peerId
        }
        self.chatEvent("chat.didOpen", "chat.opened", peerId)
    }

    private func closed(_ peerId: EnginePeer.Id) {
        self.guarded {
            if self.storedPeer == peerId {
                self.storedPeer = nil
            }
        }
        self.chatEvent("chat.didClose", "chat.closed", peerId)
    }

    private func chatEvent(_ script: String, _ python: String, _ peerId: EnginePeer.Id) {
        let payload: [String: Any] = ["peerId": String(peerId.toInt64()), "dialogId": ayuGramDialogId(peerId)]
        for runtime in self.active where runtime.has("messages.read") {
            runtime.emit(name: runtime.info.isPython ? python : script, payload: payload)
        }
    }

    private func pluginDirectory(_ id: String) -> URL {
        return AyuGramPluginManager.baseDirectory.appendingPathComponent(id, isDirectory: true)
    }

    private func launch(_ plugin: AyuGramPluginInfo) {
        let session = self.session
        self.afterClosing(plugin.id, { [weak self] in
            guard let self, self.session == session, let accountPeerId = self.accountPeerId, self.runtime(plugin.id) == nil else {
                return
            }
            let isInstalling = self.pendingInstalls[plugin.id] != nil
            guard isInstalling || self.plugins.first(where: { $0.id == plugin.id })?.enabled == true else {
                return
            }
            let directory = self.pluginDirectory(plugin.id)
            let runtime: AyuGramPluginRuntime
            if plugin.isPython {
                runtime = AyuGramPythonRuntime(info: plugin, directory: directory, manager: self, accountPeerId: accountPeerId)
            } else if let url = AyuGramPluginStorage.child("main.js", in: directory), let source = try? String(contentsOf: url, encoding: .utf8) {
                runtime = AyuGramPluginScript(info: plugin, directory: directory, manager: self, accountPeerId: accountPeerId, source: source)
            } else {
                self.finishLaunch(plugin.id, failure: .plugin("main.js is missing"))
                return
            }
            self.guarded {
                self.runtimes[plugin.id] = runtime
            }
            self.crashGuard.began(plugin.id)
            if plugin.isPython {
                self.startPython(including: plugin)
            }
            runtime.start()
        })
    }

    func startPython(including plugin: AyuGramPluginInfo? = nil) {
        let host = AyuGramPythonHost.shared
        host.delegate = self
        host.start({ AyuGramPythonHost.Configuration.current })
        var names = self.plugins.filter { $0.enabled && $0.isPython }.map { AyuGramPythonRuntime.name(of: $0.id) }
        if let plugin, !names.contains(AyuGramPythonRuntime.name(of: plugin.id)) {
            names.append(AyuGramPythonRuntime.name(of: plugin.id))
        }
        host.tell("", "expect", names)
    }

    private func launchSuspect() {
        while !self.suspects.isEmpty {
            let id = self.suspects.removeFirst()
            if let plugin = self.plugins.first(where: { $0.id == id }), plugin.enabled, self.runtime(id) == nil {
                self.launch(plugin)
                return
            }
        }
    }

    func launched(_ runtime: AyuGramPluginRuntime, failure: AyuGramPluginFailure?) {
        DispatchQueue.main.async {
            guard self.runtime(runtime.info.id) === runtime else {
                return
            }
            self.finishLaunch(runtime.info.id, failure: failure)
        }
    }

    private func finishLaunch(_ id: String, failure: AyuGramPluginFailure?) {
        let session = self.session
        if let failure {
            self.appendLog(pluginId: id, level: "error", text: failure.text)
            self.stopRuntime(id)
            self.crashGuard.ended(id)
        } else {
            self.dispatcher.interestChanged()
            DispatchQueue.main.asyncAfter(deadline: .now() + 3.0, execute: {
                self.crashGuard.survived(id)
                if self.session == session {
                    self.launchSuspect()
                }
            })
        }
        if let finish = self.pendingInstalls.removeValue(forKey: id) {
            finish(failure)
            return
        }
        switch failure {
        case .none:
            if self.plugins.first(where: { $0.id == id })?.launchFailed != nil {
                self.update(id, { $0.launchFailed = nil })
            }
            self.runtime(id)?.emit(name: "app.started", payload: [:])
        case .engine:
            self.update(id, { $0.launchFailed = true })
        case .plugin:
            self.update(id, { info in
                info.enabled = false
                info.launchFailed = true
            })
        case let .forgery(names):
            let title = self.plugins.first(where: { $0.id == id })?.name
            self.update(id, { info in
                info.enabled = false
                info.forged = names.first ?? "gift"
            })
            self.toast(i18n("Ayu.Plugins.Forged", self.languageCode), title: title)
        }
        if failure != nil {
            self.launchSuspect()
        }
    }

    func update(_ id: String, _ body: (inout AyuGramPluginInfo) -> Void) {
        var list = self.plugins
        guard let index = list.firstIndex(where: { $0.id == id }) else {
            return
        }
        body(&list[index])
        self.plugins = list
        self.saveIndex()
    }

    private func saveIndex() {
        try? FileManager.default.createDirectory(at: AyuGramPluginManager.baseDirectory, withIntermediateDirectories: true)
        if let data = try? JSONEncoder().encode(self.plugins) {
            try? data.write(to: AyuGramPluginManager.indexURL, options: .atomic)
        }
        NotificationCenter.default.post(name: AyuGramPluginManager.didChange, object: nil)
    }

    private func stopRuntime(_ id: String) {
        let runtime = self.guarded { () -> AyuGramPluginRuntime? in
            guard let runtime = self.runtimes.removeValue(forKey: id) else {
                return nil
            }
            self.closing[id] = runtime
            return runtime
        }
        guard let runtime else {
            return
        }
        self.menu.removeAll(of: runtime)
        self.consents.forget(runtime)
        self.dispatcher.interestChanged()
        AyuGramPluginScreens.shared.close(runtime)
        runtime.stop {
            DispatchQueue.main.async {
                self.guarded {
                    if self.closing[id] === runtime {
                        self.closing.removeValue(forKey: id)
                    }
                }
                AyuGramPluginScreens.shared.close(runtime)
                for body in self.waiting.removeValue(forKey: id) ?? [] {
                    self.afterClosing(id, body)
                }
            }
        }
    }

    private func afterClosing(_ id: String, _ body: @escaping () -> Void) {
        if self.guarded({ self.closing[id] != nil }) {
            self.waiting[id, default: []].append(body)
        } else {
            body()
        }
    }

    public func install(_ package: AyuGramPluginPackage, completion: @escaping (Bool) -> Void = { _ in }) {
        let id = package.info.id
        let key = id.lowercased()
        guard let storage = try? AyuGramPluginStorage(base: AyuGramPluginManager.baseDirectory, id: id),
              !self.plugins.contains(where: { $0.id != id && $0.id.lowercased() == key }),
              self.installing.insert(key).inserted else {
            completion(false)
            return
        }
        let previous = self.plugins.first(where: { $0.id == id })
        let session = self.session
        let restore: () -> Void = {
            self.installing.remove(key)
            if let previous, previous.enabled, self.context != nil {
                self.launch(previous)
            }
            completion(false)
        }
        self.stopRuntime(id)
        self.afterClosing(id, {
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    try withExtendedLifetime(package) {
                        try storage.activate(source: package.source, python: package.info.isPython, files: package.files, entry: package.info.entry)
                    }
                } catch {
                    self.appendLog(pluginId: id, level: "error", text: error.localizedDescription)
                    DispatchQueue.main.async {
                        restore()
                    }
                    return
                }
                DispatchQueue.main.async {
                    self.installed(package, storage: storage, previous: previous, session: session, restore: restore, completion: completion)
                }
            }
        })
    }

    private func installed(_ package: AyuGramPluginPackage, storage: AyuGramPluginStorage, previous: AyuGramPluginInfo?, session: UUID, restore: @escaping () -> Void, completion: @escaping (Bool) -> Void) {
        let id = package.info.id
        var info = package.info
        info.enabled = previous?.enabled ?? true
        info.installedAt = previous?.installedAt ?? Date().timeIntervalSince1970
        let finish: (AyuGramPluginFailure?) -> Void = { failure in
            var installed = info
            var isKept = self.session == session
            switch failure {
            case .none:
                break
            case .forgery:
                isKept = false
            case .engine:
                installed.launchFailed = true
            case .plugin:
                installed.enabled = false
                installed.launchFailed = true
                isKept = isKept && previous == nil
            }
            if isKept {
                self.plugins = self.plugins.filter { $0.id != id } + [installed]
                self.installing.remove(id.lowercased())
                self.saveIndex()
                DispatchQueue.global(qos: .utility).async {
                    storage.finish()
                }
                completion(failure == nil)
                return
            }
            self.stopRuntime(id)
            self.afterClosing(id, {
                self.appendLog(pluginId: id, level: "error", text: "The installation is rolled back")
                do {
                    try storage.rollback()
                    restore()
                } catch {
                    self.appendLog(pluginId: id, level: "error", text: "The previous version was not restored: " + error.localizedDescription)
                    self.installing.remove(id.lowercased())
                    completion(false)
                }
            })
        }
        if info.enabled, self.context != nil, self.session == session {
            self.pendingInstalls[id] = finish
            self.launch(info)
        } else {
            finish(nil)
        }
    }

    public func setEnabled(_ id: String, _ enabled: Bool) {
        guard !self.installing.contains(id.lowercased()), self.plugins.contains(where: { $0.id == id }) else {
            return
        }
        self.update(id, { info in
            info.enabled = enabled
            info.launchFailed = nil
            info.forged = nil
        })
        if !enabled {
            self.stopRuntime(id)
        } else if self.runtime(id) == nil, self.context != nil, let plugin = self.plugins.first(where: { $0.id == id }) {
            self.crashGuard.survived(id)
            self.launch(plugin)
        }
    }

    public func reload(_ id: String) {
        guard !self.installing.contains(id.lowercased()), let plugin = self.plugins.first(where: { $0.id == id }), plugin.enabled else {
            return
        }
        self.stopRuntime(id)
        self.launch(plugin)
    }

    public func remove(_ id: String) {
        guard !self.installing.contains(id.lowercased()), self.plugins.contains(where: { $0.id == id }) else {
            return
        }
        self.stopRuntime(id)
        self.plugins = self.plugins.filter { $0.id != id }
        if id.hasPrefix(AyuGramPythonRuntime.prefix) {
            AyuGramPluginWebData.erase(String(id.dropFirst(AyuGramPythonRuntime.prefix.count)))
        }
        let directory = self.pluginDirectory(id)
        self.afterClosing(id, {
            try? FileManager.default.removeItem(at: directory)
        })
        self.guarded {
            _ = self.logs.removeValue(forKey: id)
        }
        self.crashGuard.survived(id)
        self.saveIndex()
    }

    private static let clock: DateFormatter = {
        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm:ss"
        return formatter
    }()

    func appendLog(pluginId: String, level: String, text: String) {
        let line = AyuGramPluginManager.clock.string(from: Date()) + " " + level.uppercased() + " " + String(text.prefix(2000))
        self.guarded {
            var list = self.logs[pluginId] ?? []
            list.append(line)
            if list.count > 200 {
                list.removeFirst(list.count - 200)
            }
            self.logs[pluginId] = list
        }
    }

    public func log(_ id: String) -> [String] {
        return self.guarded { self.logs[id] ?? [] }
    }

    func broadcast(name: String, payload: [String: Any], accountPeerId: Int64? = nil) {
        for runtime in self.active {
            if let accountPeerId, runtime.accountPeerId.toInt64() != accountPeerId {
                continue
            }
            if runtime.policy.mayReceive(name) {
                runtime.emit(name: name, payload: payload)
            }
        }
    }

    public func menuItems(location: String) -> [AyuGramPluginMenuItem] {
        return self.menu.items(location: location, payload: [:])
    }

    public func menuItems(location: String, payload: [String: Any]) -> [AyuGramPluginMenuItem] {
        return self.menu.items(location: location, payload: payload)
    }

    public func menuTapped(_ item: AyuGramPluginMenuItem, payload: [String: Any]) {
        self.menu.tapped(item, payload: payload)
    }

    func setMenuItem(_ item: AyuGramPluginMenuItem, from runtime: AyuGramPluginRuntime) {
        self.menu.set(item, from: runtime)
    }

    func removeMenuItem(_ itemId: String, from runtime: AyuGramPluginRuntime) {
        self.menu.remove(itemId, from: runtime)
    }

    func interestChanged() {
        self.dispatcher.interestChanged()
    }

    func access(_ permission: String, for runtime: AyuGramPluginRuntime, completion: @escaping (Bool) -> Void) {
        self.consents.access(permission, for: runtime, completion: completion)
    }

    func decide(_ permission: String, for id: String, allowed: Bool) {
        self.update(id, { info in
            info.permissions.removeAll(where: { $0 == permission })
            info.denied = (info.denied ?? []).filter { $0 != permission }
            if allowed {
                info.permissions.append(permission)
            } else {
                info.denied?.append(permission)
            }
            if info.denied?.isEmpty == true {
                info.denied = nil
            }
        })
        self.dispatcher.interestChanged()
    }

    func forged(_ runtime: AyuGramPluginRuntime, _ forgery: AyuGramPluginForgery, note: String? = nil) {
        if runtime.noticed(forgery) {
            runtime.log("error", note ?? ("Blocked a forgery: Telegram never sent " + forgery.name))
        }
        guard forgery.kind == .money, forgery.isInvented else {
            return
        }
        DispatchQueue.main.async {
            let id = runtime.info.id
            guard self.runtime(id) === runtime else {
                return
            }
            self.stopRuntime(id)
            if self.pendingInstalls[id] != nil {
                self.pendingInstalls.removeValue(forKey: id)?(.forgery([forgery.name]))
            } else {
                self.update(id, { info in
                    info.enabled = false
                    info.forged = forgery.name
                })
            }
            self.toast(i18n("Ayu.Plugins.Forged", self.languageCode), title: runtime.info.name)
        }
    }

    public func pluginHasSettings(_ id: String) -> Bool {
        return self.runtime(id)?.hasSettings ?? false
    }

    public func pythonSettings(_ id: String, path: [Int], completion: @escaping ([[String: Any]]?) -> Void) {
        guard let runtime = self.runtime(id) as? AyuGramPythonRuntime else {
            completion(nil)
            return
        }
        runtime.settings(path: path, completion: completion)
    }

    func pythonSettingsClosed(_ id: String, surfaces: [Int64]) {
        (self.runtime(id) as? AyuGramPythonRuntime)?.settingsClosed(surfaces: surfaces)
    }

    public func pythonSettingChanged(_ id: String, key: String, value: Any, completion: @escaping () -> Void) {
        guard let runtime = self.runtime(id) as? AyuGramPythonRuntime else {
            completion()
            return
        }
        runtime.settingChanged(key: key, value: value, completion: completion)
    }

    public func pythonSettingClicked(_ id: String, path: [Int], held: Bool = false, completion: @escaping () -> Void) {
        guard let runtime = self.runtime(id) as? AyuGramPythonRuntime else {
            completion()
            return
        }
        runtime.settingClicked(path: path, held: held, completion: completion)
    }

    public func pythonAction(_ id: String, id actionId: String) {
        (self.runtime(id) as? AyuGramPythonRuntime)?.action(id: actionId)
    }
}

extension AyuGramPluginManager: AyuGramPythonDelegate {
    func pythonCall(plugin: String, method: String, arguments: String) -> String {
        let arguments = AyuGramPluginArguments(json: arguments)
        if plugin.isEmpty {
            return self.systemCall(method, arguments).json
        }
        return (self.python(plugin)?.call(method, arguments) ?? .unloaded).json
    }

    func pythonPost(plugin: String, method: String, arguments: String, token: String) {
        let completion: AyuGramPluginCompletion = { reply in
            AyuGramPythonHost.shared.answer(plugin, token: token, reply)
        }
        guard let runtime = self.python(plugin) else {
            completion(.unloaded)
            return
        }
        runtime.post(method, AyuGramPluginArguments(json: arguments), completion: completion)
    }

    func pythonLog(plugin: String, level: String, text: String) {
        guard !plugin.isEmpty else {
            for runtime in self.active where runtime.info.isPython && level != "debug" {
                runtime.log(level, text)
            }
            return
        }
        self.appendLog(pluginId: self.python(plugin)?.info.id ?? AyuGramPythonRuntime.prefix + plugin, level: level, text: text)
    }

    private func systemCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply {
        switch method {
        case "sdk.host":
            return .value(self.hostInfo())
        case "ui.theme":
            return .value(self.themeInfo())
        case "ui.string":
            return .value(self.localized(arguments.string(0) ?? ""))
        case "plugins.list":
            return .value(self.pythonPlugins())
        case "messages.currentDialog":
            return .value(self.currentPeer.map { ayuGramDialogId($0) } ?? 0)
        default:
            return .failure("unknown method " + method)
        }
    }
}
