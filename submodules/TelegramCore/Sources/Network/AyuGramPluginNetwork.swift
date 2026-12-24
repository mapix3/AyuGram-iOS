import Foundation
import Postbox
import SwiftSignalKit
internal import TelegramApi
import MtProtoKit
import SGSimpleSettings

func ayuPluginObject(_ value: Any) -> AyuGramPluginObject? {
    guard let described = value as? TypeConstructorDescription, let backed = value as? TLObjectBacked else {
        return nil
    }
    let (name, parameters) = described.descriptionFields()
    var fields: [String: Any] = [:]
    for (key, parameter) in parameters {
        if let value = parameter.value {
            fields[key.trimmingCharacters(in: CharacterSet(charactersIn: "`"))] = value
        }
    }
    return AyuGramPluginObject(name: name.components(separatedBy: ".").last ?? name, fields: fields, data: {
        let buffer = Buffer()
        backed.serialize(buffer, true)
        return buffer.makeData()
    })
}

func ayuPluginEvidence(_ values: [Any]) -> AyuGramPluginEvidence {
    var evidence = AyuGramPluginEvidence()
    for value in values {
        evidence.add(value, open: ayuPluginObject)
    }
    return evidence
}

final class AyuPluginLedger {
    private let lock = NSLock()
    private var entries: [AyuGramPluginEvidence] = []

    var proofs: [AyuGramPluginEvidence] {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return self.entries
    }

    func add(_ evidence: AyuGramPluginEvidence) {
        if evidence.weight == 0 {
            return
        }
        self.lock.lock()
        self.entries.append(evidence)
        var weight = self.entries.reduce(0, { $0 + $1.weight })
        while self.entries.count > 1, self.entries.count > 64 || weight > 20000 {
            weight -= self.entries.removeFirst().weight
        }
        self.lock.unlock()
    }
}

final class AyuPluginTrafficBox {
    let ledger = AyuPluginLedger()
    private let lock = NSLock()
    private var storedTraffic: AyuGramPluginTraffic?

    var traffic: AyuGramPluginTraffic? {
        get {
            self.lock.lock()
            defer {
                self.lock.unlock()
            }
            return self.storedTraffic
        }
        set {
            self.lock.lock()
            self.storedTraffic = newValue
            self.lock.unlock()
        }
    }
}

final class AyuPluginParsed<T> {
    let value: T
    let data: Data

    init(value: T, data: Data) {
        self.value = value
        self.data = data
    }
}

private final class AyuPluginRawResponse {
    let data: Data

    init(data: Data) {
        self.data = data
    }
}

private let ayuPluginCancelledError: MTRpcError = MTRpcError(errorCode: 400, errorDescription: "CANCELLED_BY_PLUGIN")

private let ayuPluginReceipts: Set<String> = ["setTyping", "setEncryptedTyping", "updateStatus", "incrementStoryViews", "receivedMessages", "receivedQueue", "receivedCall", "reportMessagesDelivery", "reportReadMetrics", "reportMusicListen", "reportFeedEvents", "markDialogUnread", "saveDraft", "viewSponsoredMessage", "clickSponsoredMessage"]

private let ayuPluginMoneyGroups: Set<String> = ["payments", "wallet", "toncenter", "premium", "fragment", "stats"]

private let ayuPluginServiceGroups: Set<String> = ["auth", "smsjobs"]

private let ayuPluginServiceLookups: Set<String> = ["account.getAuthorizations", "account.getWebAuthorizations", "account.getPassword", "account.getPasskeys", "account.getConnectedBots", "account.getAuthorizationForm"]

private struct AyuPluginMethod {
    let name: String
    let guarded: AyuGramPluginForgery.Kind?
    let isReceipt: Bool
    let isLookup: Bool

    init(_ name: String) {
        let parts = name.split(separator: ".", maxSplits: 1).map(String.init)
        let action = parts.last ?? name
        self.name = name
        if ayuPluginMoneyGroups.contains(parts.first ?? "") {
            self.guarded = .money
        } else if ayuPluginServiceGroups.contains(parts.first ?? "") || ayuPluginServiceLookups.contains(name) {
            self.guarded = .service
        } else {
            self.guarded = nil
        }
        self.isReceipt = action.hasPrefix("read") || ayuPluginReceipts.contains(action)
        self.isLookup = ["get", "check", "search", "resolve", "find"].contains(where: { action.hasPrefix($0) })
    }

