import Foundation
import Postbox
import SwiftSignalKit
internal import TelegramApi
import MtProtoKit
import SGSimpleSettings

public enum AyuGramPluginAnswer {
    case data(Data)
    case error(Int32, String)
}

public enum AyuGramPluginProcessing {
    case applied
    case unreadable
    case forged(AyuGramPluginForgery)
}

public struct AyuGramPluginEffects {
    public var channelId: Int64?
    public var deletedIds: [Int32]
    public var applies: Bool

    public init(channelId: Int64? = nil, deletedIds: [Int32] = [], applies: Bool = true) {
        self.channelId = channelId
        self.deletedIds = deletedIds
        self.applies = applies
    }
}

private func ayuPluginObjects(_ data: Data) -> [Any] {
    guard data.count >= 4 else {
        return []
    }
    let reader = BufferReader(Buffer(data: data))
    guard let signature = reader.readInt32() else {
        return []
    }
    if signature == 481674261 {
        if let users = Api.parseVector(reader, elementSignature: 0, elementType: Api.User.self) {
            return users
        }
        return []
    }
    return Api.parse(reader, signature: signature).flatMap { [$0] } ?? []
}

private func ayuPluginPeers(_ objects: [Any]) -> (users: [Api.User], chats: [Api.Chat]) {
    var users: [Api.User] = []
    var chats: [Api.Chat] = []
    for object in objects {
        if let user = object as? Api.User {
            users.append(user)
        } else if let chat = object as? Api.Chat {
            chats.append(chat)
        } else if let described = object as? TypeConstructorDescription {
            for (name, field) in described.descriptionFields().1 {
                switch name {
                case "users":
                    users.append(contentsOf: field.value as? [Api.User] ?? [])
                case "chats":
                    chats.append(contentsOf: field.value as? [Api.Chat] ?? [])
                case "user":
                    if let user = field.value as? Api.User {
                        users.append(user)
                    }
                case "chat", "channel":
                    if let chat = field.value as? Api.Chat {
                        chats.append(chat)
                    }
                default:
                    break
                }
            }
        }
    }
    return (users, chats)
}

private func ayuPluginDated(_ updates: Api.Updates, date: Int32) -> Api.Updates {
    switch updates {
    case let .updates(value) where value.date <= 0:
        return .updates(.init(updates: value.updates, users: value.users, chats: value.chats, date: date, seq: value.seq))
    case let .updateShort(value) where value.date <= 0:
        return .updateShort(.init(update: value.update, date: date))
    default:
        return updates
    }
}

private func ayuPluginSentPlace(_ request: Data, accountPeerId: PeerId) -> String? {
    guard request.count >= 12 else {
        return nil
    }
    let reader = BufferReader(Buffer(data: request))
    guard reader.readInt32() != nil, reader.readInt32() != nil, let signature = reader.readInt32(), let peer = Api.parse(reader, signature: signature) as? Api.InputPeer else {
        return nil
    }
    switch peer {
    case .inputPeerSelf:
        return "u" + String(accountPeerId.id._internalGetInt64Value())
    case let .inputPeerUser(value):
        return "u" + String(value.userId)
    case let .inputPeerUserFromMessage(value):
        return "u" + String(value.userId)
    case let .inputPeerChat(value):
        return "g" + String(value.chatId)
    case let .inputPeerChannel(value):
        return "c" + String(value.channelId)
    case let .inputPeerChannelFromMessage(value):
        return "c" + String(value.channelId)
    case .inputPeerEmpty:
        return nil
    }
}

private func ayuPluginRemember(account: Account, request: Data, response: Data) {
    let objects = ayuPluginObjects(response)
    var evidence = ayuPluginEvidence(objects)
    if let updates = objects.first as? Api.Updates, case let .updateShortSentMessage(value) = updates, let place = ayuPluginSentPlace(request, accountPeerId: account.peerId) {
        for author in ["", "u" + String(account.peerId.id._internalGetInt64Value())] {
            evidence.addMessage(place: place, id: Int64(value.id), date: Int64(value.date), isOutgoing: true, author: author, content: value.media, open: ayuPluginObject)
        }
    }
    account.network.ayuPluginTraffic.ledger.add(evidence)
}

private func ayuPluginPlace(_ peerId: PeerId) -> String {
    let id = String(peerId.id._internalGetInt64Value())
    switch peerId.namespace {
    case Namespaces.Peer.CloudUser:
        return "u" + id
    case Namespaces.Peer.CloudGroup:
        return "g" + id
    case Namespaces.Peer.CloudChannel:
        return "c" + id
    default:
        return ""
    }
}

