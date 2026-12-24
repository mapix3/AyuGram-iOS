import Foundation
import UIKit
import CryptoKit
import Display
import SwiftSignalKit
import Postbox
import TelegramCore
import AccountContext
import TelegramPresentationData
import TelegramUIPreferences
import PresentationDataUtils
import PromptUI
import SGSimpleSettings
import SGStrings

enum AyuGramPushRelay {
    static let barkAppStoreURL = URL(string: "https://apps.apple.com/app/id1403753865")!

    private static let barkKeyDefaultsKey = "ayuGram.pushRelay.barkKey"
    private static let keysDefaultsKey = "ayuGram.pushRelay.keys"
    private static let subscriptionDefaultsKey = "ayuGram.pushRelay.subscription"

    static var barkKey: String? {
        guard !UserDefaults.standard.bool(forKey: disablePendingKey) else { return nil }
        return UserDefaults.standard.string(forKey: barkKeyDefaultsKey)
    }

    private static var activeKey: String? {
        guard AyuGramServer.isEnabled, let barkKey, !barkKey.isEmpty else {
            return nil
        }
        return barkKey
    }

    /// Bark's `bark` scheme is listed in LSApplicationQueriesSchemes.
    static var isBarkInstalled: Bool {
        return URL(string: "bark://").map { UIApplication.shared.canOpenURL($0) } == true
    }

    /// The key from whatever the Bark app lets you copy: the key itself, a link
    /// (`https://api.day.app/KEY/...`), a `GET` line, a `curl` command or its JSON body
    /// (`"device_key": "KEY"`). Returns "" for empty input and nil when no key is found.
    static func parseBarkKey(_ input: String) -> String? {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.isEmpty {
            return ""
        }
        let patterns = [
            "\"device_key\"\\s*:\\s*\"([A-Za-z0-9]+)\"",
            "device_key=([A-Za-z0-9]+)",
            "https?://[^/\\s\"']+/([A-Za-z0-9]+)(?=[/?#\\s\"']|$)"
        ]
        var candidates: [String] = []
        let range = NSRange(text.startIndex ..< text.endIndex, in: text)
        for pattern in patterns {
            guard let expression = try? NSRegularExpression(pattern: pattern) else {
                continue
            }
            for match in expression.matches(in: text, range: range) {
                if let captured = Range(match.range(at: 1), in: text) {
                    candidates.append(String(text[captured]))
                }
            }
        }
        if candidates.isEmpty, !text.contains("://") {
            candidates.append(text.trimmingCharacters(in: CharacterSet(charactersIn: "/")))
        }
        return candidates.first(where: isBarkKey)
    }

    private static func isBarkKey(_ key: String) -> Bool {
        guard key.count >= 8, key.count <= 64, key.unicodeScalars.allSatisfy({ CharacterSet.alphanumerics.contains($0) && $0.isASCII }) else {
            return false
        }
        // Bark's settings also show the 64-digit APNs device token, which is not the key.
        if key.count == 64, key.unicodeScalars.allSatisfy({ CharacterSet(charactersIn: "0123456789abcdefABCDEF").contains($0) }) {
            return false
        }
        return true
    }

    /// Private key d (32) | public key (65, uncompressed) | auth secret (16), made once per install.
    private static func subscriptionKeys() -> Data {
        if let keys = UserDefaults.standard.data(forKey: keysDefaultsKey), keys.count == 113 {
            return keys
        }
        let privateKey = P256.KeyAgreement.PrivateKey()
        let auth = SymmetricKey(size: .init(bitCount: 128)).withUnsafeBytes { Data($0) }
        let keys = privateKey.rawRepresentation + privateKey.publicKey.x963Representation + auth
        UserDefaults.standard.set(keys, forKey: keysDefaultsKey)
        return keys
    }

    private static func base64url(_ data: Data) -> String {
        return data.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }

    private static let taggedDefaultsKey = "ayuGram.pushRelay.tagged"

