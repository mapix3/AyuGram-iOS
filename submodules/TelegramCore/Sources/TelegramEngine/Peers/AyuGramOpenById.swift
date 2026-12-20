import Foundation
import Postbox
import SwiftSignalKit
internal import TelegramApi

public enum AyuOpenByIdBotStatus: Equatable {
    case empty
    case needsStart
    case noProfile
    case unavailable
}

public struct AyuOpenByIdBotReport: Equatable {
    public let bot: String
    public let botPeerId: EnginePeer.Id?
    public let startParam: String?
    public let status: AyuOpenByIdBotStatus
}

public enum AyuOpenByIdResult {
    case full(EnginePeer)
    case partial(EnginePeer)
    case notFound([AyuOpenByIdBotReport])
}

private enum AyuOpenByIdState {
    case none
    case partial(EnginePeer)
    case full(EnginePeer)

    var isFull: Bool {
        if case .full = self {
            return true
        }
        return false
    }

    func result(_ reports: [AyuOpenByIdBotReport]) -> AyuOpenByIdResult {
        switch self {
        case .none:
            return .notFound(reports)
        case let .partial(peer):
            return .partial(peer)
        case let .full(peer):
            return .full(peer)
        }
    }
}

private struct AyuOpenByIdBotAnswer {
    var names: [String] = []
    var mentioned = false
    var startParam: String?
    var botPeerId: PeerId?
    var reachable = false
}

private let ayuOpenByIdUsernamePatterns: [String] = [
    "(?:^|[^A-Za-z0-9_])@([A-Za-z][A-Za-z0-9_]{3,31})",
    "(?:t\\.me|telegram\\.me|telegram\\.dog)/([A-Za-z][A-Za-z0-9_]{3,31})",
    "(?m)^[^A-Za-z0-9@\\n]*(?:\u{1F310}|\u{1F4E7}[^:\\n]*:)\\s*@?([A-Za-z][A-Za-z0-9_]{3,31})\\b"
]

private let ayuOpenByIdIgnoredNames: Set<String> = ["username", "none", "null", "unknown", "hidden"]

private func ayuOpenByIdAfter(_ signal: Signal<Void, NoError>) -> Signal<Void, NoError> {
    return signal |> reduceLeft(value: Void(), f: { _, _ in
        return Void()
    })
}

private func ayuOpenByIdState(account: Account, peerId: PeerId) -> Signal<AyuOpenByIdState, NoError> {
    return account.postbox.transaction { transaction -> AyuOpenByIdState in
        guard let user = transaction.getPeer(peerId) as? TelegramUser, let accessHash = user.accessHash else {
            return .none
        }
        if case .personal = accessHash {
            return .full(EnginePeer(user))
        }
        return .partial(EnginePeer(user))
    }
}

private func ayuOpenByIdStore(account: Account, users: [Api.User]) -> Signal<Void, NoError> {
    if users.isEmpty {
        return .single(Void())
    }
    return account.postbox.transaction { transaction -> Void in
        updatePeers(transaction: transaction, accountPeerId: account.peerId, peers: AccumulatedPeers(users: users))
    }
}

private func ayuOpenByIdGetUsers(account: Account, peerId: PeerId, input: Api.InputUser) -> Signal<Void, NoError> {
    return account.network.request(Api.functions.users.getUsers(id: [input]))
    |> map(Optional.init)
    |> `catch` { _ -> Signal<[Api.User]?, NoError> in
        return .single(nil)
    }
    |> mapToSignal { users -> Signal<Void, NoError> in
        return ayuOpenByIdStore(account: account, users: (users ?? []).filter { $0.peerId == peerId })
    }
}

private func ayuOpenByIdDirect(account: Account, peerId: PeerId) -> Signal<Void, NoError> {
    return account.postbox.transaction { transaction -> Int64 in
        if let user = transaction.getPeer(peerId) as? TelegramUser, let accessHash = user.accessHash, case let .personal(value) = accessHash {
            return value
        }
        return 0
    }
    |> mapToSignal { accessHash -> Signal<Void, NoError> in
        return ayuOpenByIdGetUsers(account: account, peerId: peerId, input: .inputUser(.init(userId: peerId.id._internalGetInt64Value(), accessHash: accessHash)))
    }
}

