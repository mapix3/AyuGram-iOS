import Foundation
import Postbox
import TelegramCore

final class AyuGramPluginLocalMessages {
    static let shared = AyuGramPluginLocalMessages()

    private struct Key: Hashable {
        let peerId: PeerId
        let id: Int32
    }

    private let lock = NSLock()
    private var known: [Key: Int64] = [:]
    private var order: [Key] = []

    func note(_ message: Message) {
        guard message.id.namespace != Namespaces.Message.Cloud, let unique = message.globallyUniqueId else {
            return
        }
        let key = Key(peerId: message.id.peerId, id: message.id.id)
        self.lock.lock()
        if self.known.updateValue(unique, forKey: key) == nil {
            self.order.append(key)
            if self.order.count > 500 {
                self.known.removeValue(forKey: self.order.removeFirst())
            }
        }
        self.lock.unlock()
    }

    func unique(peerId: PeerId, id: Int32) -> Int64? {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return self.known[Key(peerId: peerId, id: id)]
    }
}

func ayuGramDialogId(_ peerId: EnginePeer.Id) -> Int64 {
    let id = peerId.id._internalGetInt64Value()
    switch peerId.namespace {
    case Namespaces.Peer.CloudUser:
        return id
    case Namespaces.Peer.CloudGroup, Namespaces.Peer.CloudChannel:
        return -id
    default:
        return peerId.toInt64()
    }
}

func ayuGramMessageId(_ id: MessageId) -> Int32 {
    switch id.namespace {
    case Namespaces.Message.Cloud, Namespaces.Message.ScheduledCloud, Namespaces.Message.QuickReplyCloud:
        return id.id
    default:
        return -abs(id.id)
    }
}

func ayuGramDialogId(raw: Any?) -> Int64 {
    guard let value = (raw as? String).flatMap({ Int64($0) }) ?? (raw as? NSNumber)?.int64Value else {
        return 0
    }
    return ayuGramDialogId(EnginePeer.Id(value))
}

enum AyuGramPluginDialogs {
    static func peerId(_ dialogId: Int64, transaction: Transaction) -> PeerId? {
        if dialogId == 0 {
            return nil
        }
        if dialogId > 0 {
            let candidate = PeerId(dialogId)
            if candidate.namespace == Namespaces.Peer.SecretChat, transaction.getPeer(candidate) != nil {
                return candidate
            }
            return PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(dialogId))
        }
        let raw = dialogId < -1_000_000_000_000 ? -dialogId - 1_000_000_000_000 : -dialogId
        let channelId = PeerId(namespace: Namespaces.Peer.CloudChannel, id: PeerId.Id._internalFromInt64Value(raw))
        if transaction.getPeer(channelId) != nil {
            return channelId
        }
        let groupId = PeerId(namespace: Namespaces.Peer.CloudGroup, id: PeerId.Id._internalFromInt64Value(raw))
        return transaction.getPeer(groupId) != nil ? groupId : channelId
    }

    static func messageId(peerId: PeerId, _ id: Int64, transaction: Transaction) -> MessageId? {
        guard let value = Int32(exactly: id), value != 0 else {
            return nil
        }
        if value > 0 {
            let cloud = MessageId(peerId: peerId, namespace: Namespaces.Message.Cloud, id: value)
            if transaction.messageExists(id: cloud) {
                return cloud
            }
            let scheduled = MessageId(peerId: peerId, namespace: Namespaces.Message.ScheduledCloud, id: value)
            return transaction.messageExists(id: scheduled) ? scheduled : cloud
        }
        for namespace in [Namespaces.Message.Local, Namespaces.Message.ScheduledLocal, Namespaces.Message.SecretIncoming] {
            let local = MessageId(peerId: peerId, namespace: namespace, id: -value)
            if transaction.messageExists(id: local) {
                return local
            }
        }
        return AyuGramPluginLocalMessages.shared.unique(peerId: peerId, id: -value).flatMap { transaction.messageIdForGloballyUniqueMessageId(peerId: peerId, id: $0) }
    }

    static func messageIds(_ dialogId: Int64, _ ids: [Int32], transaction: Transaction) -> [MessageId] {
        guard let peerId = AyuGramPluginDialogs.peerId(dialogId, transaction: transaction) else {
            return transaction.messageIdsForGlobalIds(ids.filter { $0 > 0 })
        }
        return ids.compactMap { AyuGramPluginDialogs.messageId(peerId: peerId, Int64($0), transaction: transaction) }
    }

    static func message(_ dialogId: Int64, _ id: Int64, transaction: Transaction) -> Message? {
        guard let peerId = AyuGramPluginDialogs.peerId(dialogId, transaction: transaction) else {
            return Int32(exactly: id).flatMap { transaction.messageIdsForGlobalIds([$0]).first }.flatMap { transaction.getMessage($0) }
        }
        return AyuGramPluginDialogs.messageId(peerId: peerId, id, transaction: transaction).flatMap { transaction.getMessage($0) }
    }
}
