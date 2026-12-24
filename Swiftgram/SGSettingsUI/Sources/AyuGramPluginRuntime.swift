import Foundation
import UIKit
import TelegramCore
import SGSimpleSettings

class AyuGramPluginRuntime {
    let info: AyuGramPluginInfo
    let directory: URL
    let accountPeerId: EnginePeer.Id
    let policy: AyuGramPluginPolicy
    let store: AyuGramPluginStore
    let menuToken = UUID()
    weak var manager: AyuGramPluginManager?
    private let lock = NSLock()
    private var granted: Set<String>
    private var interceptNames = Set<String>()
    private var patterns = Set<String>()
    private var settingsReady = false
    private var forgeries = Set<String>()
    private var skipped: [String] = []

    init(info: AyuGramPluginInfo, directory: URL, manager: AyuGramPluginManager, accountPeerId: EnginePeer.Id) {
        self.info = info
        self.directory = directory
        self.manager = manager
        self.accountPeerId = accountPeerId
        self.policy = AyuGramPluginPolicy(permissions: Set(info.permissions), domains: info.domains, allowHTTP: false)
        self.granted = Set(info.permissions)
        self.store = AyuGramPluginStore(url: AyuGramPluginStorage.child("kv.json", in: directory))
    }

    func guarded<T>(_ body: () -> T) -> T {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return body()
    }

    var isCurrent: Bool {
        return self.manager?.isActive(self) ?? false
    }

    var isRunning: Bool {
        return self.manager?.runtime(self.info.id) === self
    }

    var hasSettings: Bool {
        return self.guarded { self.settingsReady }
    }

    func has(_ permission: String) -> Bool {
        return self.guarded { self.granted.contains(permission) }
    }

    func grant(_ permission: String) {
        self.guarded {
            _ = self.granted.insert(permission)
        }
    }

    func intercepts(_ name: String) -> Bool {
        return self.has("messages.intercept") && self.guarded { self.interceptNames.contains(name) }
    }

    func subscribes(_ name: String) -> Bool {
        return self.guarded { self.patterns }.contains(where: { ayuGramPluginPatternMatches($0, name) })
    }

    func log(_ level: String, _ text: String) {
        self.manager?.appendLog(pluginId: self.info.id, level: level, text: text)
    }

    func noticed(_ forgery: AyuGramPluginForgery) -> Bool {
        return self.guarded { self.forgeries.insert(String(forgery.kind.rawValue) + forgery.name).inserted }
    }

    var unsupported: [String] {
        return self.guarded { self.skipped }
    }

    func skip(_ feature: String) {
        self.guarded {
            if !feature.isEmpty, self.skipped.count < 40, !self.skipped.contains(feature) {
                self.skipped.append(feature)
            }
        }
    }

    func announceSettings() {
        let changed = self.guarded { () -> Bool in
            let changed = !self.settingsReady
            self.settingsReady = true
            return changed
        }
        if changed {
            DispatchQueue.main.async {
                NotificationCenter.default.post(name: AyuGramPluginManager.didChange, object: nil)
            }
        }
    }

    func start() {
    }

    func stop(_ completion: @escaping () -> Void) {
        self.store.close()
        completion()
    }

    func emit(name: String, payload: [String: Any]) {
    }

    func tapped(_ item: AyuGramPluginMenuItem, payload: [String: Any], held: Bool) {
    }

    func beforeSend(_ payload: [String: Any], completion: @escaping ([String: Any]?) -> Void) {
        completion(nil)
    }

    class func requirement(_ method: String) -> String? {
        switch method {
        case "messages.getList", "messages.currentChat", "messages.currentDialog":
            return "messages.read"
        case "messages.send", "messages.sendDialog", "messages.editDialog", "messages.sendFile":
            return "messages.send"
        case "intercept.register":
            return "messages.intercept"
        case "accounts.getMe", "accounts.myId":
            return "account.basic"
        case "menu.addItem", "menu.removeItem", "ui.androidDialog", "ui.androidPrompt", "ui.androidToast":
            return "ui.inject"
        case "net.fetch":
            return "network.client"
        case "notifications.show":
            return "notifications"
        case "ayu.translate":
            return "translate"
        default:
            return nil
        }
    }

    func refusal(_ method: String) -> AyuGramPluginReply? {
        guard self.isCurrent else {
            return .unloaded
        }
        if let permission = type(of: self).requirement(method), !self.has(permission) {
            return .failure("permission " + permission + " is not granted")
        }
        return nil
    }