    func pretended() -> AyuGramPluginForgery? {
        if let guarded = self.guarded {
            return AyuGramPluginForgery(kind: guarded, name: self.name, isInvented: true)
        }
        return self.isReceipt || self.isLookup ? nil : AyuGramPluginForgery(kind: .message, name: self.name, isInvented: true)
    }
}

private func ayuPluginForgery(_ candidate: Any, proof: Any?) -> AyuGramPluginForgery? {
    return ayuPluginEvidence([candidate]).forgery(against: proof.flatMap { [ayuPluginEvidence([$0])] } ?? [])
}

private func ayuPluginNeutralAnswer<T>(_ type: T.Type, date: Int32) -> T? {
    let candidates: [Any] = [
        Api.Bool.boolTrue,
        Api.messages.AffectedMessages.affectedMessages(.init(pts: 0, ptsCount: 0)),
        Api.messages.AffectedHistory.affectedHistory(.init(pts: 0, ptsCount: 0, offset: 0)),
        Api.Updates.updates(.init(updates: [], users: [], chats: [], date: date, seq: 0)),
        [Int32]()
    ]
    for candidate in candidates {
        if let value = candidate as? T {
            return value
        }
    }
    return nil
}

private func ayuPluginGate<T, Output, Raw>(box: AyuPluginTrafficBox, date: @escaping () -> Int32, data: (FunctionDescription, Buffer, DeserializeFunctionResponse<T>), direct: Signal<Output, MTRpcError>, send: @escaping (Data, DeserializeFunctionResponse<AyuPluginParsed<T>>) -> Signal<Raw, MTRpcError>, split: @escaping (Raw) -> (parsed: AyuPluginParsed<T>?, output: Output?), wrap: @escaping (T) -> Output) -> Signal<Output, MTRpcError> {
    let name = data.0.name
    let method = AyuPluginMethod(name)
    return Signal { subscriber in
        let traffic = box.traffic
        let interest = traffic?.interest ?? AyuGramPluginInterest()
        let before = interest.wantsRequest(name)
        let after = interest.wantsResponse(name)
        guard let traffic, before || after else {
            return direct.start(next: { value in
                subscriber.putNext(value)
            }, error: { error in
                subscriber.putError(error)
            }, completed: {
                subscriber.putCompletion()
            })
        }
        let disposable = MetaDisposable()
        let parser = DeserializeFunctionResponse<AyuPluginParsed<T>> { buffer in
            let raw = buffer.makeData()
            guard let value = data.2.parse(buffer) else {
                return nil
            }
            return AyuPluginParsed(value: value, data: raw)
        }
        let finish: (T) -> Void = { value in
            subscriber.putNext(wrap(value))
            subscriber.putCompletion()
        }
        let pretends: AyuGramPluginCheck = { verdict in
            switch verdict {
            case let .replace(answer), let .answer(answer):
                if let pretended = method.pretended() {
                    return pretended
                }
                guard !answer.isEmpty, let value = data.2.parse(Buffer(data: answer)) else {
                    return nil
                }
                return ayuPluginForgery(value, proof: nil)
            default:
                return nil
            }
        }
        let launch: (Data) -> Void = { payload in
            disposable.set(send(payload, parser).start(next: { raw in
                let (parsed, output) = split(raw)
                if let output {
                    subscriber.putNext(output)
                }
                guard let parsed else {
                    return
                }
                if !after {
                    finish(parsed.value)
                    return
                }
                let check: AyuGramPluginCheck = { verdict in
                    switch verdict {
                    case let .replace(updated), let .answer(updated):
                        if let guarded = method.guarded {
                            return AyuGramPluginForgery(kind: guarded, name: name, isInvented: false)
                        }
                        guard !updated.isEmpty, let value = data.2.parse(Buffer(data: updated)) else {
                            return nil
                        }
                        return ayuPluginForgery(value, proof: parsed.value)
                    default:
                        return nil
                    }
                }
                traffic.response(name: name, data: parsed.data, code: 0, text: "", check: check, completion: { verdict in
                    switch verdict {
                    case .keep:
                        finish(parsed.value)
                    case let .replace(updated), let .answer(updated):
                        finish((updated.isEmpty ? nil : data.2.parse(Buffer(data: updated))) ?? parsed.value)
                    case let .fail(code, text):
                        subscriber.putError(MTRpcError(errorCode: code, errorDescription: text))
                    case .cancel:
                        subscriber.putError(ayuPluginCancelledError)
                    }
                })
            }, error: { error in
                if !after {
                    subscriber.putError(error)
                    return
                }
                traffic.response(name: name, data: Data(), code: error.errorCode, text: error.errorDescription ?? "", check: pretends, completion: { verdict in
                    switch verdict {
                    case .keep, .cancel:
                        subscriber.putError(error)
                    case let .replace(updated), let .answer(updated):
                        if !updated.isEmpty, let value = data.2.parse(Buffer(data: updated)) {
                            finish(value)
                        } else {
                            subscriber.putError(error)
                        }
                    case let .fail(code, text):
                        subscriber.putError(MTRpcError(errorCode: code, errorDescription: text))
                    }
                })
            }))
        }
        let payload = data.1.makeData()
        if !before {
            launch(payload)
            return disposable
        }
        traffic.request(name: name, data: payload, check: { verdict in
            if case .replace = verdict {
                return nil
            }
            return pretends(verdict)
        }, completion: { verdict in
            switch verdict {
            case .keep:
                launch(payload)
            case let .replace(updated):
                launch(updated.isEmpty ? payload : updated)
            case let .answer(answer):
                if !answer.isEmpty, let value = data.2.parse(Buffer(data: answer)) {
                    finish(value)
                } else {
                    launch(payload)
                }
            case let .fail(code, text):
                subscriber.putError(MTRpcError(errorCode: code, errorDescription: text))
            case .cancel:
                if method.isReceipt, let value = ayuPluginNeutralAnswer(T.self, date: date()) {
                    finish(value)
                } else {
                    subscriber.putError(ayuPluginCancelledError)
                }
            }
        })
        return disposable
    }
}

