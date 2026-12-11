import Foundation
internal import TelegramApi
import Postbox
import SwiftSignalKit
import MtProtoKit

private struct AyuGramUnreadDialog {
    let peerId: PeerId
    let inputPeer: Api.InputPeer
    let inputChannel: Api.InputChannel?
    let isForum: Bool
    let unreadCount: Int32
    let unreadMark: Bool
    let unreadMentions: Int32
    let unreadReactions: Int32
    let topMessage: Int32
}

private struct AyuGramDialogsPage {
    var unread: [AyuGramUnreadDialog] = []
    var nextOffset: (date: Int32, id: Int32, peer: Api.InputPeer)?
}

private func ayuGramFetchDialogsPage(postbox: Postbox, network: Network, accountPeerId: PeerId, folderId: Int32, offsetDate: Int32, offsetId: Int32, offsetPeer: Api.InputPeer) -> Signal<AyuGramDialogsPage?, NoError> {
    return network.request(Api.functions.messages.getDialogs(flags: 1 << 1, folderId: folderId, offsetDate: offsetDate, offsetId: offsetId, offsetPeer: offsetPeer, limit: 100, hash: 0))
    |> map(Optional.init)
    |> `catch` { _ -> Signal<Api.messages.Dialogs?, NoError> in
        return .single(nil)
    }
    |> mapToSignal { result -> Signal<AyuGramDialogsPage?, NoError> in
        guard let result else {
            return .single(nil)
        }
        let dialogs: [Api.Dialog]
        let messages: [Api.Message]
        let chats: [Api.Chat]
        let users: [Api.User]
        var isLast = true
        switch result {
        case let .dialogs(data):
            dialogs = data.dialogs
            messages = data.messages
            chats = data.chats
            users = data.users
        case let .dialogsSlice(data):
            dialogs = data.dialogs
            messages = data.messages
            chats = data.chats
            users = data.users
            isLast = data.dialogs.count < 100
        case .dialogsNotModified:
            return .single(AyuGramDialogsPage())
        }
        return postbox.transaction { transaction -> AyuGramDialogsPage? in
            var peers: [PeerId: Peer] = [:]
            for chat in chats {
                if let peer = mergeGroupOrChannel(lhs: transaction.getPeer(chat.peerId), rhs: chat) {
                    peers[peer.id] = peer
                }
            }
            for user in users {
                let peer = TelegramUser(user: user)
                peers[peer.id] = peer
            }
            var timestamps: [MessageId: Int32] = [:]
            for message in messages {
                if let stored = StoreMessage(apiMessage: message, accountPeerId: accountPeerId, peerIsForum: false), case let .Id(id) = stored.id {
                    timestamps[id] = stored.timestamp
                }
            }
            var page = AyuGramDialogsPage()
            var lastDialog: (peerId: PeerId, topMessage: Int32)?
            for dialog in dialogs {
                guard case let .dialog(data) = dialog else {
                    continue
                }
                let peerId = data.peer.peerId
                lastDialog = (peerId, data.topMessage)
                guard let peer = peers[peerId] ?? transaction.getPeer(peerId), let inputPeer = apiInputPeer(peer) else {
                    continue
                }
                let unreadMark = (data.flags & (1 << 3)) != 0
                if data.unreadCount > 0 || unreadMark || data.unreadMentionsCount > 0 || data.unreadReactionsCount > 0 {
                    var isForum = false
                    if let channel = peer as? TelegramChannel, channel.flags.contains(.isForum) {
                        isForum = true
                    }
                    page.unread.append(AyuGramUnreadDialog(peerId: peerId, inputPeer: inputPeer, inputChannel: apiInputChannel(peer), isForum: isForum, unreadCount: data.unreadCount, unreadMark: unreadMark, unreadMentions: data.unreadMentionsCount, unreadReactions: data.unreadReactionsCount, topMessage: data.topMessage))
                }
            }
            if !isLast, let lastDialog, let peer = peers[lastDialog.peerId] ?? transaction.getPeer(lastDialog.peerId), let inputPeer = apiInputPeer(peer) {
                let messageId = MessageId(peerId: lastDialog.peerId, namespace: Namespaces.Message.Cloud, id: lastDialog.topMessage)
                let date = timestamps[messageId] ?? 0
                if date != 0 && !(date == offsetDate && lastDialog.topMessage == offsetId) {
                    page.nextOffset = (date, lastDialog.topMessage, inputPeer)
                }
            }
            return page
        }
    }
}