private func ayuOpenByIdUsernames(in text: String, into result: inout [String]) {
    let range = NSRange(text.startIndex..., in: text)
    for pattern in ayuOpenByIdUsernamePatterns.compactMap({ try? NSRegularExpression(pattern: $0) }) {
        for match in pattern.matches(in: text, range: range) {
            guard match.numberOfRanges > 1, let found = Range(match.range(at: 1), in: text) else {
                continue
            }
            let name = String(text[found])
            if ayuOpenByIdIgnoredNames.contains(name.lowercased()) {
                continue
            }
            if !result.contains(where: { $0.lowercased() == name.lowercased() }) {
                result.append(name)
            }
        }
    }
}

private func ayuOpenByIdNames(texts: [String], users: [Api.User], peerId: PeerId, bot: String) -> [String] {
    var names: [String] = []
    for apiUser in users where apiUser.peerId == peerId {
        let user = TelegramUser(user: apiUser)
        for name in user.usernames.map({ $0.username }) + [user.username].compactMap({ $0 }) where !name.isEmpty {
            if !names.contains(where: { $0.lowercased() == name.lowercased() }) {
                names.append(name)
            }
        }
    }
    let idString = "\(peerId.id._internalGetInt64Value())"
    for text in texts where !text.isEmpty && text.contains(idString) {
        ayuOpenByIdUsernames(in: text, into: &names)
    }
    let botName = bot.lowercased()
    return Array(names.filter { $0.lowercased() != botName }.prefix(6))
}

private func ayuOpenByIdResultTexts(results: [Api.BotInlineResult], queryId: Int64) -> [String] {
    var texts: [String] = []
    for apiResult in results {
        let result = ChatContextResult(apiResult: apiResult, queryId: queryId)
        var parts: [String] = [result.title ?? "", result.description ?? ""]
        var entities: TextEntitiesMessageAttribute?
        switch result.message {
        case let .auto(caption, captionEntities, _):
            parts.append(caption)
            entities = captionEntities
        case let .text(text, textEntities, _, _, _, _):
            parts.append(text)
            entities = textEntities
        case let .webpage(text, textEntities, url, _, _):
            parts.append(text)
            parts.append(url)
            entities = textEntities
        default:
            break
        }
        for entity in entities?.entities ?? [] {
            if case let .TextUrl(url) = entity.type {
                parts.append(url)
            }
        }
        texts.append(parts.joined(separator: "\n"))
    }
    return texts
}

private func ayuOpenByIdResolveBot(account: Account, bot: String) -> Signal<Peer?, NoError> {
    return _internal_resolvePeerByName(account: account, name: bot, referrer: nil)
    |> filter { result -> Bool in
        if case .result = result {
            return true
        }
        return false
    }
    |> take(1)
    |> mapToSignal { result -> Signal<Peer?, NoError> in
        guard case let .result(botId) = result, let botId else {
            return .single(nil)
        }
        return account.postbox.transaction { transaction -> Peer? in
            guard let peer = transaction.getPeer(botId) as? TelegramUser, peer.botInfo != nil else {
                return nil
            }
            return peer
        }
    }
}

