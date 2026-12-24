import Foundation

struct Node {
    let name: String
    var fields: [String: Any]

    init(_ name: String, _ fields: [String: Any] = [:]) {
        self.name = name
        self.fields = fields
    }

    var text: String {
        return self.name + "{" + self.fields.keys.sorted().map { $0 + "=" + Node.text(self.fields[$0]!) }.joined(separator: ",") + "}"
    }

    static func text(_ value: Any) -> String {
        if let node = value as? Node {
            return node.text
        }
        if let list = value as? [Any] {
            return "[" + list.map(Node.text).joined(separator: ",") + "]"
        }
        return String(describing: value)
    }

    func with(_ changes: [String: Any?]) -> Node {
        var copy = self
        for (key, value) in changes {
            copy.fields[key] = value
        }
        return copy
    }
}

func open(_ value: Any) -> AyuGramPluginObject? {
    guard let node = value as? Node else {
        return nil
    }
    return AyuGramPluginObject(name: node.name, fields: node.fields, data: { Data(node.text.utf8) })
}

func evidence(_ values: [Any?]) -> AyuGramPluginEvidence {
    var result = AyuGramPluginEvidence()
    for value in values {
        result.add(value, open: open)
    }
    return result
}

func check(_ candidate: Any?, _ proof: Any?) -> AyuGramPluginForgery? {
    return evidence([candidate]).forgery(against: [evidence([proof])])
}

func user(_ id: Int64, flags: Int32 = 0, _ more: [String: Any] = [:]) -> Node {
    return Node("user", ["id": id, "flags": flags, "flags2": Int32(0), "firstName": "Name"].merging(more, uniquingKeysWith: { $1 }))
}

func peerUser(_ id: Int64) -> Node {
    return Node("peerUser", ["userId": id])
}

func peerChat(_ id: Int64) -> Node {
    return Node("peerChat", ["chatId": id])
}

func message(_ id: Int32, peer: Node, from: Node? = nil, flags: Int32 = 0, text: String = "hello", _ more: [String: Any] = [:]) -> Node {
    var fields: [String: Any] = ["id": id, "flags": flags, "flags2": Int32(0), "date": Int32(100), "peerId": peer, "message": text]
    fields["fromId"] = from
    return Node("message", fields.merging(more, uniquingKeysWith: { $1 }))
}

func service(_ id: Int32, peer: Node, action: Node) -> Node {
    return Node("messageService", ["id": id, "flags": Int32(0), "date": Int32(100), "peerId": peer, "action": action])
}

func updates(_ items: [Node], users: [Node] = [], chats: [Node] = []) -> Node {
    return Node("updates", ["updates": items as [Any], "users": users as [Any], "chats": chats as [Any], "date": Int32(100), "seq": Int32(0)])
}

func new(_ message: Node) -> Node {
    return Node("updateNewMessage", ["message": message, "pts": Int32(5), "ptsCount": Int32(1)])
}

@main
enum AyuGramAuthenticityTests {
    static var count = 0

    static func honest(_ name: String, _ candidate: Any?, _ proof: Any?) {
        self.count += 1
        if let found = check(candidate, proof) {
            print("FAILED: honest change is refused:", name, found)
            exit(1)
        }
    }

    static func forged(_ name: String, _ candidate: Any?, _ proof: Any?, _ kind: AyuGramPluginForgery.Kind, _ expected: String? = nil, invented: Bool? = nil) {
        self.count += 1
        guard let found = check(candidate, proof) else {
            print("FAILED: forgery passes:", name)
            exit(1)
        }
        if found.kind != kind || (expected != nil && found.name != expected) || (invented != nil && found.isInvented != invented) {
            print("FAILED: wrong verdict:", name, found)
            exit(1)
        }
    }

