import Foundation
import TelegramCore
import SGSimpleSettings

final class AyuGramPythonRuntime: AyuGramPluginRuntime {
    static let prefix = "py."

    let name: String
    let imaging = AyuGramPluginImaging()
    private(set) lazy var audio = AyuGramPluginAudio(runtime: self)
    private(set) lazy var sensors = AyuGramPluginSensors(runtime: self)
    private(set) lazy var player = AyuGramPluginPlayer(runtime: self)
    private var storedInterest = AyuGramPluginInterest()
    private var stalled = 0
    private var storedFiles: [String: String] = [:]
    private var storedLinks: [String: AyuGramPluginLink] = [:]

    static func name(of id: String) -> String {
        return id.hasPrefix(AyuGramPythonRuntime.prefix) ? String(id.dropFirst(AyuGramPythonRuntime.prefix.count)) : id
    }

    override init(info: AyuGramPluginInfo, directory: URL, manager: AyuGramPluginManager, accountPeerId: EnginePeer.Id) {
        self.name = AyuGramPythonRuntime.name(of: info.id)
        super.init(info: info, directory: directory, manager: manager, accountPeerId: accountPeerId)
    }

    private var host: AyuGramPythonHost {
        return AyuGramPythonHost.shared
    }

    var interest: AyuGramPluginInterest {
        return self.has("telegram.api") ? self.guarded { self.storedInterest } : AyuGramPluginInterest()
    }

    var files: [String: String] {
        return self.guarded { self.storedFiles }
    }

    var links: [AyuGramPluginLink] {
        return self.guarded { Array(self.storedLinks.values) }
    }

    override func start() {
        guard let entry = AyuGramPluginStorage.child(self.info.entry ?? "main.py", in: self.directory), FileManager.default.fileExists(atPath: entry.path) else {
            self.manager?.launched(self, failure: .plugin((self.info.entry ?? "main.py") + " is missing"))
            return
        }
        let meta: [String: Any] = ["id": self.name, "name": self.info.name, "description": self.info.description, "author": self.info.author, "version": self.info.version]
        let started = CFAbsoluteTimeGetCurrent()
        self.host.ask(self.name, "load", ["meta": meta, "root": self.directory.path, "path": entry.path], timeout: 180.0, completion: { [weak self] answer in
            guard let self else {
                return
            }
            var failure: AyuGramPluginFailure?
            switch answer {
            case .timeout:
                failure = .plugin("The plugin did not start in time")
            case let .unavailable(text):
                failure = .engine(text)
            case let .value(value):
                let result = value as? [String: Any] ?? [:]
                let error = result.text("error") ?? ""
                if result.flag("ok") {
                    self.log("info", "Started in " + String(Int((CFAbsoluteTimeGetCurrent() - started) * 1000.0)) + " ms")
                    if !error.isEmpty {
                        self.log("error", error)
                    }
                    if result.flag("settings") {
                        self.announceSettings()
                    }
                } else if let forgery = result["forgery"] as? [String], !forgery.isEmpty {
                    failure = .forgery(forgery)
                } else {
                    failure = .plugin(error.isEmpty ? "The plugin did not load" : error)
                }
            }
            self.manager?.launched(self, failure: failure)
        })
    }

    override func stop(_ completion: @escaping () -> Void) {
        self.host.ask(self.name, "unload", nil, timeout: 8.0, completion: { _ in
            self.store.close()
            self.imaging.reset()
            DispatchQueue.main.async {
                self.audio.close()
                self.sensors.close()
                self.player.close()
            }
            self.guarded {
                self.storedInterest = AyuGramPluginInterest()
                self.storedFiles.removeAll()
                self.storedLinks.removeAll()
            }
            completion()
        })
    }

    override func emit(name: String, payload: [String: Any]) {
        guard name.hasPrefix("app.") || self.subscribes(name) else {
            return
        }
        self.host.tell(self.name, "event", ["name": name, "data": payload])
    }

    override func tapped(_ item: AyuGramPluginMenuItem, payload: [String: Any], held: Bool) {
        var data = payload
        data["item"] = item.itemId
        data["long"] = held
        self.host.tell(self.name, "menu", data)
    }

    override func beforeSend(_ payload: [String: Any], completion: @escaping ([String: Any]?) -> Void) {
        self.host.ask(self.name, "send", payload, timeout: 15.0, completion: { [weak self] answer in
            if case .timeout = answer {
                self?.log("warn", "on_send_message_hook took too long, the message is sent unchanged")
            }
            completion(answer.value as? [String: Any])
        })
    }

    func visible(_ ids: [String], payload: [String: Any], completion: @escaping ([String: Any]) -> Void) {
        var data = payload
        data["ids"] = ids
        self.host.ask(self.name, "visible", data, timeout: 2.0, completion: { answer in
            completion(answer.value as? [String: Any] ?? [:])
        })
    }