    func call(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply {
        if let refusal = self.refusal(method) {
            return refusal
        }
        switch method {
        case "events.subscribe":
            guard let pattern = arguments.string(0) else {
                return .arguments
            }
            guard self.policy.mayReceive(pattern) else {
                return .failure("permission messages.read is not granted")
            }
            self.guarded {
                _ = self.patterns.insert(pattern)
            }
            return .value(true)
        case "intercept.register":
            guard let name = arguments.string(0) else {
                return .arguments
            }
            self.guarded {
                _ = self.interceptNames.insert(name)
            }
            return .value(true)
        case "kv.get":
            return .value(self.store.value(arguments.string(0) ?? ""))
        case "kv.set":
            guard let key = arguments.string(0) else {
                return .failure("bad key")
            }
            self.store.set(key, arguments[1])
            return .value(true)
        case "kv.delete", "kv.remove":
            self.store.set(arguments.string(0) ?? "", nil)
            return .value(true)
        case "kv.keys":
            return .value(self.store.keys(arguments.string(0) ?? ""))
        case "kv.clear":
            self.store.clear(arguments.string(0) ?? "")
            return .value(true)
        case "messages.currentDialog":
            return .value(self.manager?.currentPeer.map { ayuGramDialogId($0) } ?? 0)
        case "menu.addItem":
            return self.addMenuItem(arguments.object(0))
        case "menu.removeItem":
            self.manager?.removeMenuItem(arguments.string(0) ?? "", from: self)
            return .value(true)
        case "ui.toast", "ui.androidToast":
            let text = String((arguments.string(0) ?? "").prefix(300))
            DispatchQueue.main.async {
                guard self.isCurrent, method == "ui.toast" || self.manager?.canPresent(for: self) == true else {
                    return
                }
                self.manager?.toast(text, title: self.info.name)
            }
            return .value(true)
        case "system.clipboardGet":
            return .value(ayuGramPluginOnMain { UIPasteboard.general.string } ?? nil)
        case "system.clipboardSet":
            let text = arguments.string(0) ?? ""
            let done: Bool? = ayuGramPluginOnMain {
                guard self.isCurrent else {
                    return false
                }
                UIPasteboard.general.string = text
                return true
            }
            return .value(done ?? false)
        case "system.openURL", "chat.openURL":
            guard let text = arguments.string(0), let url = AyuGramPluginRuntime.link(text) else {
                return .failure("only http, https and tg links can be opened")
            }
            DispatchQueue.main.async {
                guard self.isCurrent else {
                    return
                }
                self.manager?.openURL(url)
            }
            return .value(true)
        case "system.haptic", "ui.haptic":
            let kind = arguments.string(0) ?? "light"
            DispatchQueue.main.async {
                AyuGramPluginRuntime.haptic(kind)
            }
            return .value(true)
        default:
            return .failure("unknown method " + method)
        }
    }

    func post(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        completion(.failure("unknown method " + method))
    }

    static func link(_ text: String) -> URL? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: trimmed) ?? trimmed.addingPercentEncoding(withAllowedCharacters: .urlFragmentAllowed).flatMap(URL.init(string:)), ["http", "https", "tg", "ayugram", "tonsite", "ton", "mailto", "tel"].contains(url.scheme?.lowercased() ?? "") else {
            return nil
        }
        return url
    }

    static func haptic(_ kind: String) {
        switch kind {
        case "success":
            UINotificationFeedbackGenerator().notificationOccurred(.success)
        case "warning":
            UINotificationFeedbackGenerator().notificationOccurred(.warning)
        case "error":
            UINotificationFeedbackGenerator().notificationOccurred(.error)
        case "selection":
            UISelectionFeedbackGenerator().selectionChanged()
        case "heavy":
            UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
        case "medium":
            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        default:
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
        }
    }

    private func addMenuItem(_ item: [String: Any]) -> AyuGramPluginReply {
        guard let manager = self.manager, let id = item.text("id"), let title = item.text("title") else {
            return .failure("menu item needs id and title")
        }
        let locale = manager.languageCode
        let normalized = AyuGramPluginTranslator.shared.normalizeLanguage(locale)
        var entry = AyuGramPluginMenuItem(runtimeToken: self.menuToken, pluginId: self.info.id, itemId: id, title: String(title.prefix(60)), hookName: item.text("hookName") ?? id, locations: item["locations"] as? [String] ?? ["message"])
        entry.icon = item.text("icon")
        entry.subtitle = item.text("subtitle").map { String($0.prefix(120)) }
        entry.priority = Int(item.number("priority") ?? 0)
        entry.isDynamic = item.flag("dynamic")
        entry.isConditional = entry.isDynamic || item.flag("conditional")
        if entry.isDynamic {
            manager.setMenuItem(entry, from: self)
            return .value(true)
        }
        if let titles = item["titles"] as? [String: String], let localized = titles[normalized] ?? titles[locale], !localized.isEmpty {
            entry.title = String(localized.prefix(60))
            manager.setMenuItem(entry, from: self)
            return .value(true)
        }
        manager.setMenuItem(entry, from: self)
        if AyuGramPluginTranslator.enabled {
            let original = entry
            AyuGramPluginTranslator.shared.translateUIString(original.title, locale: locale, completion: { [weak self] translated in
                guard let self, translated != original.title else {
                    return
                }
                var updated = original
                updated.title = String(translated.prefix(60))
                self.manager?.setMenuItem(updated, from: self)
            })
        }
        return .value(true)
    }
}

func ayuGramPluginPatternMatches(_ pattern: String, _ name: String) -> Bool {
    if pattern == "*" || pattern == name {
        return true
    }
    if pattern.hasSuffix(".*") {
        return name.hasPrefix(String(pattern.dropLast()))
    }
    if pattern.hasPrefix("*.") {
        return name.hasSuffix(String(pattern.dropFirst()))
    }
    return false
}