private func ayuPluginPeerId(_ place: String) -> PeerId? {
    guard let kind = place.first, let id = Int64(place.dropFirst()), id > 0 else {
        return nil
    }
    switch kind {
    case "u":
        return PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(id))
    case "g":
        return PeerId(namespace: Namespaces.Peer.CloudGroup, id: PeerId.Id._internalFromInt64Value(id))
    case "c":
        return PeerId(namespace: Namespaces.Peer.CloudChannel, id: PeerId.Id._internalFromInt64Value(id))
    default:
        return nil
    }
}

private func ayuPluginStoredEvidence(transaction: Transaction, accountPeerId: PeerId, messages: [(place: String, id: Int64)]) -> AyuGramPluginEvidence {
    var evidence = AyuGramPluginEvidence()
    for (place, id) in messages {
        guard let peerId = ayuPluginPeerId(place), let id = Int32(exactly: id), id > 0, let message = transaction.getMessage(MessageId(peerId: peerId, namespace: Namespaces.Message.Cloud, id: id)) else {
            continue
        }
        var marks: Set<String> = []
        var counters: [String: Int64] = [:]
        for attribute in message.attributes {
            if let attribute = attribute as? ViewCountMessageAttribute {
                counters["views"] = Int64(attribute.count)
            } else if let attribute = attribute as? ForwardCountMessageAttribute {
                counters["forwards"] = Int64(attribute.count)
            } else if let attribute = attribute as? BoostCountMessageAttribute {
                counters["fromBoostsApplied"] = Int64(attribute.count)
            } else if let attribute = attribute as? PaidStarsMessageAttribute {
                counters["paidMessageStars"] = attribute.stars.value
            } else if let attribute = attribute as? AuthorSignatureMessageAttribute {
                marks.insert("postAuthor " + attribute.signature)
            } else if let attribute = attribute as? InlineBotMessageAttribute, let botId = attribute.peerId {
                marks.insert("viaBotId " + String(botId.id._internalGetInt64Value()))
            }
        }
        if peerId == accountPeerId, let threadId = message.threadId {
            marks.insert("savedPeerId " + ayuPluginPlace(PeerId(threadId)))
        }
        let author = message.author.flatMap { ayuPluginPlace($0.id) } ?? ""
        for author in author == place ? ["", author] : [author] {
            evidence.addMessage(place: place, id: Int64(id), date: Int64(message.timestamp), isOutgoing: !message.flags.contains(.Incoming), author: author, marks: marks, counters: counters)
        }
    }
    return evidence
}

private func ayuPluginKnownPeers(_ updates: Api.Updates, proofs: [AyuGramPluginEvidence]) -> Api.Updates {
    let isKnownUser: (Api.User) -> Bool = { user in
        guard case let .user(value) = user else {
            return false
        }
        return proofs.contains(where: { $0.knows("u" + String(value.id)) })
    }
    let isKnownChat: (Api.Chat) -> Bool = { chat in
        switch chat {
        case let .channel(value):
            return proofs.contains(where: { $0.knows("c" + String(value.id)) })
        case let .chat(value):
            return proofs.contains(where: { $0.knows("g" + String(value.id)) })
        default:
            return false
        }
    }
    switch updates {
    case let .updates(value):
        return .updates(.init(updates: value.updates, users: value.users.filter(isKnownUser), chats: value.chats.filter(isKnownChat), date: value.date, seq: value.seq))
    case let .updatesCombined(value):
        return .updatesCombined(.init(updates: value.updates, users: value.users.filter(isKnownUser), chats: value.chats.filter(isKnownChat), date: value.date, seqStart: value.seqStart, seq: value.seq))
    default:
        return updates
    }
}

public func ayuPluginMedia(_ data: Data) -> Media? {
    switch ayuPluginObjects(data).first {
    case let document as Api.Document:
        return telegramMediaFileFromApiDocument(document, altDocuments: nil)
    case let photo as Api.Photo:
        return telegramMediaImageFromApiPhoto(photo)
    default:
        return nil
    }
}

public extension TelegramEngine {
    func ayuPluginAttach(_ traffic: AyuGramPluginTraffic?) {
        self.account.network.ayuPluginTraffic.traffic = traffic
    }

    func ayuPluginInvoke(method: String, data: Data, effects: AyuGramPluginEffects) -> Signal<AyuGramPluginAnswer, NoError> {
        let account = self.account
        return account.network.ayuRawRequest(name: method, payload: data, floodWaitLimit: 10)
        |> mapToSignal { response -> Signal<AyuGramPluginAnswer, MTRpcError> in
            ayuPluginRemember(account: account, request: data, response: response)
            guard effects.applies else {
                return .single(.data(response))
            }
            return ayuPluginApplyAnswer(account: account, response: response, effects: effects)
            |> castError(MTRpcError.self)
            |> map { _ -> AyuGramPluginAnswer in
                return .data(response)
            }
        }
        |> `catch` { error -> Signal<AyuGramPluginAnswer, NoError> in
            return .single(.error(error.errorCode, error.errorDescription ?? ""))
        }
    }