    func intercept(_ event: String, _ payload: [String: Any], timeout: Double, completion: @escaping (AyuGramPluginVerdict) -> Void) {
        guard self.guarded({ self.stalled <= 0 }) else {
            completion(.keep)
            return
        }
        self.host.ask(self.name, event, payload, timeout: timeout, late: { [weak self] in
            guard let self else {
                return
            }
            self.guarded {
                self.stalled -= 1
            }
        }, completion: { [weak self] answer in
            if case .timeout = answer, let self {
                self.guarded {
                    self.stalled += 1
                }
                self.log("warn", "The Telegram " + event + " hook took too long and is paused until it finishes")
            }
            completion(AyuGramPythonRuntime.verdict(answer.value as? [String: Any] ?? [:]))
        })
    }

    private static func verdict(_ value: [String: Any]) -> AyuGramPluginVerdict {
        let data = value.text("data").flatMap { Data(base64Encoded: $0) }
        switch value.text("action") ?? "" {
        case "replace":
            return data.map { .replace($0) } ?? .keep
        case "answer":
            return data.map { .answer($0) } ?? .keep
        case "cancel", "drop":
            return .cancel
        case "error":
            return .fail(Int32(clamping: value.number("code") ?? 400), value.text("text") ?? "CANCELLED")
        default:
            return .keep
        }
    }

    func openFile(key: String, payload: [String: Any], completion: @escaping (Bool) -> Void) {
        var data = payload
        data["key"] = key
        self.host.ask(self.name, "file", data, timeout: 5.0, completion: { answer in
            completion((answer.value as? NSNumber)?.boolValue ?? false)
        })
    }

    func openLink(_ url: String, isExternal: Bool, isBefore: Bool, completion: @escaping (Bool) -> Void) {
        self.host.ask(self.name, "link", ["url": url, "external": isExternal, "stage": isBefore ? "before" : "after"], timeout: 4.0, completion: { answer in
            completion((answer.value as? NSNumber)?.boolValue ?? false)
        })
    }

    func staged(_ payload: [String: Any]) {
        self.host.tell(self.name, "screen", payload)
    }

    func view(surface: Int64, view: Int64, name: String, data: [String: Any] = [:]) {
        self.host.tell(self.name, "view", ["surface": surface, "view": view, "name": name, "data": data])
    }

    func view(surface: Int64, view: Int64, name: String, data: [String: Any], completion: @escaping () -> Void) {
        self.perform("view", ["surface": surface, "view": view, "name": name, "data": data], completion: completion)
    }

    func question(_ event: String, surface: Int64, view: Int64, name: String, data: [String: Any], timeout: Double, completion: @escaping (Any?) -> Void) {
        self.host.ask(self.name, event, ["surface": surface, "view": view, "name": name, "data": data], timeout: timeout, completion: { answer in
            let value = (answer.value as? [Any])?.first
            DispatchQueue.main.async {
                completion(value is NSNull ? nil : value)
            }
        })
    }

    func sense(_ name: String, _ values: [Double], completion: @escaping () -> Void) {
        self.host.ask(self.name, "motion", ["name": name, "values": values], timeout: 3.0, completion: { _ in
            completion()
        })
    }

    func sound(_ id: Int64, _ name: String, _ data: [String: Any]) {
        self.host.tell(self.name, "audio", ["id": id, "name": name, "data": data])
    }

    func played(_ state: [String: Any]) {
        self.host.tell(self.name, "player", state)
    }

    func settingsClosed(surfaces: [Int64]) {
        self.host.tell(self.name, "settingsClosed", ["surfaces": surfaces])
    }

    func settings(path: [Int], completion: @escaping ([[String: Any]]?) -> Void) {
        self.host.ask(self.name, "settings", ["path": path], timeout: 20.0, completion: { answer in
            let value = (answer.value as? [[String: Any]])?.map { self.imaging.captured($0) }
            DispatchQueue.main.async {
                completion(self.isRunning ? value : nil)
            }
        })
    }

    private func perform(_ event: String, _ payload: [String: Any], completion: @escaping () -> Void) {
        self.host.ask(self.name, event, payload, timeout: 20.0, completion: { _ in
            DispatchQueue.main.async {
                completion()
            }
        })
    }

    func settingChanged(key: String, value: Any, completion: @escaping () -> Void) {
        self.perform("settingChanged", ["key": key, "value": value], completion: completion)
    }

    func settingClicked(path: [Int], held: Bool, completion: @escaping () -> Void) {
        self.perform("settingClicked", ["path": path, "held": held], completion: completion)
    }

    func action(id: String) {
        self.host.tell(self.name, "action", ["id": id])
    }

    override class func requirement(_ method: String) -> String? {
        switch method {
        case "tl.pts", "tg.delete", "tg.deleteDialog", "tg.markRead":
            return "telegram.api"
        case "tg.forward", "tg.deleteLocal", "chat.setDraft", "chat.setInput":
            return "messages.send"
        case "tg.connected":
            return nil
        case "chat.draft", "chat.input", "chat.selected", "media.path", "media.fetch", "player.state", "player.open":
            return "messages.read"
        case "notify.show", "notify.cancel":
            return "notifications"
        case "ui.watch":
            return "messages.read"
        case "ui.present", "ui.mount", "ui.rows", "ui.bulletin", "ui.dialog", "chat.pickPeer", "files.register", "links.register":
            return "ui.inject"
        default:
            return method.hasPrefix("tg.") ? "messages.read" : super.requirement(method)
        }
    }

