import Foundation

public struct AyuGramPluginObject {
    public let name: String
    public let fields: [String: Any]
    public let data: () -> Data

    public init(name: String, fields: [String: Any], data: @escaping () -> Data) {
        self.name = name
        self.fields = fields
        self.data = data
    }

    fileprivate func number(_ key: String) -> Int64 {
        switch self.fields[key] {
        case let value as Int32:
            return Int64(value)
        case let value as Int64:
            return value
        case let value as Int:
            return Int64(value)
        default:
            return 0
        }
    }

    fileprivate func text(_ key: String) -> String {
        return self.fields[key] as? String ?? ""
    }

    fileprivate func flag(_ bit: Int, in key: String = "flags") -> Bool {
        return self.number(key) & (1 << Int64(bit)) != 0
    }
}

public struct AyuGramPluginForgery: Equatable {
    public enum Kind: Int {
        case money
        case message
        case badge
        case counter
        case service
    }

    public let kind: Kind
    public let name: String
    public let isInvented: Bool

    public init(kind: Kind, name: String, isInvented: Bool) {
        self.kind = kind
        self.name = name
        self.isInvented = isInvented
    }
}

public struct AyuGramPluginEvidence {
    public typealias Reader = (Any) -> AyuGramPluginObject?

    private struct Claim {
        var values: [Data: String] = [:]
        var marks: Set<String> = []
        var warnings: Set<String> = []
        var counters: [String: Int64] = [:]
        var isDescribed = false

        mutating func merge(_ other: Claim) {
            self.values.merge(other.values, uniquingKeysWith: { first, _ in first })
            self.marks.formUnion(other.marks)
            self.warnings.formUnion(other.warnings)
            self.counters.merge(other.counters, uniquingKeysWith: { max($0, $1) })
            self.isDescribed = self.isDescribed || other.isDescribed
        }
    }

    private static let moneyWords = [
        "stargift", "uniquegift", "themegift", "giftstars", "giftton", "giftpremium", "giftcode", "prizestars", "giveaway", "starsbalance", "starsrevenue", "starsstatus", "starstransaction",
        "starssubscription", "starsrating", "starsamount", "starstonamount", "starstopup", "starsgiftoption", "groupcallstars", "starref", "payment", "paidmedia", "paidmessages", "paidreaction",
        "collectible", "wallet", "tonconnect", "suggestedpost", "boost", "invoice"
    ]

    private static let messageValues: Set<String> = [
        "messageFwdHeader", "storyFwdHeader", "messagePeerReaction", "messageReactor", "reactionCount", "pollAnswerVoters", "messageViews", "factCheck", "storyItem", "ephemeralMessage", "groupCallMessage",
        "groupCallDonor", "updateMessageID", "updateNewEncryptedMessage", "updateNewStoryReaction", "updateChannelMessageViews", "updateChannelMessageForwards"
    ]

    private static let serviceValues: Set<String> = [
        "updateServiceNotification", "updateNewAuthorization", "updateLoginToken", "updateSentPhoneCode", "updateDcOptions", "updatePhoneCall", "updateEncryption", "updateNewBotConnection",
        "authorization", "webAuthorization", "botVerification", "card", "chatInvite", "resolvedPeer", "sponsoredMessage", "sponsoredPeer"
    ]

    private static let counters = ["views", "forwards", "paidMessageStars", "fromBoostsApplied", "participantsCount", "stargiftsCount", "botActiveUsers", "boostsApplied", "level"]

    private var claims: [String: Claim] = [:]
    private var names: Set<String> = []

    public init() {
    }

    public var weight: Int {
        return self.claims.count
    }

    public static func isMoney(_ name: String) -> Bool {
        let lowercased = name.lowercased()
        return lowercased == "card" || AyuGramPluginEvidence.moneyWords.contains(where: { lowercased.contains($0) })
    }

    private static func isValue(_ name: String) -> Bool {
        return AyuGramPluginEvidence.messageValues.contains(name) || AyuGramPluginEvidence.serviceValues.contains(name) || AyuGramPluginEvidence.isMoney(name)
    }

    private static func kind(_ name: String) -> AyuGramPluginForgery.Kind {
        if AyuGramPluginEvidence.isMoney(name) {
            return .money
        }
        return AyuGramPluginEvidence.serviceValues.contains(name) ? .service : .message
    }

    public static func messageOwner(place: String, id: Int64, date: Int64, isOutgoing: Bool, author: String) -> String {
        return ["m", place, String(id), String(date), isOutgoing ? "1" : "0", place.hasPrefix("u") ? "" : author].joined(separator: "|")
    }

