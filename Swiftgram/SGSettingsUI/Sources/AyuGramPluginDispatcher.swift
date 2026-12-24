import Foundation
import UniformTypeIdentifiers
import Postbox
import TelegramCore
import SGSimpleSettings

final class AyuGramPluginDispatcher {
    static let methods: AyuGramPluginMethods = {
        let schema = try? String(contentsOfFile: AyuGramPythonHost.Configuration.schemaPath, encoding: .utf8)
        return AyuGramPluginMethods(schema: schema ?? "")
    }()

    private typealias Question = (AyuGramPythonRuntime, Data, @escaping (AyuGramPluginVerdict) -> Void) -> Void

    weak var manager: AyuGramPluginManager?
    private let lock = NSLock()
    private var replacements = Set<Int64>()

    private(set) lazy var traffic = AyuGramPluginTraffic(request: { [weak self] name, data, check, completion in
        guard let self, !AyuGramPluginMethods.isPrivate(name) else {
            completion(.keep)
            return
        }
        self.pass(self.runtimes { $0.wantsRequest(name) }, data: data, isChanged: false, check: check, isRequest: true, ask: { runtime, data, answer in
            runtime.intercept("request", ["name": name, "data": data.base64EncodedString()], timeout: 2.5, completion: answer)
        }, completion: completion)
    }, response: { [weak self] name, data, code, text, check, completion in
        guard let self, !AyuGramPluginMethods.isPrivate(name) else {
            completion(.keep)
            return
        }
        self.pass(self.runtimes { $0.wantsResponse(name) }, data: data, isChanged: false, check: check, isRequest: false, ask: { runtime, data, answer in
            runtime.intercept("response", ["name": name, "data": data.base64EncodedString(), "code": Int(code), "text": text], timeout: 2.5, completion: answer)
        }, completion: completion)
    }, updates: { [weak self] data, check, completion in
        guard let self else {
            completion(.keep)
            return
        }
        self.pass(self.runtimes { !$0.updates.isEmpty }, data: data, isChanged: false, check: check, isRequest: false, ask: { runtime, data, answer in
            runtime.intercept("updates", ["data": data.base64EncodedString()], timeout: 1.2, completion: answer)
        }, completion: completion)
    })

    func startReplacement() -> Int64 {
        let token = Int64.random(in: 1 ... Int64.max)
        self.lock.lock()
        self.replacements.insert(token)
        self.lock.unlock()
        return token
    }

    func finishReplacement(_ token: Int64) -> Bool {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return self.replacements.remove(token) != nil
    }

    private func runtimes(_ matches: (AyuGramPluginInterest) -> Bool) -> ArraySlice<AyuGramPythonRuntime> {
        return (self.manager?.active ?? []).compactMap { $0 as? AyuGramPythonRuntime }.filter { matches($0.interest) }[...]
    }

    func interestChanged() {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        var merged = AyuGramPluginInterest()
        for case let runtime as AyuGramPythonRuntime in self.manager?.active ?? [] {
            merged.merge(runtime.interest)
        }
        self.traffic.interest = merged
    }

    private func pass(_ runtimes: ArraySlice<AyuGramPythonRuntime>, data: Data, isChanged: Bool, check: @escaping AyuGramPluginCheck, isRequest: Bool, ask: @escaping Question, completion: @escaping (AyuGramPluginVerdict) -> Void) {
        guard let runtime = runtimes.first else {
            completion(isChanged ? .replace(data) : .keep)
            return
        }
        ask(runtime, data, { verdict in
            var data = data
            var isChanged = isChanged
            if let forgery = check(verdict) {
                self.manager?.forged(runtime, forgery)
            } else {
                switch verdict {
                case .keep:
                    break
                case let .replace(updated):
                    if !isRequest || AyuGramPluginDispatcher.methods.permits(updated, insteadOf: data) {
                        data = updated
                        isChanged = true
                    } else {
                        runtime.log("warn", "A changed request was refused: a plugin cannot redirect payments, logins or deletions")
                    }
                default:
                    completion(verdict)
                    return
                }
            }
            self.pass(runtimes.dropFirst(), data: data, isChanged: isChanged, check: check, isRequest: isRequest, ask: ask, completion: completion)
        })
    }
}