private func ayuOpenByIdInline(account: Account, peerId: PeerId, bot: String, botPeer: Peer) -> Signal<AyuOpenByIdBotAnswer, NoError> {
    guard let inputBot = apiInputUser(botPeer) else {
        return .single(AyuOpenByIdBotAnswer())
    }
    return account.network.request(Api.functions.messages.getInlineBotResults(flags: 0, bot: inputBot, peer: .inputPeerEmpty, geoPoint: nil, query: "\(peerId.id._internalGetInt64Value())", offset: ""))
    |> map(Optional.init)
    |> `catch` { _ -> Signal<Api.messages.BotResults?, NoError> in
        return .single(nil)
    }
    |> mapToSignal { response -> Signal<AyuOpenByIdBotAnswer, NoError> in
        var answer = AyuOpenByIdBotAnswer()
        answer.botPeerId = botPeer.id
        guard let response else {
            return .single(answer)
        }
        answer.reachable = true
        switch response {
        case let .botResults(data):
            if data.results.isEmpty, let switchPm = data.switchPm {
                switch switchPm {
                case let .inlineBotSwitchPM(switchData):
                    answer.startParam = switchData.startParam
                }
            }
            answer.mentioned = data.users.contains(where: { $0.peerId == peerId })
            answer.names = ayuOpenByIdNames(texts: ayuOpenByIdResultTexts(results: data.results, queryId: data.queryId), users: data.users, peerId: peerId, bot: bot)
            let finalAnswer = answer
            return ayuOpenByIdAfter(ayuOpenByIdStore(account: account, users: data.users))
            |> map { _ -> AyuOpenByIdBotAnswer in
                return finalAnswer
            }
        }
    }
}

private func ayuOpenByIdHistory(account: Account, peerId: PeerId, bot: String, botPeer: Peer) -> Signal<AyuOpenByIdBotAnswer, NoError> {
    guard let inputPeer = apiInputPeer(botPeer) else {
        return .single(AyuOpenByIdBotAnswer())
    }
    let target = peerId.id._internalGetInt64Value()
    let idString = "\(target)"
    return account.network.request(Api.functions.messages.getHistory(peer: inputPeer, offsetId: 0, offsetDate: 0, addOffset: 0, limit: 30, maxId: Int32.max - 1, minId: 0, hash: 0))
    |> map(Optional.init)
    |> `catch` { _ -> Signal<Api.messages.Messages?, NoError> in
        return .single(nil)
    }
    |> mapToSignal { response -> Signal<AyuOpenByIdBotAnswer, NoError> in
        var answer = AyuOpenByIdBotAnswer()
        answer.botPeerId = botPeer.id
        guard let response else {
            return .single(answer)
        }
        answer.reachable = true
        let messages: [Api.Message]
        let users: [Api.User]
        switch response {
        case let .messages(data):
            messages = data.messages
            users = data.users
        case let .messagesSlice(data):
            messages = data.messages
            users = data.users
        case let .channelMessages(data):
            messages = data.messages
            users = data.users
        case .messagesNotModified:
            messages = []
            users = []
        }
        var texts: [String] = []
        var sourceMessageId: Int32?
        for message in messages {
            guard case let .message(messageData) = message, (messageData.flags & (1 << 1)) == 0 else {
                continue
            }
            var mentionsTarget = false
            for entity in messageData.entities ?? [] {
                if case let .messageEntityMentionName(mentionData) = entity, mentionData.userId == target {
                    mentionsTarget = true
                }
            }
            if mentionsTarget || messageData.message.contains(idString) {
                texts.append(messageData.message)
                if mentionsTarget && sourceMessageId == nil {
                    sourceMessageId = messageData.id
                }
            }
        }
        answer.mentioned = sourceMessageId != nil
        answer.names = ayuOpenByIdNames(texts: texts, users: users, peerId: peerId, bot: bot)
        let finalAnswer = answer
        let store = ayuOpenByIdAfter(ayuOpenByIdStore(account: account, users: users))
        guard let sourceMessageId else {
            return store
            |> map { _ -> AyuOpenByIdBotAnswer in
                return finalAnswer
            }
        }
        return store
        |> mapToSignal { _ -> Signal<Void, NoError> in
            return ayuOpenByIdAfter(ayuOpenByIdGetUsers(account: account, peerId: peerId, input: .inputUserFromMessage(.init(peer: inputPeer, msgId: sourceMessageId, userId: target))))
        }
        |> map { _ -> AyuOpenByIdBotAnswer in
            return finalAnswer
        }
    }
}