    private static func subscription(barkKey: String, account: EnginePeer.Id? = nil) -> String {
        let keys = subscriptionKeys()
        let endpoint = AyuGramServer.address + "/p/" + base64url(keys + Data(barkKey.utf8)) + (account.map { "?a=" + ayuGramPushAccountTag($0) } ?? "")
        let json: [String: Any] = ["endpoint": endpoint, "keys": ["p256dh": base64url(keys.subdata(in: 32 ..< 97)), "auth": base64url(keys.subdata(in: 97 ..< 113))]]
        guard let data = try? JSONSerialization.data(withJSONObject: json, options: [.sortedKeys, .withoutEscapingSlashes]) else {
            return ""
        }
        return String(decoding: data, as: UTF8.self)
    }

    private static func engines(context: AccountContext) -> Signal<[TelegramEngine], NoError> {
        return context.sharedContext.activeAccountContexts
        |> take(1)
        |> map { _, accounts, _ in
            return accounts.map { $0.1.engine }
        }
    }

    private struct Target: Equatable {
        let engine: TelegramEngine
        let allowed: Bool

        static func == (lhs: Target, rhs: Target) -> Bool {
            return lhs.engine.account === rhs.engine.account && lhs.allowed == rhs.allowed
        }

        var id: String { String(self.engine.account.id.int64) }
    }

    private struct RegistrationResult {
        let id: String
        let removed: String?
        let error: String?
    }

    private static let registrationsKey = "ayuGram.pushRelay.registrations"
    private static let disablePendingKey = "ayuGram.pushRelay.disablePending"
    private static let scopeDisposable = MetaDisposable()
    private static var targets: [Target]?
    private static var updating = false
    private static var pendingUpdate = false
    private static var needsRetry = false
    private static var requestedKey: String?
    private static var applyCompletion: ((String?) -> Void)?

    static func apply(context: AccountContext, barkKey: String, completion: @escaping (String?) -> Void) {
        guard applyCompletion == nil else {
            completion("UPDATE_IN_PROGRESS")
            return
        }
        requestedKey = barkKey
        applyCompletion = completion
        observeScope(context: context)
    }

    private static func observeScope(context: AccountContext) {
        targets = nil
        let defaults = UserDefaults.standard
        guard requestedKey != nil || barkKey != nil || defaults.bool(forKey: disablePendingKey) || defaults.dictionary(forKey: registrationsKey)?.isEmpty == false else {
            scopeDisposable.set(nil)
            return
        }
        let allAccounts = context.sharedContext.accountManager.sharedData(keys: [ApplicationSpecificSharedDataKeys.inAppNotificationSettings])
        |> map { data -> Bool in
            let settings = data.entries[ApplicationSpecificSharedDataKeys.inAppNotificationSettings]?.get(InAppNotificationSettings.self) ?? InAppNotificationSettings.defaultSettings
            return settings.displayNotificationsFromAllAccounts
        }
        |> distinctUntilChanged
        scopeDisposable.set((combineLatest(queue: .mainQueue(), context.sharedContext.activeAccountContexts, allAccounts)
        |> map { accounts, all -> [Target] in
            return accounts.accounts.map { id, context, _ in
                Target(engine: context.engine, allowed: AyuGramNotificationPolicy.allows(accountId: id.int64, primaryId: accounts.primary?.account.id.int64, allAccounts: all))
            }
        }
        |> distinctUntilChanged
        |> deliverOnMainQueue).startStrict(next: { scope in
            targets = scope
            syncRegistrations()
        }))
    }