private func ayuGramCollectUnreadDialogs(postbox: Postbox, network: Network, accountPeerId: PeerId, folderId: Int32, offsetDate: Int32, offsetId: Int32, offsetPeer: Api.InputPeer, collected: [AyuGramUnreadDialog], pagesLeft: Int) -> Signal<[AyuGramUnreadDialog], NoError> {
    return ayuGramFetchDialogsPage(postbox: postbox, network: network, accountPeerId: accountPeerId, folderId: folderId, offsetDate: offsetDate, offsetId: offsetId, offsetPeer: offsetPeer)
    |> mapToSignal { page -> Signal<[AyuGramUnreadDialog], NoError> in
        guard let page else {
            return .single(collected)
        }
        let updated = collected + page.unread
        if let next = page.nextOffset, pagesLeft > 1 {
            return ayuGramCollectUnreadDialogs(postbox: postbox, network: network, accountPeerId: accountPeerId, folderId: folderId, offsetDate: next.date, offsetId: next.id, offsetPeer: next.peer, collected: updated, pagesLeft: pagesLeft - 1)
        }
        return .single(updated)
    }
}

private func ayuGramReadForumTopics(network: Network, inputPeer: Api.InputPeer, offset: ForumTopicsPage.Offset?, pagesLeft: Int) -> Signal<Never, NoError> {
    let request = forumTopicsPageRequest(peer: inputPeer, query: nil, iconEmojiId: nil, isClosed: nil, offset: offset, limit: 100)
    return network.request(request)
    |> map(Optional.init)
    |> `catch` { _ -> Signal<Api.messages.ForumTopics?, NoError> in
        return .single(nil)
    }
    |> mapToSignal { result -> Signal<Never, NoError> in
        guard let result else {
            return .complete()
        }
        let payload = result.payload
        var signals: [Signal<Never, NoError>] = []
        var lastOffset: ForumTopicsPage.Offset?
        for topic in payload.topics {
            guard case let .forumTopic(data) = topic else {
                continue
            }
            lastOffset = ForumTopicsPage.Offset(date: data.date, messageId: data.topMessage, topicId: data.id)
            if data.unreadCount > 0 {
                signals.append(network.request(Api.functions.messages.readDiscussion(peer: inputPeer, msgId: data.id, readMaxId: data.topMessage))
                |> `catch` { _ -> Signal<Api.Bool, NoError> in
                    return .single(.boolFalse)
                }
                |> ignoreValues)
            }
            if data.unreadMentionsCount > 0 {
                signals.append(network.request(Api.functions.messages.readMentions(flags: 1 << 0, peer: inputPeer, topMsgId: data.id))
                |> map(Optional.init)
                |> `catch` { _ -> Signal<Api.messages.AffectedHistory?, NoError> in
                    return .single(nil)
                }
                |> ignoreValues)
            }
            if data.unreadReactionsCount > 0 {
                signals.append(network.request(Api.functions.messages.readReactions(flags: 1 << 0, peer: inputPeer, topMsgId: data.id, savedPeerId: nil))
                |> map(Optional.init)
                |> `catch` { _ -> Signal<Api.messages.AffectedHistory?, NoError> in
                    return .single(nil)
                }
                |> ignoreValues)
            }
        }
        var chain: Signal<Never, NoError> = .complete()
        for signal in signals {
            chain = chain |> then(signal)
        }
        if payload.topics.count >= 100, pagesLeft > 1, let lastOffset, lastOffset != offset {
            chain = chain |> then(ayuGramReadForumTopics(network: network, inputPeer: inputPeer, offset: lastOffset, pagesLeft: pagesLeft - 1))
        }
        return chain
    }
}