    override func call(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply {
        if let refusal = self.refusal(method) {
            return refusal
        }
        guard let manager = self.manager else {
            return .unloaded
        }
        switch method {
        case "sdk.host":
            return .value(manager.hostInfo())
        case "ui.theme":
            return .value(manager.themeInfo())
        case "ui.string":
            return .value(manager.localized(arguments.string(0) ?? ""))
        case "py.settingsAvailable":
            self.announceSettings()
            manager.settingsChanged(self.info.id)
            return .value(true)
        case "py.unsupported":
            self.skip(arguments.string(0) ?? "")
            return .value(true)
        case "py.forged":
            let name = arguments.string(0) ?? ""
            manager.forged(self, AyuGramPluginForgery(kind: .money, name: name, isInvented: true), note: "Blocked a hook that fakes a balance or gifts: " + name)
            return .value(true)
        case "tl.hooks":
            let options = arguments.object(0)
            let names: (String) -> Set<String> = { Set(options[$0] as? [String] ?? []) }
            let interest = AyuGramPluginInterest(before: names("pre"), after: names("post"), skipped: names("skip"), updates: names("updates"))
            self.guarded {
                self.storedInterest = interest
            }
            if interest.isEmpty || self.has("telegram.api") {
                manager.interestChanged()
            } else {
                manager.access("telegram.api", for: self, completion: { _ in
                    manager.interestChanged()
                })
            }
            return .value(true)
        case "files.register":
            guard let key = arguments.string(0), let fileExtension = arguments.string(1)?.lowercased(), !fileExtension.isEmpty else {
                return .arguments
            }
            self.guarded {
                self.storedFiles[key] = fileExtension
            }
            return .value(true)
        case "files.unregister":
            let key = arguments.string(0) ?? ""
            self.guarded {
                _ = self.storedFiles.removeValue(forKey: key)
            }
            return .value(true)
        case "links.register":
            guard let key = arguments.string(0) else {
                return .arguments
            }
            let filter = arguments.object(1)
            self.guarded {
                self.storedLinks[key] = AyuGramPluginLink(scheme: filter.text("scheme") ?? "", host: filter.text("host") ?? "", isBefore: filter.text("stage") != "after")
            }
            return .value(true)
        case "links.unregister":
            let key = arguments.string(0) ?? ""
            self.guarded {
                _ = self.storedLinks.removeValue(forKey: key)
            }
            return .value(true)
        case "web.cookies":
            return .value(AyuGramPluginWebData.cookies(self.name))
        case "web.setCookie":
            return .value(AyuGramPluginWebData.setCookie(self.name, arguments.object(0)))
        case "web.clear":
            return .value(AyuGramPluginWebData.clear(self.name, arguments.values.first as? [String] ?? []))
        case "plugins.list":
            return .value(manager.pythonPlugins())
        case "plugins.info":
            return .value(manager.pythonPlugin(arguments.string(0) ?? ""))
        case "plugins.openSettings":
            let name = arguments.string(0) ?? ""
            DispatchQueue.main.async {
                manager.openSettings(name)
            }
            return .value(true)
        case "notify.show":
            manager.notify(self, arguments.object(0))
            return .value(true)
        case "notify.cancel":
            manager.cancelNotification(self, arguments.string(0) ?? "")
            return .value(true)
        default:
            if method.hasPrefix("pil.") {
                switch self.imaging.call(method: method, args: arguments.values) {
                case let .success(value):
                    return .value(value)
                case let .failure(error):
                    return .failure(error.localizedDescription)
                }
            }
            return self.telegramCall(method, arguments) ?? self.screenCall(method, arguments) ?? self.audioCall(method, arguments) ?? self.deviceCall(method, arguments) ?? self.playerCall(method, arguments) ?? super.call(method, arguments)
        }
    }

    override func post(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard self.isCurrent, let manager = self.manager else {
            completion(.unloaded)
            return
        }
        if AyuGramPythonRuntime.requirement(method) == "telegram.api" || method == "tl.invoke" || method == "tl.process", !self.has("telegram.api") {
            manager.access("telegram.api", for: self, completion: { allowed in
                if allowed {
                    self.post(method, arguments, completion: completion)
                } else {
                    completion(.failure("access to Telegram requests is not allowed for this plugin"))
                }
            })
            return
        }
        if let refusal = self.refusal(method) {
            completion(refusal)
            return
        }
        if self.telegramPost(method, arguments, completion: completion) || self.screenPost(method, arguments, completion: completion) || self.audioPost(method, arguments, completion: completion) || self.devicePost(method, arguments, completion: completion) || self.playerPost(method, arguments, completion: completion) {
            return
        }
        switch method {
        case "plugins.setEnabled", "plugins.remove", "plugins.install":
            manager.managePlugins(self, method, arguments, completion: completion)
        default:
            super.post(method, arguments, completion: completion)
        }
    }
}