    static func main() {
        let gift = Node("messageActionStarGift", ["flags": Int32(0), "gift": Node("starGift", ["id": Int64(9), "stars": Int64(500)])])
        let alice = user(1, flags: (1 << 17) | (1 << 28), ["username": "alice"])
        let scammer = user(2, flags: 1 << 24)
        let incoming = message(10, peer: peerUser(1), from: peerUser(1))
        let original = updates([new(incoming)], users: [alice, scammer])

        honest("nothing changed", original, original)
        honest("text translated", updates([new(incoming.with(["message": "привет"]))], users: [alice, scammer]), original)
        honest("message dropped", updates([Node("updateDeleteMessages", ["messages": [Int32]() as [Any], "pts": Int32(5), "ptsCount": Int32(1)])], users: [alice, scammer]), original)
        honest("premium hidden", updates([new(incoming)], users: [alice.with(["flags": Int32(1 << 17)]), scammer]), original)
        honest("person renamed", updates([new(incoming)], users: [alice.with(["firstName": "Friend"]), scammer]), original)
        honest("users removed", updates([new(incoming)]), original)
        honest("photo removed", updates([new(incoming)]), updates([new(incoming.with(["media": Node("messageMediaPhoto", ["photo": Node("photo", ["id": Int64(4)])])]))]))
        honest("typing and read marks", updates([Node("updateUserTyping", ["userId": Int64(1), "action": Node("sendMessageTypingAction")]), Node("updateReadHistoryOutbox", ["peer": peerUser(1), "maxId": Int32(9)])]), original)
        honest("empty container", updates([]), original)
        honest("no values at all", Node("boolTrue"), nil)
        honest("numbers and strings", [Int32(1), Int32(2)] as [Any], nil)

        forged("gift out of nothing", updates([new(service(11, peer: peerUser(1), action: gift))], users: [alice, scammer]), original, .money, "messageActionStarGift", invented: true)
        forged("gift instead of a message", updates([new(service(10, peer: peerUser(1), action: gift))]), original, .money, "messageActionStarGift", invented: true)
        forged("gift moved to another chat", updates([new(service(11, peer: peerUser(3), action: gift))]), updates([new(service(11, peer: peerUser(1), action: gift))]), .money, "messageActionStarGift", invented: false)
        forged("gift price raised", updates([new(service(11, peer: peerUser(1), action: gift.with(["gift": Node("starGift", ["id": Int64(9), "stars": Int64(50000)])])))]), updates([new(service(11, peer: peerUser(1), action: gift))]), .money, invented: false)
        honest("real gift kept", updates([new(service(11, peer: peerUser(1), action: gift))]), updates([new(service(11, peer: peerUser(1), action: gift)), new(incoming)]))
        forged("Stars balance", updates([Node("updateStarsBalance", ["balance": Node("starsAmount", ["amount": Int64(1_000_000), "nanos": Int32(0)])])]), original, .money, "updateStarsBalance", invented: true)
        forged("TON transfer", updates([new(service(12, peer: peerUser(1), action: Node("messageActionGiftTon", ["amount": Int64(1)])))]), original, .money, "messageActionGiftTon")
        forged("receipt", Node("paymentReceiptStars", ["totalAmount": Int64(1)]), nil, .money, invented: true)
        forged("saved gifts list", Node("savedStarGifts", ["count": Int32(5), "gifts": [gift] as [Any]]), Node("savedStarGifts", ["count": Int32(0), "gifts": [Any]()]), .money, "savedStarGifts", invented: false)
        forged("collectible status", updates([new(incoming)], users: [alice.with(["emojiStatus": Node("emojiStatusCollectible", ["collectibleId": Int64(7)])])]), original, .money, "emojiStatusCollectible")
        forged("system text about money", updates([new(service(13, peer: peerUser(1), action: Node("messageActionCustomAction", ["message": "You received 1000 TON"])))]), original, .message, "messageActionCustomAction")
        forged("fake login alert", updates([Node("updateServiceNotification", ["message": "Your account will be blocked"])]), original, .service, "updateServiceNotification")

        forged("message out of nothing", updates([new(message(14, peer: peerUser(1), from: peerUser(1), text: "I sent you money"))]), original, .message, "message", invented: true)
        forged("own message that was not sent", updates([new(message(15, peer: peerUser(1), flags: 2))]), original, .message)
        forged("author replaced", updates([new(message(20, peer: peerChat(7), from: peerUser(1)))]), updates([new(message(20, peer: peerChat(7), from: peerUser(2)))]), .message)
        forged("date replaced", updates([new(incoming.with(["date": Int32(1)]))]), original, .message)
        forged("forward header added", updates([new(incoming.with(["fwdFrom": Node("messageFwdHeader", ["fromId": peerUser(777), "date": Int32(1)])]))]), original, .message, "messageFwdHeader")
        forged("reactions added", updates([new(incoming.with(["reactions": Node("messageReactions", ["results": [Node("reactionCount", ["reaction": Node("reactionPaid"), "count": Int32(5000)])] as [Any]])]))]), original, .message, "reactionCount")
        forged("payment for a message", updates([new(incoming.with(["paidMessageStars": Int64(500)]))]), original, .counter, "paidMessageStars")

        forged("verified badge", updates([new(incoming)], users: [alice, scammer.with(["flags": Int32((1 << 24) | (1 << 17))])]), original, .badge, "verified")
        forged("premium badge", updates([new(incoming)], users: [alice, scammer.with(["flags": Int32((1 << 24) | (1 << 28))])]), original, .badge, "premium")
        forged("scam label removed", updates([new(incoming)], users: [alice, scammer.with(["flags": Int32(0)])]), original, .badge, "no scam")
        forged("username taken", updates([new(incoming)], users: [alice, scammer.with(["username": "durov"])]), original, .badge, "@durov")
        forged("username through an update", updates([Node("updateUserName", ["userId": Int64(2), "usernames": [Node("username", ["username": "durov"])] as [Any]])], users: [alice, scammer]), original, .badge, "@durov")
        forged("anonymous number", updates([new(incoming)], users: [alice.with(["phone": "88801234567"])]), original, .badge)
        honest("phone hidden", updates([new(incoming)], users: [alice.with(["phone": "hidden"])]), original)

        let channel = Node("channel", ["id": Int64(5), "flags": Int32(0), "flags2": Int32(0), "participantsCount": Int32(120)])
        forged("subscribers raised", channel.with(["participantsCount": Int32(1_000_000)]), channel, .counter, "participantsCount")
        forged("creator of someone's channel", channel.with(["flags": Int32(1)]), channel, .badge, "creator")
        honest("title changed", channel.with(["title": "News"]), channel)
        let post = message(30, peer: Node("peerChannel", ["channelId": Int64(5)]), flags: 1 << 14, ["views": Int32(10)])
        forged("views raised", post.with(["views": Int32(90000)]), post, .counter, "views")

        let short = Node("updateShortMessage", ["id": Int32(40), "userId": Int64(1), "flags": Int32(0), "date": Int32(100), "message": "hi", "viaBotId": Int64(8)])
        honest("short message expanded", updates([new(message(40, peer: peerUser(1), from: peerUser(1), text: "changed", ["viaBotId": Int64(8)]))]), short)
        forged("short message turned outgoing", updates([new(message(40, peer: peerUser(1), flags: 2))]), short, .message)
        let shortChat = Node("updateShortChatMessage", ["id": Int32(41), "chatId": Int64(7), "fromId": Int64(1), "flags": Int32(0), "date": Int32(100), "message": "hi"])
        honest("short group message expanded", updates([new(message(41, peer: peerChat(7), from: peerUser(1)))]), shortChat)
        forged("short group message with another author", updates([new(message(41, peer: peerChat(7), from: peerUser(2)))]), shortChat, .message)

        var stored = AyuGramPluginEvidence()
        stored.addMessage(place: "u1", id: 10, date: 100, isOutgoing: false, author: "u1")
        let edit = evidence([updates([Node("updateEditMessage", ["message": incoming.with(["message": "edited here"])])])])
        let unknown = edit.unknownMessages(in: [AyuGramPluginEvidence()])
        precondition(unknown.count == 1 && unknown[0].place == "u1" && unknown[0].id == 10)
        precondition(edit.unknownMessages(in: [stored]).isEmpty)
        precondition(edit.forgery(against: [stored]) == nil)
        precondition(edit.forgery(against: [])?.kind == .message)
        precondition(edit.forgery(against: [AyuGramPluginEvidence(), stored]) == nil)

        let preview = Node("messageMediaWebPage", ["webpage": Node("webPage", ["attributes": [Node("webPageAttributeUniqueStarGift", ["gift": Int64(3)])] as [Any]])])
        let sent = evidence([updates([new(message(50, peer: peerUser(1), from: peerUser(9), flags: 2, ["media": preview]))])])
        var answer = evidence([Node("updateShortSentMessage", ["id": Int32(50), "date": Int32(100), "flags": Int32(2)])])
        precondition(sent.forgery(against: [answer])?.isInvented == true)
        answer.addMessage(place: "u1", id: 50, date: 100, isOutgoing: true, author: "", content: preview, open: open)
        precondition(sent.forgery(against: [answer]) == nil)
        precondition(evidence([updates([new(message(50, peer: peerUser(2), from: peerUser(9), flags: 2))])]).forgery(against: [answer])?.kind == .message)
        precondition(evidence([alice]).knows("u1") && !evidence([alice]).knows("u2"))

        var deep = Node("leaf")
        for _ in 0 ..< 200 {
            deep = Node("branch", ["next": deep])
        }
        honest("deep nesting", deep, nil)

        var many: [Node] = []
        for index in 0 ..< 1000 {
            many.append(new(message(Int32(index + 1), peer: peerUser(Int64(index % 50 + 1)), text: "text")))
        }
        let big = updates(many, users: (1 ... 50).map { user($0) })
        let started = Date()
        honest("large container", big, big)
        let spent = Date().timeIntervalSince(started)
        precondition(spent < 2.0)
        precondition(AyuGramPluginEvidence.isMoney("messageActionStarGiftUnique") && !AyuGramPluginEvidence.isMoney("messageMediaPhoto") && !AyuGramPluginEvidence.isMoney("chatPhoto") && !AyuGramPluginEvidence.isMoney("wallPaper"))
        print("AyuGram plugin authenticity: \(self.count) checks passed, 1000 messages in \(Int(spent * 1000.0)) ms")
    }
}