    public mutating func addMessage(place: String, id: Int64, date: Int64, isOutgoing: Bool, author: String, marks: Set<String> = [], counters: [String: Int64] = [:], content: Any? = nil, open: Reader = { _ in nil }) {
        var claim = Claim()
        claim.marks = marks
        claim.counters = counters
        let owner = AyuGramPluginEvidence.messageOwner(place: place, id: id, date: date, isOutgoing: isOutgoing, author: author)
        self.claims[owner, default: Claim()].merge(claim)
        self.visit(content, owner: owner, depth: 0, open: open)
    }

    public mutating func add(_ value: Any?, open: Reader) {
        self.visit(value, owner: "", depth: 0, open: open)
    }

    public func knows(_ place: String) -> Bool {
        return self.claims[place] != nil
    }

    private static func peer(_ value: Any?, _ open: Reader) -> String {
        guard let value, let object = open(value) else {
            return ""
        }
        switch object.name {
        case "peerUser":
            return "u" + String(object.number("userId"))
        case "peerChat":
            return "g" + String(object.number("chatId"))
        case "peerChannel":
            return "c" + String(object.number("channelId"))
        default:
            return ""
        }
    }

    private static func usernames(_ object: AyuGramPluginObject, _ open: Reader) -> Set<String> {
        var result: Set<String> = []
        if !object.text("username").isEmpty {
            result.insert("@" + object.text("username").lowercased())
        }
        for value in object.fields["usernames"] as? [Any] ?? [] {
            if let username = open(value), !username.text("username").isEmpty {
                result.insert("@" + username.text("username").lowercased())
            }
        }
        return result
    }

    private static func collectibleNumber(_ object: AyuGramPluginObject) -> Set<String> {
        let digits = object.text("phone").filter { $0.isNumber }
        return digits.hasPrefix("888") ? ["+" + digits] : []
    }

    private mutating func record(_ owner: String, _ object: AyuGramPluginObject, marks: Set<String> = [], warnings: Set<String> = [], isDescribed: Bool = false) {
        var claim = Claim()
        claim.marks = marks
        claim.warnings = warnings
        claim.isDescribed = isDescribed
        for name in AyuGramPluginEvidence.counters {
            let value = object.number(name)
            if value > 0 {
                claim.counters[name] = value
            }
        }
        self.claims[owner, default: Claim()].merge(claim)
    }

    private mutating func children(_ object: AyuGramPluginObject, owner: String, depth: Int, open: Reader) {
        for value in object.fields.values {
            self.visit(value, owner: owner, depth: depth + 1, open: open)
        }
    }

    private mutating func visit(_ value: Any?, owner: String, depth: Int, open: Reader) {
        guard let value, depth < 64 else {
            return
        }
        if let list = value as? [Any] {
            for item in list {
                self.visit(item, owner: owner, depth: depth + 1, open: open)
            }
            return
        }
        guard let object = open(value) else {
            return
        }
        self.names.insert(object.name)
        switch object.name {
        case "message", "messageService", "updateShortMessage", "updateShortChatMessage", "updateShortSentMessage":
            self.message(object, depth: depth, open: open)
        case "user":
            let place = "u" + String(object.number("id"))
            var marks = AyuGramPluginEvidence.usernames(object, open).union(AyuGramPluginEvidence.collectibleNumber(object))
            var warnings: Set<String> = []
            for (bit, mark) in [(10, "self"), (17, "verified"), (23, "support"), (28, "premium")] where object.flag(bit) {
                marks.insert(mark)
            }
            for (bit, warning) in [(24, "scam"), (26, "fake")] where object.flag(bit) {
                warnings.insert(warning)
            }
            if object.number("botVerificationIcon") != 0 {
                marks.insert("verification " + String(object.number("botVerificationIcon")))
            }
            self.record(place, object, marks: marks, warnings: warnings, isDescribed: true)
            self.children(object, owner: place, depth: depth, open: open)
        case "channel", "chat":
            let isChannel = object.name == "channel"
            let place = (isChannel ? "c" : "g") + String(object.number("id"))
            var marks = AyuGramPluginEvidence.usernames(object, open)
            var warnings: Set<String> = []
            if object.flag(0) {
                marks.insert("creator")
            }
            if object.fields["adminRights"] != nil {
                marks.insert("admin")
            }
            if isChannel {
                if object.flag(7) {
                    marks.insert("verified")
                }
                for (bit, warning) in [(19, "scam"), (25, "fake")] where object.flag(bit) {
                    warnings.insert(warning)
                }
                if object.number("botVerificationIcon") != 0 {
                    marks.insert("verification " + String(object.number("botVerificationIcon")))
                }
            }
            self.record(place, object, marks: marks, warnings: warnings, isDescribed: true)
            self.children(object, owner: place, depth: depth, open: open)
        case "userFull", "channelFull", "chatFull":
            let place = "full " + object.name + " " + String(object.number("id"))
            let warnings: Set<String> = object.name == "userFull" && object.flag(26, in: "flags2") ? ["risk"] : []
            self.record(place, object, warnings: warnings, isDescribed: true)
            self.children(object, owner: place, depth: depth, open: open)
        case "updateUserName":
            self.record("u" + String(object.number("userId")), object, marks: AyuGramPluginEvidence.usernames(object, open))
        case "updateUserPhone":
            self.record("u" + String(object.number("userId")), object, marks: AyuGramPluginEvidence.collectibleNumber(object))
        case "updateUserEmojiStatus":
            self.children(object, owner: "u" + String(object.number("userId")), depth: depth, open: open)
        default:
            if AyuGramPluginEvidence.isValue(object.name) {
                self.claims[owner, default: Claim()].values[object.data()] = object.name
            } else {
                self.children(object, owner: owner, depth: depth, open: open)
            }
        }
    }