    func ayuPluginProcess(data: Data) -> Signal<AyuGramPluginProcessing, NoError> {
        let account = self.account
        return deferred { () -> Signal<AyuGramPluginProcessing, NoError> in
            let date = account.network.getApproximateRemoteTimestamp()
            let proofs = account.network.ayuPluginTraffic.ledger.proofs
            let updates: Api.Updates
            switch ayuPluginObjects(data).first {
            case let value as Api.Updates:
                updates = ayuPluginKnownPeers(ayuPluginDated(value, date: date), proofs: proofs)
            case let value as Api.Update:
                updates = .updateShort(.init(update: value, date: date))
            default:
                return .single(.unreadable)
            }
            let claimed = ayuPluginEvidence([updates])
            let unknown = claimed.unknownMessages(in: proofs)
            let accountPeerId = account.peerId
            let stored: Signal<AyuGramPluginEvidence, NoError>
            if unknown.isEmpty {
                stored = .single(AyuGramPluginEvidence())
            } else {
                stored = account.postbox.transaction { transaction -> AyuGramPluginEvidence in
                    return ayuPluginStoredEvidence(transaction: transaction, accountPeerId: accountPeerId, messages: unknown)
                }
            }
            return stored
            |> map { evidence -> AyuGramPluginProcessing in
                if let forgery = claimed.forgery(against: proofs + [evidence]) {
                    return .forged(forgery)
                }
                account.stateManager.addUpdates(updates)
                return .applied
            }
        }
    }

    func ayuPluginApply(pts: Int32, count: Int32, channelId: Int64?) {
        if let channelId, channelId != 0 {
            self.account.stateManager.addUpdateGroups([.updateChannelPts(channelId: channelId, pts: pts, ptsCount: count)])
        } else {
            self.account.stateManager.addUpdateGroups([.updatePts(pts: pts, ptsCount: count)])
        }
    }

    func ayuPluginDeleteLocally(ids: [EngineMessage.Id]) -> Signal<Void, NoError> {
        let mediaBox = self.account.postbox.mediaBox
        return self.account.postbox.transaction { transaction -> Void in
            _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids)
        }
    }
}

private func ayuPluginApplyAnswer(account: Account, response: Data, effects: AyuGramPluginEffects) -> Signal<Void, NoError> {
    let objects = ayuPluginObjects(response)
    if let updates = objects.first as? Api.Updates {
        if case .updateShortSentMessage = updates {
            return .single(Void())
        }
        account.stateManager.addUpdates(updates)
        return .single(Void())
    }
    var position: (pts: Int32, count: Int32)?
    if let affected = objects.first as? Api.messages.AffectedMessages, case let .affectedMessages(value) = affected {
        position = (value.pts, value.ptsCount)
    } else if let affected = objects.first as? Api.messages.AffectedHistory, case let .affectedHistory(value) = affected {
        position = (value.pts, value.ptsCount)
    } else if let affected = objects.first as? Api.messages.AffectedFoundMessages, case let .affectedFoundMessages(value) = affected {
        position = (value.pts, value.ptsCount)
    }
    if let position {
        let channelId = effects.channelId
        let deletedIds = effects.deletedIds
        let mediaBox = account.postbox.mediaBox
        let advance: () -> Void = {
            if let channelId, channelId != 0 {
                account.stateManager.addUpdateGroups([.updateChannelPts(channelId: channelId, pts: position.pts, ptsCount: position.count)])
            } else {
                account.stateManager.addUpdateGroups([.updatePts(pts: position.pts, ptsCount: position.count)])
            }
        }
        if deletedIds.isEmpty {
            advance()
            return .single(Void())
        }
        return account.postbox.transaction { transaction -> Void in
            let ids: [MessageId]
            if let channelId, channelId != 0 {
                let peerId = PeerId(namespace: Namespaces.Peer.CloudChannel, id: PeerId.Id._internalFromInt64Value(channelId))
                ids = deletedIds.map { MessageId(peerId: peerId, namespace: Namespaces.Message.Cloud, id: $0) }
            } else {
                ids = transaction.messageIdsForGlobalIds(deletedIds)
            }
            _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids)
        }
        |> map { _ -> Void in
            advance()
        }
    }
    let (users, chats) = ayuPluginPeers(objects)
    if users.isEmpty && chats.isEmpty {
        return .single(Void())
    }
    let accountPeerId = account.peerId
    return account.postbox.transaction { transaction -> Void in
        updatePeers(transaction: transaction, accountPeerId: accountPeerId, peers: AccumulatedPeers(transaction: transaction, chats: chats, users: users))
    }
}