extension AyuGramPluginManager {
    func interceptsSending(accountPeerId: Int64) -> Bool {
        return self.active.contains(where: { $0.accountPeerId.toInt64() == accountPeerId && $0.intercepts("message.beforeSend") })
    }

    func beforeSend(_ outgoing: AyuGramPluginOutgoing, completion: @escaping (AyuGramPluginSendDecision) -> Void) {
        if outgoing.token != 0, self.dispatcher.finishReplacement(outgoing.token) {
            completion(.keep)
            return
        }
        let runtimes = self.active.filter { $0.accountPeerId.toInt64() == outgoing.accountPeerId && $0.intercepts("message.beforeSend") }
        guard !outgoing.path.isEmpty else {
            self.beforeSend(runtimes[...], original: outgoing, current: outgoing, author: nil, completion: completion)
            return
        }
        let isShared = runtimes.contains(where: { $0.info.isPython })
        DispatchQueue.global(qos: .userInitiated).async {
            var prepared = outgoing
            prepared.path = isShared ? outgoing.exported() ?? "" : ""
            self.beforeSend(runtimes[...], original: prepared, current: prepared, author: nil, completion: completion)
        }
    }

    private func beforeSend(_ runtimes: ArraySlice<AyuGramPluginRuntime>, original: AyuGramPluginOutgoing, current: AyuGramPluginOutgoing, author: AyuGramPluginRuntime?, completion: @escaping (AyuGramPluginSendDecision) -> Void) {
        guard let runtime = runtimes.first else {
            if let author, current.path != original.path, !current.path.isEmpty {
                self.replaceFile(author, original: original, current: current, completion: completion)
            } else {
                completion(current == original ? .keep : .replace(current))
            }
            return
        }
        let payload = runtime.info.isPython ? current.payload : ["peerId": String(current.peerId), "dialogId": ayuGramDialogId(EnginePeer.Id(current.peerId)), "text": current.text]
        runtime.beforeSend(payload, completion: { result in
            if result?.flag("cancel") == true {
                completion(.cancel)
                return
            }
            var updated = current
            if let data = result?["data"] as? [String: Any] {
                updated.apply(data, isPython: runtime.info.isPython)
            }
            self.beforeSend(runtimes.dropFirst(), original: original, current: updated, author: updated.path != current.path ? runtime : author, completion: completion)
        })
    }

    private func replaceFile(_ runtime: AyuGramPluginRuntime, original: AyuGramPluginOutgoing, current: AyuGramPluginOutgoing, completion: @escaping (AyuGramPluginSendDecision) -> Void) {
        let token = self.dispatcher.startReplacement()
        let kind = current.media.isEmpty || current.media == "other" || current.media == "sticker" ? AyuGramPluginAttachment.kind(of: URL(fileURLWithPath: current.path)) : current.media
        let arguments = AyuGramPluginArguments([String(ayuGramDialogId(EnginePeer.Id(current.peerId))), current.path, kind, current.text, current.options])
        self.sendFile(runtime, arguments, token: token, completion: { [weak self] reply in
            if case let .failure(text) = reply {
                let _ = self?.dispatcher.finishReplacement(token)
                runtime.log("error", "The changed file was not sent, the original goes instead: " + text)
                var restored = current
                restored.path = original.path
                completion(restored == original ? .keep : .replace(restored))
            } else {
                completion(.cancel)
            }
        })
    }
}

