import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

public struct AyuGramPluginEntity: Equatable {
    public var kind: String
    public var offset: Int
    public var length: Int
    public var url: String?
    public var language: String?
    public var documentId: Int64?
    public var userId: Int64?

    public init(kind: String, offset: Int, length: Int, url: String? = nil, language: String? = nil, documentId: Int64? = nil, userId: Int64? = nil) {
        self.kind = kind
        self.offset = offset
        self.length = length
        self.url = url
        self.language = language
        self.documentId = documentId
        self.userId = userId
    }

    public init?(dictionary: [String: Any]) {
        guard let kind = dictionary["type"] as? String else {
            return nil
        }
        let offset = (dictionary["offset"] as? NSNumber)?.intValue ?? 0
        let length = (dictionary["length"] as? NSNumber)?.intValue ?? 0
        guard offset >= 0, length > 0 else {
            return nil
        }
        let number: (Any?) -> Int64? = { value in
            if let value = value as? NSNumber {
                return value.int64Value
            }
            if let value = value as? String {
                return Int64(value)
            }
            return nil
        }
        var name = kind.lowercased()
        if name == "blockquote", dictionary["collapsed"] as? Bool == true {
            name = "expandable_blockquote"
        }
        self.init(kind: name, offset: offset, length: length, url: dictionary["url"] as? String, language: dictionary["language"] as? String, documentId: number(dictionary["documentId"]), userId: number(dictionary["userId"]))
    }

    public var dictionary: [String: Any] {
        var result: [String: Any] = ["type": self.kind == "expandable_blockquote" ? "blockquote" : self.kind, "offset": self.offset, "length": self.length]
        if self.kind == "expandable_blockquote" {
            result["collapsed"] = true
        }
        if let url = self.url {
            result["url"] = url
        }
        if let language = self.language {
            result["language"] = language
        }
        if let documentId = self.documentId {
            result["documentId"] = String(documentId)
        }
        if let userId = self.userId {
            result["userId"] = String(userId)
        }
        return result
    }
}

public struct AyuGramPluginOutgoing: Equatable {
    public var accountPeerId: Int64
    public var peerId: Int64
    public var text: String
    public var entities: [AyuGramPluginEntity]
    public var media: String
    public var mime: String
    public var fileName: String
    public var path: String
    public var replyPeerId: Int64
    public var replyMessageId: Int32
    public var threadId: Int64
    public var silent: Bool
    public var scheduleDate: Int32
    public var spoiler: Bool
    public var invertMedia: Bool
    public var effectId: Int64
    public var webPreview: Bool
    public var ttl: Int32
    public var token: Int64

    public init(accountPeerId: Int64, peerId: Int64, text: String, entities: [AyuGramPluginEntity] = [], media: String = "", mime: String = "", fileName: String = "", path: String = "", replyPeerId: Int64 = 0, replyMessageId: Int32 = 0, threadId: Int64 = 0, silent: Bool = false, scheduleDate: Int32 = 0, spoiler: Bool = false, invertMedia: Bool = false, effectId: Int64 = 0, webPreview: Bool = true, ttl: Int32 = 0, token: Int64 = 0) {
        self.accountPeerId = accountPeerId
        self.peerId = peerId
        self.text = text
        self.entities = entities
        self.media = media
        self.mime = mime
        self.fileName = fileName
        self.path = path
        self.replyPeerId = replyPeerId
        self.replyMessageId = replyMessageId
        self.threadId = threadId
        self.silent = silent
        self.scheduleDate = scheduleDate
        self.spoiler = spoiler
        self.invertMedia = invertMedia
        self.effectId = effectId
        self.webPreview = webPreview
        self.ttl = ttl
        self.token = token
    }
}

public enum AyuGramPluginSendDecision {
    case keep
    case replace(AyuGramPluginOutgoing)
    case cancel
}

public enum AyuGramPluginHooks {
    public static var interceptsSending: ((Int64) -> Bool)?
    public static var beforeSend: ((AyuGramPluginOutgoing, @escaping (AyuGramPluginSendDecision) -> Void) -> Void)?
    public static var didSend: ((Int64, Int64, String) -> Void)?
    public static var openLink: ((String, Bool, @escaping (Bool) -> Void) -> Bool)?
}

public enum AyuGramPluginVerdict {
    case keep
    case replace(Data)
    case answer(Data)
    case fail(Int32, String)
    case cancel
}

public typealias AyuGramPluginCheck = (AyuGramPluginVerdict) -> AyuGramPluginForgery?