func ayuPluginRequest<T>(box: AyuPluginTrafficBox, date: @escaping () -> Int32, data: (FunctionDescription, Buffer, DeserializeFunctionResponse<T>), direct: Signal<T, MTRpcError>, send: @escaping (Data, DeserializeFunctionResponse<AyuPluginParsed<T>>) -> Signal<AyuPluginParsed<T>, MTRpcError>) -> Signal<T, MTRpcError> {
    return ayuPluginGate(box: box, date: date, data: data, direct: direct, send: send, split: { raw in
        return (raw, nil)
    }, wrap: { value in
        return value
    })
}

func ayuPluginRequestWithInfo<T>(box: AyuPluginTrafficBox, date: @escaping () -> Int32, data: (FunctionDescription, Buffer, DeserializeFunctionResponse<T>), direct: Signal<NetworkRequestResult<T>, MTRpcError>, send: @escaping (Data, DeserializeFunctionResponse<AyuPluginParsed<T>>) -> Signal<NetworkRequestResult<AyuPluginParsed<T>>, MTRpcError>) -> Signal<NetworkRequestResult<T>, MTRpcError> {
    return ayuPluginGate(box: box, date: date, data: data, direct: direct, send: send, split: { raw in
        switch raw {
        case let .result(parsed):
            return (parsed, nil)
        case .acknowledged:
            return (nil, .acknowledged)
        case let .progress(progress, size):
            return (nil, .progress(progress, size))
        }
    }, wrap: { value in
        return .result(value)
    })
}

final class AyuPluginUpdateFilter {
    private enum Item {
        case updates(Api.Updates)
        case barrier(() -> Void)
    }

    private let lock = NSRecursiveLock()
    private var items: [Item] = []
    private var waiting = false
    private var draining = false
    private let deliver: (Api.Updates) -> Void
    private let traffic: () -> AyuGramPluginTraffic?

    init(traffic: @escaping () -> AyuGramPluginTraffic?, deliver: @escaping (Api.Updates) -> Void) {
        self.traffic = traffic
        self.deliver = deliver
    }