private extension AyuGramPluginOutgoing {
    func exported() -> String? {
        let source = URL(fileURLWithPath: self.path)
        let size = ((try? FileManager.default.attributesOfItem(atPath: self.path))?[.size] as? NSNumber)?.int64Value ?? 0
        guard size > 0, size <= 200 * 1024 * 1024 else {
            return nil
        }
        let folder = AyuGramPythonHost.Configuration.cacheDirectory.appendingPathComponent("outgoing", isDirectory: true)
        AyuGramPluginOutgoing.clean(folder)
        let target = folder.appendingPathComponent(UUID().uuidString, isDirectory: true)
        guard (try? FileManager.default.createDirectory(at: target, withIntermediateDirectories: true)) != nil else {
            return nil
        }
        var name = self.fileName.replacingOccurrences(of: "/", with: "_").trimmingCharacters(in: CharacterSet(charactersIn: ". "))
        if name.isEmpty {
            let base = self.media.isEmpty ? "file" : self.media
            let known = UTType(mimeType: self.mime)?.preferredFilenameExtension ?? source.pathExtension
            name = known.isEmpty ? base : base + "." + known
        }
        let destination = target.appendingPathComponent(String(name.suffix(120)))
        return MediaBoxContent.export(path: self.path, to: destination.path) ? destination.path : nil
    }

    private static func clean(_ folder: URL) {
        let old = Date().addingTimeInterval(-3600.0)
        for item in (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.contentModificationDateKey])) ?? [] {
            if let date = (try? item.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate, date < old {
                try? FileManager.default.removeItem(at: item)
            }
        }
    }

    var options: [String: Any] {
        var result: [String: Any] = [
            "entities": self.entities.map { $0.dictionary },
            "silent": self.silent,
            "scheduleDate": Int(self.scheduleDate),
            "spoiler": self.spoiler,
            "invertMedia": self.invertMedia,
            "effectId": String(self.effectId),
            "ttl": Int(self.ttl),
            "threadId": String(self.threadId)
        ]
        if self.replyMessageId > 0 {
            result["replyTo"] = Int(self.replyMessageId)
        }
        return result
    }

    var payload: [String: Any] {
        return [
            "peerId": String(self.peerId),
            "dialogId": String(ayuGramDialogId(EnginePeer.Id(self.peerId))),
            "text": self.text,
            "entities": self.entities.map { $0.dictionary },
            "media": self.media,
            "mime": self.mime,
            "fileName": self.fileName,
            "path": self.path,
            "replyToMessageId": Int(self.replyMessageId),
            "replyToDialogId": self.replyPeerId == 0 ? "0" : String(ayuGramDialogId(EnginePeer.Id(self.replyPeerId))),
            "threadId": String(self.threadId),
            "silent": self.silent,
            "scheduleDate": Int(self.scheduleDate),
            "spoiler": self.spoiler,
            "invertMedia": self.invertMedia,
            "effectId": String(self.effectId),
            "webPreview": self.webPreview,
            "ttl": Int(self.ttl)
        ]
    }

    mutating func apply(_ data: [String: Any], isPython: Bool) {
        if let text = data["text"] as? String {
            self.text = String(text.prefix(4096))
        }
        if let entities = data["entities"] as? [[String: Any]] {
            self.entities = entities.compactMap { AyuGramPluginEntity(dictionary: $0) }
        }
        guard isPython else {
            return
        }
        if let id = data.number("replyToMessageId").flatMap({ Int32(exactly: $0) }), id != self.replyMessageId {
            self.replyMessageId = max(0, id)
            self.replyPeerId = id > 0 ? self.peerId : 0
        }
        if data["silent"] != nil {
            self.silent = data.flag("silent")
        }
        if let date = data.number("scheduleDate") {
            self.scheduleDate = Int32(clamping: date)
        }
        if data["spoiler"] != nil {
            self.spoiler = data.flag("spoiler")
        }
        if data["invertMedia"] != nil {
            self.invertMedia = data.flag("invertMedia")
        }
        if let effect = data.number("effectId") {
            self.effectId = effect
        }
        if data["webPreview"] != nil {
            self.webPreview = data.flag("webPreview")
        }
        if let ttl = data.number("ttl") {
            self.ttl = Int32(clamping: ttl)
        }
        if let path = data["path"] as? String, path != self.path, path.isEmpty || AyuGramPythonHost.Configuration.shares(path) {
            self.path = path
        }
    }
}