    private static func syncRegistrations() {
        guard let targets else { return }
        if updating {
            pendingUpdate = true
            return
        }
        guard !targets.isEmpty else {
            let completion = applyCompletion
            requestedKey = nil
            applyCompletion = nil
            completion?("NO_ACCOUNT")
            return
        }
        let defaults = UserDefaults.standard
        var known = defaults.dictionary(forKey: registrationsKey) as? [String: [String]] ?? [:]
        if defaults.object(forKey: registrationsKey) == nil, let previousKey = defaults.string(forKey: barkKeyDefaultsKey), !previousKey.isEmpty {
            let legacy = defaults.string(forKey: subscriptionDefaultsKey) ?? subscription(barkKey: previousKey)
            for target in targets {
                known[target.id] = [subscription(barkKey: previousKey, account: target.engine.account.peerId)]
                if !defaults.bool(forKey: taggedDefaultsKey), !legacy.isEmpty {
                    known[target.id, default: []].append(legacy)
                }
            }
            defaults.set(known, forKey: registrationsKey)
        }
        if let key = requestedKey {
            requestedKey = nil
            if key.isEmpty {
                defaults.set(true, forKey: disablePendingKey)
            } else {
                defaults.set(key, forKey: barkKeyDefaultsKey)
                defaults.removeObject(forKey: disablePendingKey)
            }
        }
        let desiredKey = AyuGramServer.isEnabled ? barkKey : nil
        var requests: [Signal<RegistrationResult, NoError>] = []
        for target in targets {
            let id = target.id
            let desired = target.allowed ? desiredKey.map { subscription(barkKey: $0, account: target.engine.account.peerId) } : nil
            let api = target.engine.accountData
            for old in Set(known[id] ?? []) where old != desired {
                requests.append(api.ayuUnregisterWebPush(subscription: old)
                |> timeout(20.0, queue: Queue.mainQueue(), alternate: .single("UNREGISTER_TIMEOUT"))
                |> take(1)
                |> map { RegistrationResult(id: id, removed: $0 == nil ? old : nil, error: $0) })
            }
            if let desired, !desired.isEmpty {
                if known[id]?.contains(desired) != true {
                    known[id, default: []].append(desired)
                }
                requests.append(api.ayuRegisterWebPush(subscription: desired)
                |> timeout(20.0, queue: Queue.mainQueue(), alternate: .single("REGISTER_TIMEOUT"))
                |> take(1)
                |> map { RegistrationResult(id: id, removed: nil, error: $0) })
            }
        }
        updating = true
        needsRetry = false
        defaults.set(known, forKey: registrationsKey)
        let results: Signal<[RegistrationResult], NoError> = requests.isEmpty ? .single([]) : combineLatest(requests)
        let submitted = known
        let _ = (results
        |> take(1)
        |> deliverOnMainQueue).startStandalone(next: { results in
            var known = submitted
            for result in results {
                if let removed = result.removed {
                    known[result.id]?.removeAll(where: { $0 == removed })
                }
            }
            known = known.filter { !$0.value.isEmpty }
            defaults.set(known, forKey: registrationsKey)
            defaults.removeObject(forKey: subscriptionDefaultsKey)
            defaults.set(true, forKey: taggedDefaultsKey)
            var error = results.compactMap { $0.error }.first
            if desiredKey == nil {
                if known.isEmpty && error == nil {
                    if barkKey == nil {
                        defaults.removeObject(forKey: barkKeyDefaultsKey)
                        defaults.removeObject(forKey: disablePendingKey)
                    }
                } else if error == nil {
                    error = "UNREGISTER_PENDING"
                }
            } else if !targets.contains(where: { $0.allowed }) {
                error = error ?? "NO_ACTIVE_ACCOUNT"
            }
            updating = false
            needsRetry = error != nil
            if pendingUpdate || requestedKey != nil {
                pendingUpdate = false
                syncRegistrations()
                return
            }
            let completion = applyCompletion
            applyCompletion = nil
            completion?(error)
            if completion != nil {
                updateActivity()
            }
            if desiredKey == nil && !needsRetry {
                scopeDisposable.set(nil)
                AyuGramPushRelay.targets = nil
            }
        })
    }

    private final class BackgroundTask {
        var id: UIBackgroundTaskIdentifier = .invalid
    }

    private static var activityObservers: [NSObjectProtocol] = []
    private static var openChat: EnginePeer.Id?
    private static var activityTimer: Foundation.Timer?
    private static let activitySeconds = 90
    private static let activityInterval: TimeInterval = 45.0