private func ayuGramReadDialog(network: Network, dialog: AyuGramUnreadDialog) -> Signal<Never, NoError> {
    var signals: [Signal<Never, NoError>] = []
    if dialog.isForum {
        signals.append(ayuGramReadForumTopics(network: network, inputPeer: dialog.inputPeer, offset: nil, pagesLeft: 50))
    }
    if dialog.unreadCount > 0 || dialog.unreadMark {
        let maxId = max(dialog.topMessage, 1)
        if let inputChannel = dialog.inputChannel {
            signals.append(network.request(Api.functions.channels.readHistory(channel: inputChannel, maxId: maxId))
            |> `catch` { _ -> Signal<Api.Bool, NoError> in
                return .single(.boolFalse)
            }
            |> ignoreValues)
        } else {
            signals.append(network.request(Api.functions.messages.readHistory(peer: dialog.inputPeer, maxId: maxId))
            |> map(Optional.init)
            |> `catch` { _ -> Signal<Api.messages.AffectedMessages?, NoError> in
                return .single(nil)
            }
            |> ignoreValues)
        }
    }
    if dialog.unreadMark {
        signals.append(network.request(Api.functions.messages.markDialogUnread(flags: 0, parentPeer: nil, peer: .inputDialogPeer(.init(peer: dialog.inputPeer))))
        |> `catch` { _ -> Signal<Api.Bool, NoError> in
            return .single(.boolFalse)
        }
        |> ignoreValues)
    }
    if dialog.unreadMentions > 0 && !dialog.isForum {
        signals.append(network.request(Api.functions.messages.readMentions(flags: 0, peer: dialog.inputPeer, topMsgId: nil))
        |> map(Optional.init)
        |> `catch` { _ -> Signal<Api.messages.AffectedHistory?, NoError> in
            return .single(nil)
        }
        |> ignoreValues)
    }
    if dialog.unreadReactions > 0 && !dialog.isForum {
        signals.append(network.request(Api.functions.messages.readReactions(flags: 0, peer: dialog.inputPeer, topMsgId: nil, savedPeerId: nil))
        |> map(Optional.init)
        |> `catch` { _ -> Signal<Api.messages.AffectedHistory?, NoError> in
            return .single(nil)
        }
        |> ignoreValues)
    }
    var chain: Signal<Never, NoError> = .complete()
    for signal in signals {
        chain = chain |> then(signal)
    }
    return chain
}

func _internal_ayuGramReadAllMessagesOnServer(postbox: Postbox, network: Network, accountPeerId: PeerId) -> Signal<Int, NoError> {
    let main = ayuGramCollectUnreadDialogs(postbox: postbox, network: network, accountPeerId: accountPeerId, folderId: 0, offsetDate: 0, offsetId: 0, offsetPeer: .inputPeerEmpty, collected: [], pagesLeft: 200)
    let archive = ayuGramCollectUnreadDialogs(postbox: postbox, network: network, accountPeerId: accountPeerId, folderId: 1, offsetDate: 0, offsetId: 0, offsetPeer: .inputPeerEmpty, collected: [], pagesLeft: 200)
    return combineLatest(main, archive)
    |> take(1)
    |> mapToSignal { mainDialogs, archiveDialogs -> Signal<Int, NoError> in
        var seen = Set<PeerId>()
        var dialogs: [AyuGramUnreadDialog] = []
        for dialog in mainDialogs + archiveDialogs {
            if seen.insert(dialog.peerId).inserted {
                dialogs.append(dialog)
            }
        }
        var chain: Signal<Never, NoError> = .complete()
        for dialog in dialogs {
            chain = chain |> then(ayuGramReadDialog(network: network, dialog: dialog))
        }
        let applyLocally = postbox.transaction { transaction -> Int in
            for dialog in dialogs {
                guard let peer = transaction.getPeer(dialog.peerId) else {
                    continue
                }
                _internal_readPeerHistoryToTopInteractively(transaction: transaction, peer: peer, principalNamespace: Namespaces.Message.Cloud, synchronize: false)
                transaction.applyMarkUnread(peerId: dialog.peerId, namespace: Namespaces.Message.Cloud, value: false, interactive: false)
                transaction.replaceMessageTagSummary(peerId: dialog.peerId, threadId: nil, tagMask: .unseenPersonalMessage, namespace: Namespaces.Message.Cloud, customTag: nil, count: 0, maxId: dialog.topMessage)
                transaction.replaceMessageTagSummary(peerId: dialog.peerId, threadId: nil, tagMask: .unseenReaction, namespace: Namespaces.Message.Cloud, customTag: nil, count: 0, maxId: dialog.topMessage)
            }
            for groupId in [PeerGroupId.root, Namespaces.PeerGroup.archive] {
                for peerId in transaction.getUnreadChatListPeerIds(groupId: groupId, filterPredicate: nil, additionalFilter: nil, stopOnFirstMatch: false) {
                    if let peer = transaction.getPeer(peerId) {
                        _internal_readPeerHistoryToTopInteractively(transaction: transaction, peer: peer, principalNamespace: Namespaces.Message.Cloud, synchronize: false)
                        transaction.applyMarkUnread(peerId: peerId, namespace: Namespaces.Message.Cloud, value: false, interactive: false)
                    }
                }
            }
            return dialogs.count
        }
        return chain
        |> map { _ -> Int in
            return 0
        }
        |> then(applyLocally)
    }
}