public struct AyuGramPluginInterest: Equatable {
    public var before: Set<String>
    public var after: Set<String>
    public var skipped: Set<String>
    public var updates: Set<String>

    public init(before: Set<String> = [], after: Set<String> = [], skipped: Set<String> = [], updates: Set<String> = []) {
        self.before = before
        self.after = after
        self.skipped = skipped
        self.updates = updates
    }

    public var isEmpty: Bool {
        return self.before.isEmpty && self.after.isEmpty && self.updates.isEmpty
    }

    public func wantsRequest(_ name: String) -> Bool {
        return self.before.contains(name) || (self.before.contains("*") && !self.skipped.contains(name))
    }

    public func wantsResponse(_ name: String) -> Bool {
        return self.after.contains(name) || (self.after.contains("*") && !self.skipped.contains(name))
    }

    public func wantsUpdate(_ name: String) -> Bool {
        return self.updates.contains(name) || self.updates.contains("*")
    }

    public mutating func merge(_ other: AyuGramPluginInterest) {
        let everything = self.before.contains("*") || self.after.contains("*")
        let otherEverything = other.before.contains("*") || other.after.contains("*")
        if everything && otherEverything {
            self.skipped.formIntersection(other.skipped)
        } else if otherEverything {
            self.skipped = other.skipped
        }
        self.before.formUnion(other.before)
        self.after.formUnion(other.after)
        self.updates.formUnion(other.updates)
    }
}

public final class AyuGramPluginTraffic {
    private let lock = NSLock()
    private var storedInterest = AyuGramPluginInterest()

    public var interest: AyuGramPluginInterest {
        get {
            self.lock.lock()
            defer {
                self.lock.unlock()
            }
            return self.storedInterest
        }
        set {
            self.lock.lock()
            self.storedInterest = newValue
            self.lock.unlock()
        }
    }

    private let requestHandler: (String, Data, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void
    private let responseHandler: (String, Data, Int32, String, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void
    private let updatesHandler: (Data, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void

    public init(request: @escaping (String, Data, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void, response: @escaping (String, Data, Int32, String, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void, updates: @escaping (Data, @escaping AyuGramPluginCheck, @escaping (AyuGramPluginVerdict) -> Void) -> Void) {
        self.requestHandler = request
        self.responseHandler = response
        self.updatesHandler = updates
    }

    public func request(name: String, data: Data, check: @escaping AyuGramPluginCheck, completion: @escaping (AyuGramPluginVerdict) -> Void) {
        self.requestHandler(name, data, check, AyuGramPluginTraffic.once(after: 3.0, AyuGramPluginTraffic.checked(check, completion)))
    }

    public func response(name: String, data: Data, code: Int32, text: String, check: @escaping AyuGramPluginCheck, completion: @escaping (AyuGramPluginVerdict) -> Void) {
        self.responseHandler(name, data, code, text, check, AyuGramPluginTraffic.once(after: 3.0, AyuGramPluginTraffic.checked(check, completion)))
    }

    public func updates(data: Data, check: @escaping AyuGramPluginCheck, completion: @escaping (AyuGramPluginVerdict) -> Void) {
        self.updatesHandler(data, check, AyuGramPluginTraffic.once(after: 1.5, AyuGramPluginTraffic.checked(check, completion)))
    }

    private static func checked(_ check: @escaping AyuGramPluginCheck, _ completion: @escaping (AyuGramPluginVerdict) -> Void) -> (AyuGramPluginVerdict) -> Void {
        return { verdict in
            completion(check(verdict) == nil ? verdict : .keep)
        }
    }

    public static func once(after timeout: Double, _ completion: @escaping (AyuGramPluginVerdict) -> Void) -> (AyuGramPluginVerdict) -> Void {
        let lock = NSLock()
        var pending: ((AyuGramPluginVerdict) -> Void)? = completion
        let finish: (AyuGramPluginVerdict) -> Void = { verdict in
            lock.lock()
            let current = pending
            pending = nil
            lock.unlock()
            current?(verdict)
        }
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + timeout, execute: {
            finish(.keep)
        })
        return finish
    }
}

public protocol AyuGramPluginChat: AnyObject {
    var ayuPluginInput: String { get }
    func ayuPluginSetInput(_ text: String)
    func ayuPluginFocusInput(_ isFocused: Bool)
    var ayuPluginPanelTop: CGFloat? { get }
    var ayuPluginHeaderBottom: CGFloat { get }
}