private func ayuOpenByIdResolve(account: Account, peerId: PeerId, names: [String]) -> Signal<AyuOpenByIdState, NoError> {
    guard let name = names.first else {
        return ayuOpenByIdState(account: account, peerId: peerId)
    }
    let rest = Array(names.dropFirst())
    return _internal_resolvePeerByName(account: account, name: name, referrer: nil, ageLimit: 0)
    |> filter { result -> Bool in
        if case .result = result {
            return true
        }
        return false
    }
    |> take(1)
    |> mapToSignal { _ -> Signal<AyuOpenByIdState, NoError> in
        return ayuOpenByIdState(account: account, peerId: peerId)
    }
    |> mapToSignal { state -> Signal<AyuOpenByIdState, NoError> in
        if state.isFull {
            return .single(state)
        }
        return ayuOpenByIdResolve(account: account, peerId: peerId, names: rest)
    }
}

private func ayuOpenByIdUse(account: Account, peerId: PeerId, bot: String, answer: AyuOpenByIdBotAnswer, fallback: AyuOpenByIdBotStatus) -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> {
    return ayuOpenByIdState(account: account, peerId: peerId)
    |> mapToSignal { state -> Signal<AyuOpenByIdState, NoError> in
        if state.isFull {
            return .single(state)
        }
        return ayuOpenByIdResolve(account: account, peerId: peerId, names: answer.names)
    }
    |> map { state -> (AyuOpenByIdState, AyuOpenByIdBotReport) in
        let status: AyuOpenByIdBotStatus
        if !answer.reachable {
            status = .unavailable
        } else if answer.startParam != nil {
            status = .needsStart
        } else if !answer.names.isEmpty || answer.mentioned {
            status = .noProfile
        } else {
            status = fallback
        }
        return (state, AyuOpenByIdBotReport(bot: bot, botPeerId: answer.botPeerId, startParam: answer.startParam, status: status))
    }
}

private func ayuOpenByIdBot(account: Account, peerId: PeerId, bot: String) -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> {
    let unavailable = AyuOpenByIdBotReport(bot: bot, botPeerId: nil, startParam: nil, status: .unavailable)
    return ayuOpenByIdResolveBot(account: account, bot: bot)
    |> timeout(8.0, queue: Queue.concurrentDefaultQueue(), alternate: .single(nil))
    |> mapToSignal { botPeer -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
        guard let botPeer else {
            return ayuOpenByIdState(account: account, peerId: peerId)
            |> map { state -> (AyuOpenByIdState, AyuOpenByIdBotReport) in
                return (state, unavailable)
            }
        }
        return ayuOpenByIdInline(account: account, peerId: peerId, bot: bot, botPeer: botPeer)
        |> timeout(12.0, queue: Queue.concurrentDefaultQueue(), alternate: .single(AyuOpenByIdBotAnswer(botPeerId: botPeer.id)))
        |> mapToSignal { answer -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
            return ayuOpenByIdUse(account: account, peerId: peerId, bot: bot, answer: answer, fallback: .empty)
        }
        |> mapToSignal { value -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
            let (state, report) = value
            if state.isFull {
                return .single((state, report))
            }
            return ayuOpenByIdHistory(account: account, peerId: peerId, bot: bot, botPeer: botPeer)
            |> timeout(8.0, queue: Queue.concurrentDefaultQueue(), alternate: .single(AyuOpenByIdBotAnswer()))
            |> mapToSignal { history -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
                if history.names.isEmpty && !history.mentioned {
                    return ayuOpenByIdState(account: account, peerId: peerId)
                    |> map { current -> (AyuOpenByIdState, AyuOpenByIdBotReport) in
                        return (current, report)
                    }
                }
                return ayuOpenByIdUse(account: account, peerId: peerId, bot: bot, answer: history, fallback: report.status)
                |> map { value -> (AyuOpenByIdState, AyuOpenByIdBotReport) in
                    let (current, historyReport) = value
                    if current.isFull {
                        return (current, historyReport)
                    }
                    return (current, report.status == .needsStart ? report : historyReport)
                }
            }
        }
    }
}