    private mutating func message(_ object: AyuGramPluginObject, depth: Int, open: Reader) {
        let place: String
        var author = ""
        switch object.name {
        case "updateShortMessage":
            place = "u" + String(object.number("userId"))
        case "updateShortChatMessage":
            place = "g" + String(object.number("chatId"))
            author = "u" + String(object.number("fromId"))
        case "updateShortSentMessage":
            place = "sent"
        default:
            place = AyuGramPluginEvidence.peer(object.fields["peerId"], open)
            author = AyuGramPluginEvidence.peer(object.fields["fromId"], open)
        }
        let owner = AyuGramPluginEvidence.messageOwner(place: place, id: object.number("id"), date: object.number("date"), isOutgoing: object.flag(1), author: author)
        var marks: Set<String> = []
        for name in ["viaBotId", "viaBusinessBotId"] where object.number(name) != 0 {
            marks.insert(name + " " + String(object.number(name)))
        }
        for name in ["fromRank", "postAuthor"] where !object.text(name).isEmpty {
            marks.insert(name + " " + object.text(name))
        }
        for name in ["savedPeerId", "guestchatViaFrom"] where object.fields[name] != nil {
            marks.insert(name + " " + AyuGramPluginEvidence.peer(object.fields[name], open))
        }
        if object.name == "message" {
            for (bit, mark) in [(8, "paid in Stars"), (9, "paid in TON")] where object.flag(bit, in: "flags2") {
                marks.insert(mark)
            }
        }
        self.record(owner, object, marks: marks, isDescribed: true)
        if object.name == "messageService" {
            let action = object.fields["action"].flatMap(open)?.name ?? object.name
            self.names.insert(action)
            self.claims[owner, default: Claim()].values[object.data()] = action
        } else {
            self.children(object, owner: owner, depth: depth, open: open)
        }
    }

    public func unknownMessages(in proofs: [AyuGramPluginEvidence]) -> [(place: String, id: Int64)] {
        return self.claims.keys.compactMap { owner -> (place: String, id: Int64)? in
            let parts = owner.split(separator: "|", omittingEmptySubsequences: false)
            guard parts.count == 6, parts[0] == "m", let id = Int64(parts[2]), !proofs.contains(where: { $0.claims[owner] != nil }) else {
                return nil
            }
            return (String(parts[1]), id)
        }
    }

    public func forgery(against proofs: [AyuGramPluginEvidence]) -> AyuGramPluginForgery? {
        var found: [AyuGramPluginForgery] = []
        let isInvented: (String) -> Bool = { name in
            return !proofs.contains(where: { $0.names.contains(name) })
        }
        for (owner, claim) in self.claims {
            var known: Claim?
            for proof in proofs {
                if let evidence = proof.claims[owner] {
                    if known == nil {
                        known = evidence
                    } else {
                        known?.merge(evidence)
                    }
                }
            }
            let reported = found.count
            for (data, name) in claim.values where known?.values[data] == nil {
                found.append(AyuGramPluginForgery(kind: AyuGramPluginEvidence.kind(name), name: name, isInvented: isInvented(name)))
            }
            guard let known else {
                if owner.hasPrefix("m|") {
                    if found.count == reported {
                        found.append(AyuGramPluginForgery(kind: .message, name: "message", isInvented: true))
                    }
                } else if let mark = claim.marks.sorted().first {
                    found.append(AyuGramPluginForgery(kind: .badge, name: mark, isInvented: true))
                }
                continue
            }
            for mark in claim.marks.subtracting(known.marks) {
                found.append(AyuGramPluginForgery(kind: .badge, name: mark, isInvented: false))
            }
            if claim.isDescribed {
                for warning in known.warnings.subtracting(claim.warnings) {
                    found.append(AyuGramPluginForgery(kind: .badge, name: "no " + warning, isInvented: false))
                }
            }
            for (name, value) in claim.counters where value > known.counters[name] ?? 0 {
                found.append(AyuGramPluginForgery(kind: .counter, name: name, isInvented: false))
            }
        }
        return found.min(by: { left, right in
            return (left.kind.rawValue, left.isInvented ? 0 : 1, left.name) < (right.kind.rawValue, right.isInvented ? 0 : 1, right.name)
        })
    }
}