    static func renew(context: AccountContext) {
        collectContext = context
        observeScope(context: context)
        for observer in activityObservers {
            NotificationCenter.default.removeObserver(observer)
        }
        activityObservers = [
            NotificationCenter.default.addObserver(forName: AyuGramServer.didChange, object: nil, queue: .main, using: { [weak context] _ in
                guard let context else {
                    return
                }
                observeScope(context: context)
                updateActivity()
            }),
            NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main, using: { _ in
                if needsRetry { syncRegistrations() }
                updateActivity()
                if let openChat {
                    chatOpened(peerId: openChat)
                }
                Queue.mainQueue().after(2.0, {
                    clearReadChats()
                })
                Queue.mainQueue().after(8.0, {
                    collectDeleted()
                })
            }),
            NotificationCenter.default.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main, using: { _ in
                updateActivity()
            }),
            NotificationCenter.default.addObserver(forName: Notification.Name("AyuGramChatOpened"), object: nil, queue: .main, using: { notification in
                if let peerId = notification.userInfo?["peerId"] as? EnginePeer.Id {
                    openChat = peerId
                    chatOpened(peerId: peerId)
                }
            }),
            NotificationCenter.default.addObserver(forName: Notification.Name("AyuGramChatClosed"), object: nil, queue: .main, using: { notification in
                if let peerId = notification.userInfo?["peerId"] as? EnginePeer.Id, openChat == peerId {
                    openChat = nil
                    chatOpened(peerId: peerId)
                }
            })
        ]
        Queue.mainQueue().after(4.0, {
            clearReadChats()
        })
        updateActivity()
        Queue.mainQueue().after(10.0, {
            collectDeleted()
        })
    }

    private static weak var collectContext: AccountContext?
    private static var collecting = false
    private static let ackDefaultsKey = "ayuGram.pushRelay.ack"

    /// Fetches messages the relay saw deleted while AyuGram was closed and keeps them.
    static func collectDeleted() {
        guard let context = collectContext, let barkKey = activeKey, AyuGramSettings.shared.snapshot.messageHistory, !collecting else {
            return
        }
        let ack = UserDefaults.standard.stringArray(forKey: ackDefaultsKey) ?? []
        let json: [String: Any] = ["barkKey": barkKey, "ack": ack]
        guard let url = AyuGramServer.url("/deleted/" + activityId(barkKey: barkKey)), let body = try? JSONSerialization.data(withJSONObject: json) else {
            return
        }
        collecting = true
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body
        request.timeoutInterval = 20.0
        URLSession.shared.dataTask(with: request, completionHandler: { data, response, _ in
            DispatchQueue.main.async {
                guard (response as? HTTPURLResponse)?.statusCode == 200, let data, let entries = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else {
                    collecting = false
                    return
                }
                UserDefaults.standard.removeObject(forKey: ackDefaultsKey)
                let ids = entries.compactMap { $0["id"] as? String }
                if ids.isEmpty {
                    collecting = false
                    return
                }
                keepDeleted(context: context, messages: decodeDeleted(entries), completion: {
                    UserDefaults.standard.set(ids, forKey: ackDefaultsKey)
                    collecting = false
                    if ids.count >= 300 {
                        collectDeleted()
                    }
                })
            }
        }).resume()
    }

    private static func base64urlDecode(_ text: String) -> Data? {
        var value = text.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        while value.count % 4 != 0 {
            value += "="
        }
        return Data(base64Encoded: value)
    }

    /// Removes the notifications of chats that are read by now, or where the last message is
    /// the user's own: read on another device, or answered from anywhere.
    static func clearReadChats() {
        guard let context = collectContext, let barkKey = activeKey, let url = AyuGramServer.url("/shown/" + activityId(barkKey: barkKey)), let body = try? JSONSerialization.data(withJSONObject: ["barkKey": barkKey]) else {
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body
        request.timeoutInterval = 15.0
        URLSession.shared.dataTask(with: request, completionHandler: { data, response, _ in
            guard (response as? HTTPURLResponse)?.statusCode == 200, let data, let entries = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else {
                return
            }
            for entry in entries {
                guard let chat = entry["chat"] as? String, let peerId = relayPeerId(chat: chat) else {
                    continue
                }
                let maxId = (entry["maxId"] as? NSNumber)?.int32Value ?? 0
                let _ = (context.engine.data.get(
                    TelegramEngine.EngineData.Item.Messages.PeerReadCounters(id: peerId),
                    TelegramEngine.EngineData.Item.Messages.TopMessage(id: peerId)
                )
                |> deliverOnMainQueue).startStandalone(next: { counters, topMessage in
                    var answered = false
                    if let topMessage, !topMessage.flags.contains(.Incoming), topMessage.id.id >= maxId {
                        answered = true
                    }
                    if !counters.isUnread || answered {
                        chatOpened(peerId: peerId)
                    }
                })
            }
        }).resume()
    }

    private static func relayPeerId(chat: String) -> EnginePeer.Id? {
        let kinds: [(String, EnginePeer.Id.Namespace)] = [("user", Namespaces.Peer.CloudUser), ("chat", Namespaces.Peer.CloudGroup), ("channel", Namespaces.Peer.CloudChannel)]
        for (prefix, namespace) in kinds where chat.hasPrefix(prefix) {
            if let value = Int64(chat.dropFirst(prefix.count)) {
                return EnginePeer.Id(namespace: namespace, id: EnginePeer.Id.Id._internalFromInt64Value(value))
            }
        }
        return nil
    }

    private static func decodeDeleted(_ entries: [[String: Any]]) -> [AyuGramRelayedDeletedMessage] {
        let auth = subscriptionKeys().subdata(in: 97 ..< 113)
        let key = SymmetricKey(data: Data(SHA256.hash(data: Data("ayugram-stash|".utf8) + auth)))
        let now = Int32(Date().timeIntervalSince1970)
        var result: [AyuGramRelayedDeletedMessage] = []
        for entry in entries {
            guard let ivText = entry["iv"] as? String, let sealedText = entry["data"] as? String, let iv = base64urlDecode(ivText), let sealed = base64urlDecode(sealedText), iv.count == 12, sealed.count > 16,
                  let box = try? AES.GCM.SealedBox(combined: iv + sealed), let plain = try? AES.GCM.open(box, using: key),
                  let record = (try? JSONSerialization.jsonObject(with: plain)) as? [String: Any],
                  let chat = record["chat"] as? String, let message = (record["msg"] as? NSNumber)?.int32Value, let peerId = relayPeerId(chat: chat) else {
                continue
            }
            let authorId = (record["from"] as? String).flatMap { Int64($0) }.map { EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value($0)) }
            let text = (record["text"] as? String) ?? ""
            let date = (record["date"] as? NSNumber)?.int32Value ?? now
            let deletedAt = (entry["deletedAt"] as? NSNumber)?.int32Value ?? now
            result.append(AyuGramRelayedDeletedMessage(peerId: peerId, messageId: message, authorId: authorId, text: text, timestamp: date, deletedAt: deletedAt))
        }
        return result
    }

    private static func keepDeleted(context: AccountContext, messages: [AyuGramRelayedDeletedMessage], completion: @escaping () -> Void) {
        let _ = (engines(context: context)
        |> mapToSignal { engines -> Signal<Void, NoError> in
            var signal: Signal<[AyuGramRelayedDeletedMessage], NoError> = .single(messages)
            for engine in engines {
                signal = signal
                |> mapToSignal { remaining -> Signal<[AyuGramRelayedDeletedMessage], NoError> in
                    if remaining.isEmpty {
                        return .single([])
                    }
                    return engine.ayuGramKeepRelayedDeletedMessages(remaining)
                }
            }
            return signal
            |> map { _ -> Void in
                return Void()
            }
        }
        |> take(1)
        |> deliverOnMainQueue).startStandalone(next: { _ in
            completion()
        })
    }

    private static func updateActivity() {
        activityTimer?.invalidate()
        activityTimer = nil
        guard let barkKey = activeKey else {
            return
        }
        if UIApplication.shared.applicationState == .background {
            sendActivity(barkKey: barkKey, seconds: 0)
            return
        }
        sendActivity(barkKey: barkKey, seconds: activitySeconds)
        let timer = Foundation.Timer(timeInterval: activityInterval, repeats: true, block: { _ in
            guard let barkKey = activeKey, UIApplication.shared.applicationState != .background else {
                return
            }
            sendActivity(barkKey: barkKey, seconds: activitySeconds)
        })
        RunLoop.main.add(timer, forMode: .common)
        activityTimer = timer
    }

    private static func activityId(barkKey: String) -> String {
        return base64url(Data(SHA256.hash(data: Data(("ayugram-active|" + barkKey).utf8))))
    }

    private static func sendActivity(barkKey: String, seconds: Int) {
        post(path: "/active/" + activityId(barkKey: barkKey), body: Data(String(seconds).utf8))
    }

    static func chatOpened(peerId: EnginePeer.Id) {
        guard let barkKey = activeKey else {
            return
        }
        let kind: String
        switch peerId.namespace {
        case Namespaces.Peer.CloudUser:
            kind = "user"
        case Namespaces.Peer.CloudGroup:
            kind = "chat"
        case Namespaces.Peer.CloudChannel:
            kind = "channel"
        default:
            return
        }
        let json: [String: Any] = ["barkKey": barkKey, "chat": kind + String(peerId.id._internalGetInt64Value())]
        guard let body = try? JSONSerialization.data(withJSONObject: json) else {
            return
        }
        post(path: "/seen/" + activityId(barkKey: barkKey), body: body)
    }

    private static func post(path: String, body: Data) {
        guard let url = AyuGramServer.url(path) else {
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.httpBody = body
        request.timeoutInterval = 15.0
        let task = BackgroundTask()
        let finish: () -> Void = {
            if task.id != .invalid {
                UIApplication.shared.endBackgroundTask(task.id)
                task.id = .invalid
            }
        }
        task.id = UIApplication.shared.beginBackgroundTask(withName: "AyuGramPushRelay", expirationHandler: finish)
        URLSession.shared.dataTask(with: request, completionHandler: { _, _, _ in
            DispatchQueue.main.async(execute: finish)
        }).resume()
    }
}