private func ayuOpenByIdBots(account: Account, peerId: PeerId, bots: [String], reports: [AyuOpenByIdBotReport]) -> Signal<AyuOpenByIdResult, NoError> {
    guard let bot = bots.first else {
        return ayuOpenByIdState(account: account, peerId: peerId)
        |> map { state -> AyuOpenByIdResult in
            return state.result(reports)
        }
    }
    let rest = Array(bots.dropFirst())
    return ayuOpenByIdBot(account: account, peerId: peerId, bot: bot)
    |> mapToSignal { value -> Signal<AyuOpenByIdResult, NoError> in
        let (state, report) = value
        if state.isFull {
            return .single(state.result(reports + [report]))
        }
        return ayuOpenByIdBots(account: account, peerId: peerId, bots: rest, reports: reports + [report])
    }
}

func _internal_ayuOpenById(account: Account, userId: Int64, bots: [String]) -> Signal<AyuOpenByIdResult, NoError> {
    guard userId > 0 else {
        return .single(.notFound([]))
    }
    let peerId = PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(userId))
    return ayuOpenByIdState(account: account, peerId: peerId)
    |> mapToSignal { state -> Signal<AyuOpenByIdState, NoError> in
        if state.isFull {
            return .single(state)
        }
        return ayuOpenByIdAfter(ayuOpenByIdDirect(account: account, peerId: peerId))
        |> mapToSignal { _ -> Signal<AyuOpenByIdState, NoError> in
            return ayuOpenByIdState(account: account, peerId: peerId)
        }
    }
    |> mapToSignal { state -> Signal<AyuOpenByIdResult, NoError> in
        if state.isFull {
            return .single(state.result([]))
        }
        return ayuOpenByIdBots(account: account, peerId: peerId, bots: bots, reports: [])
    }
}

func _internal_ayuAskBotById(account: Account, userId: Int64, bot: String) -> Signal<AyuOpenByIdResult, NoError> {
    guard userId > 0 else {
        return .single(.notFound([]))
    }
    let peerId = PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(userId))
    let unavailable = AyuOpenByIdBotReport(bot: bot, botPeerId: nil, startParam: nil, status: .unavailable)
    return ayuOpenByIdResolveBot(account: account, bot: bot)
    |> mapToSignal { botPeer -> Signal<AyuOpenByIdResult, NoError> in
        guard let botPeer else {
            return .single(.notFound([unavailable]))
        }
        let message = EnqueueMessage.message(text: "\(userId)", attributes: [], inlineStickers: [:], mediaReference: nil, threadId: nil, replyToMessageId: nil, replyToStoryId: nil, localGroupingKey: nil, correlationId: nil, bubbleUpEmojiOrStickersets: [])
        let poll: (Int) -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> = { _ in
            return ayuOpenByIdHistory(account: account, peerId: peerId, bot: bot, botPeer: botPeer)
            |> mapToSignal { answer -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
                return ayuOpenByIdUse(account: account, peerId: peerId, bot: bot, answer: answer, fallback: .empty)
            }
        }
        func attempt(_ index: Int) -> Signal<AyuOpenByIdResult, NoError> {
            return (Signal<Void, NoError>.single(Void()) |> delay(index == 0 ? 2.5 : 2.0, queue: Queue.concurrentDefaultQueue()))
            |> mapToSignal { _ -> Signal<(AyuOpenByIdState, AyuOpenByIdBotReport), NoError> in
                return poll(index)
            }
            |> mapToSignal { value -> Signal<AyuOpenByIdResult, NoError> in
                let (state, report) = value
                if state.isFull || index >= 5 || report.status == .noProfile {
                    return .single(state.result([report]))
                }
                return attempt(index + 1)
            }
        }
        return ayuOpenByIdAfter(enqueueMessages(account: account, peerId: botPeer.id, messages: [message]) |> map { _ in Void() })
        |> mapToSignal { _ -> Signal<AyuOpenByIdResult, NoError> in
            return attempt(0)
        }
    }
}