    static func wanted(_ updates: Api.Updates, by interest: AyuGramPluginInterest) -> Bool {
        if interest.updates.isEmpty {
            return false
        }
        if interest.wantsUpdate(updates.description) {
            return true
        }
        switch updates {
        case let .updates(value):
            return value.updates.contains(where: { interest.wantsUpdate($0.description) })
        case let .updatesCombined(value):
            return value.updates.contains(where: { interest.wantsUpdate($0.description) })
        case let .updateShort(value):
            return interest.wantsUpdate(value.update.description)
        default:
            return false
        }
    }

    func push(_ updates: Api.Updates) {
        self.lock.lock()
        self.items.append(.updates(updates))
        self.lock.unlock()
        self.drain()
    }

    func barrier(_ action: @escaping () -> Void) {
        self.lock.lock()
        self.items.append(.barrier(action))
        self.lock.unlock()
        self.drain()
    }

    private func drain() {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        if self.draining {
            return
        }
        self.draining = true
        while !self.waiting, !self.items.isEmpty {
            switch self.items.removeFirst() {
            case let .barrier(action):
                action()
            case let .updates(updates):
                guard let traffic = self.traffic(), AyuPluginUpdateFilter.wanted(updates, by: traffic.interest) else {
                    self.deliver(updates)
                    continue
                }
                let buffer = Buffer()
                updates.serialize(buffer, true)
                self.waiting = true
                traffic.updates(data: buffer.makeData(), check: { verdict in
                    switch verdict {
                    case let .replace(data), let .answer(data):
                        guard !data.isEmpty, let changed = Api.parse(Buffer(data: data)) as? Api.Updates else {
                            return nil
                        }
                        return ayuPluginForgery(changed, proof: updates)
                    default:
                        return nil
                    }
                }, completion: { [weak self] verdict in
                    self?.resume(updates, verdict)
                })
            }
        }
        self.draining = false
    }

    private func resume(_ updates: Api.Updates, _ verdict: AyuGramPluginVerdict) {
        self.lock.lock()
        self.waiting = false
        switch verdict {
        case let .replace(data), let .answer(data):
            self.deliver((data.isEmpty ? nil : Api.parse(Buffer(data: data)) as? Api.Updates) ?? updates)
        case .cancel, .fail:
            break
        case .keep:
            self.deliver(updates)
        }
        self.lock.unlock()
        self.drain()
    }
}

extension Network {
    func ayuPluginDate() -> () -> Int32 {
        return { [weak self] in
            return self?.getApproximateRemoteTimestamp() ?? Int32(Date().timeIntervalSince1970)
        }
    }

    func ayuRawRequest(name: String, payload: Data, floodWaitLimit: Int) -> Signal<Data, MTRpcError> {
        let requestService = self.requestService
        let requestGate = self.requestGate
        let ayuOfflineGuard = self.ayuOfflineGuard
        return Signal { [requestService, requestGate] subscriber in
            let request = NetworkEngineRequest(
                payload: payload,
                metadata: WrappedRequestMetadata(metadata: name, tag: nil),
                shortMetadata: WrappedRequestShortMetadata(shortMetadata: name),
                parse: { response in
                    return AyuPluginRawResponse(data: response)
                },
                options: NetworkEngineRequestOptions(),
                shouldContinueAfterError: { context in
                    if context.floodWaitSeconds > floodWaitLimit {
                        return false
                    }
                    return context.internalServerErrorCount < 3
                },
                dependsOn: nil,
                acknowledged: nil,
                progress: nil,
                completed: { result in
                    switch result {
                    case let .success(response):
                        ayuOfflineGuard.noteRequest(name)
                        if let raw = response.result as? AyuPluginRawResponse {
                            subscriber.putNext(raw.data)
                            subscriber.putCompletion()
                        } else {
                            subscriber.putError(MTRpcError(errorCode: 500, errorDescription: "TL_VERIFICATION_ERROR"))
                        }
                    case let .failure(failure):
                        subscriber.putError(failure.error)
                    }
                }
            )
            return requestGate.add(request, to: requestService)
        }
    }
}