/// Asks for the Bark key. When Bark is not found, explains where the key comes from and
/// offers both the App Store and entering the key: LiveContainer and some installers answer
/// app queries with their own list, so an installed Bark can look missing.
func ayuGramSetUpBark(context: AccountContext, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    guard AyuGramServer.isEnabled else {
        ayuGramWithServer(context: context, present: present) {
            ayuGramSetUpBark(context: context, present: present)
        }
        return
    }
    let askForKey: () -> Void = {
        present(ayuGramBarkKeyPrompt(context: context, present: present))
    }
    if AyuGramPushRelay.isBarkInstalled {
        askForKey()
        return
    }
    present(textAlertController(context: context, title: i18n("Ayu.BarkFixTitle", locale), text: i18n("Ayu.BarkHowTo", locale), actions: [
        TextAlertAction(type: .genericAction, title: "App Store", action: {
            UIApplication.shared.open(AyuGramPushRelay.barkAppStoreURL, options: [:], completionHandler: nil)
        }),
        TextAlertAction(type: .defaultAction, title: i18n("Ayu.BarkEnterKey", locale), action: askForKey),
        TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {})
    ], actionLayout: .vertical))
}

private func ayuGramBarkKeyPrompt(context: AccountContext, present: @escaping (ViewController) -> Void) -> ViewController {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let result: (String) -> Void = { text in
        present(textAlertController(context: context, title: nil, text: text, actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})]))
    }
    return promptController(context: context, text: i18n("Ayu.BarkPrompt", locale), value: AyuGramPushRelay.barkKey ?? "", placeholder: "Bark key", characterLimit: 200, apply: { value in
        guard let value else {
            return
        }
        guard let key = AyuGramPushRelay.parseBarkKey(value) else {
            result(i18n("Ayu.BarkInvalid", locale))
            return
        }
        AyuGramPushRelay.apply(context: context, barkKey: key, completion: { error in
            // Redraws the settings row's title.
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
            if let error {
                result(i18n("Ayu.BarkFailed", locale, error))
            } else if key.isEmpty {
                result(i18n("Ayu.BarkDisabled", locale))
            } else {
                result(i18n("Ayu.BarkEnabled", locale))
            }
        })
    })
}

/// A short one-way tag for an account, so the push relay can tell accounts apart without their ids.
public func ayuGramPushAccountTag(_ peerId: EnginePeer.Id) -> String {
    let digest = SHA256.hash(data: Data("ayugram-push-account|\(peerId.toInt64())".utf8))
    return String(digest.map { String(format: "%02x", $0) }.joined().prefix(12))
}
