import Foundation
import Postbox
import TelegramCore

extension AyuGramPluginTL {
    private static let archive: Int32 = 1

    private func notifications(_ id: PeerId) -> Object {
        var result = self.object("peerNotifySettings")
        guard let settings = self.transaction?.getPeerNotificationSettings(id: id) as? TelegramPeerNotificationSettings else {
            return result
        }
        switch settings.muteState {
        case let .muted(until):
            result["mute_until"] = until
        case .unmuted:
            result["mute_until"] = 0
        case .default:
            break
        }
        switch settings.displayPreviews {
        case .show:
            result["show_previews"] = true
        case .hide:
            result["show_previews"] = false
        case .default:
            break
        }
        if settings.messageSound == .none {
            result["silent"] = true
        }
        return result
    }

    private func dialog(_ id: PeerId, _ group: PeerGroupId, _ index: ChatListIndex) -> Object? {
        guard let transaction = self.transaction, id.namespace != Namespaces.Peer.SecretChat else {
            return nil
        }
        var result = self.object("dialog", [
            "pinned": self.flag(index.pinningIndex != nil),
            "peer": self.peer(id),
            "top_message": transaction.getTopPeerMessageIndex(peerId: id).flatMap({ self.messageId($0.id) }) ?? 0,
            "read_inbox_max_id": 0,
            "read_outbox_max_id": 0,
            "unread_count": 0,
            "unread_mentions_count": transaction.getMessageCounterStats(MessageCounterKey(peerId: id, threadId: nil, kind: .mention))?.count ?? 0,
            "unread_reactions_count": transaction.getMessageCounterStats(MessageCounterKey(peerId: id, threadId: nil, kind: .reaction))?.count ?? 0,
            "unread_poll_votes_count": transaction.getMessageCounterStats(MessageCounterKey(peerId: id, threadId: nil, kind: .pollVote))?.count ?? 0,
            "notify_settings": self.notifications(id),
            "folder_id": group == .root ? nil : AyuGramPluginTL.archive,
            "last_message_date": index.messageIndex.timestamp
        ])
        if let state = transaction.getCombinedPeerReadState(id) {
            result["unread_count"] = state.count
            result["unread_mark"] = self.flag(state.markedUnread)
            for (namespace, value) in state.states where namespace == Namespaces.Message.Cloud {
                if case let .idBased(maxIncomingReadId, maxOutgoingReadId, _, _, _) = value {
                    result["read_inbox_max_id"] = maxIncomingReadId
                    result["read_outbox_max_id"] = maxOutgoingReadId
                }
            }
        }
        return result
    }

    func dialog(_ id: PeerId) -> Object? {
        guard let (group, index) = self.transaction?.getPeerChatListIndex(id) else {
            return nil
        }
        return self.dialog(id, group, index)
    }

    func dialogs(folder: Int32, limit: Int) -> [Object] {
        guard let transaction = self.transaction else {
            return []
        }
        let group: PeerGroupId = folder == AyuGramPluginTL.archive ? Namespaces.PeerGroup.archive : .root
        let entries = transaction.chatListGetAllPeerIds(groupId: group).compactMap { id -> (PeerId, ChatListIndex)? in
            guard let (_, index) = transaction.getPeerChatListIndex(id) else {
                return nil
            }
            return (id, index)
        }
        return entries.sorted(by: { $0.1 > $1.1 }).prefix(max(0, limit)).compactMap { self.dialog($0.0, group, $0.1) }
    }

    func contacts() -> [Object] {
        guard let transaction = self.transaction else {
            return []
        }
        return transaction.getContactPeerIds().compactMap { transaction.getPeer($0).flatMap(self.entity) }
    }

    func unread() -> Int32 {
        guard let transaction = self.transaction else {
            return 0
        }
        return transaction.getTotalUnreadState(groupId: .root).count(for: .filtered, in: .messages, with: .all)
    }

    private func pinned(_ id: MessageId?) -> Int32? {
        return id.flatMap(self.messageId)
    }

    private func ttl(_ value: CachedPeerAutoremoveTimeout) -> Int32? {
        if case let .known(timeout) = value {
            return timeout?.peerValue
        }
        return nil
    }

    private func bot(_ info: BotInfo, _ id: PeerId) -> Object {
        return self.object("botInfo", [
            "user_id": self.raw(id),
            "description": info.description,
            "description_photo": info.photo.flatMap({ self.photo($0) }),
            "description_document": info.video.flatMap({ self.document($0) }),
            "commands": info.commands.map({ self.object("botCommand", ["ephemeral": self.flag($0.isEphemeral), "command": $0.text, "description": $0.description]) }),
            "privacy_policy_url": info.privacyPolicyUrl
        ])
    }

    private func invitation(_ value: ExportedInvitation?) -> Object? {
        switch value {
        case let .link(link, title, isPermanent, requestApproval, isRevoked, adminId, date, startDate, expireDate, usageLimit, count, requestedCount, _):
            return self.object("chatInviteExported", [
                "revoked": self.flag(isRevoked), "permanent": self.flag(isPermanent), "request_needed": self.flag(requestApproval), "link": link,
                "admin_id": self.raw(adminId), "date": date, "start_date": startDate, "expire_date": expireDate, "usage_limit": usageLimit,
                "usage": count, "requested": requestedCount, "title": title
            ])
        case .publicJoinRequest:
            return self.object("chatInvitePublicJoinRequests")
        case .none:
            return nil
        }
    }

    private func reactions(_ value: EnginePeerCachedInfoItem<PeerReactionSettings>) -> Object? {
        guard case let .known(settings) = value else {
            return nil
        }
        switch settings.allowedReactions {
        case .all:
            return self.object("chatReactionsAll", ["allow_custom": true])
        case .empty:
            return self.object("chatReactionsNone")
        case let .limited(items):
            return self.object("chatReactionsSome", ["reactions": items.map({ item -> Object in
                switch item {
                case let .builtin(emoji):
                    return self.object("reactionEmoji", ["emoticon": emoji])
                case let .custom(fileId):
                    return self.object("reactionCustomEmoji", ["document_id": self.long(fileId)])
                case .stars:
                    return self.object("reactionPaid")
                }
            })])
        }
    }

    private func known(_ value: CachedPeerProfilePhoto) -> Object? {
        if case let .known(image) = value {
            return image.flatMap({ self.photo($0) })
        }
        return nil
    }

    private func folder(_ id: PeerId) -> Int32? {
        guard let (group, _) = self.transaction?.getPeerChatListIndex(id), group != .root else {
            return nil
        }
        return AyuGramPluginTL.archive
    }

    func full(_ id: PeerId) -> Object? {
        switch self.transaction?.getPeerCachedData(peerId: id) {
        case let data as CachedUserData:
            return self.full(id, data)
        case let data as CachedGroupData:
            return self.full(id, data)
        case let data as CachedChannelData:
            return self.full(id, data)
        default:
            return nil
        }
    }

    private func full(_ id: PeerId, _ data: CachedUserData) -> Object {
        var result = self.object("userFull", [
            "blocked": self.flag(data.isBlocked),
            "phone_calls_available": self.flag(data.voiceCallsAvailable),
            "phone_calls_private": self.flag(data.callsPrivate),
            "can_pin_message": self.flag(data.canPinMessages),
            "has_scheduled": self.flag(data.hasScheduledMessages),
            "video_calls_available": self.flag(data.videoCallsAvailable),
            "voice_messages_forbidden": self.flag(!data.voiceMessagesAvailable),
            "id": self.raw(id),
            "about": data.about,
            "settings": self.object("peerSettings"),
            "personal_photo": self.known(data.personalPhoto),
            "profile_photo": self.known(data.photo),
            "fallback_photo": self.known(data.fallbackPhoto),
            "notify_settings": self.notifications(id),
            "bot_info": data.botInfo.flatMap({ self.bot($0, id) }),
            "pinned_msg_id": self.pinned(data.pinnedMessageId),
            "common_chats_count": data.commonGroupCount,
            "folder_id": self.folder(id),
            "ttl_period": self.ttl(data.autoremoveTimeout),
            "birthday": data.birthday.flatMap({ self.object("birthday", ["day": $0.day, "month": $0.month, "year": $0.year]) }),
            "stargifts_count": data.starGiftsCount
        ])
        if case let .known(channel) = data.personalChannel, let channel {
            result["personal_channel_id"] = self.raw(channel.peerId)
            result["personal_channel_message"] = channel.topMessageId ?? 0
        }
        return result
    }

    private func participant(_ value: GroupParticipant) -> Object {
        switch value {
        case let .member(id, invitedBy, invitedAt, rank):
            return self.object("chatParticipant", ["user_id": self.raw(id), "inviter_id": self.raw(invitedBy), "date": invitedAt, "rank": rank])
        case let .creator(id, rank):
            return self.object("chatParticipantCreator", ["user_id": self.raw(id), "rank": rank])
        case let .admin(id, invitedBy, invitedAt, rank):
            return self.object("chatParticipantAdmin", ["user_id": self.raw(id), "inviter_id": self.raw(invitedBy), "date": invitedAt, "rank": rank])
        }
    }

    private func full(_ id: PeerId, _ data: CachedGroupData) -> Object {
        let participants = data.participants.flatMap({ value in
            return self.object("chatParticipants", ["chat_id": self.raw(id), "participants": value.participants.map(self.participant), "version": value.version])
        })
        return self.object("chatFull", [
            "can_set_username": self.flag(data.flags.contains(.canChangeUsername)),
            "has_scheduled": self.flag(data.hasScheduledMessages),
            "id": self.raw(id),
            "about": data.about ?? "",
            "participants": participants ?? self.object("chatParticipantsForbidden", ["chat_id": self.raw(id)]),
            "chat_photo": data.photo.flatMap({ self.photo($0) }),
            "notify_settings": self.notifications(id),
            "exported_invite": self.invitation(data.exportedInvitation),
            "bot_info": self.filled(data.botInfos.map({ self.bot($0.botInfo, $0.peerId) })),
            "pinned_msg_id": self.pinned(data.pinnedMessageId),
            "folder_id": self.folder(id),
            "ttl_period": self.ttl(data.autoremoveTimeout),
            "requests_pending": data.inviteRequestsPending,
            "recent_requesters": data.inviteRequestsPending == nil ? nil : [String](),
            "available_reactions": self.reactions(data.reactionSettings)
        ])
    }

    private func full(_ id: PeerId, _ data: CachedChannelData) -> Object {
        let state = self.dialog(id)
        var result = self.object("channelFull", [
            "can_view_participants": self.flag(data.flags.contains(.canDisplayParticipants)),
            "can_set_username": self.flag(data.flags.contains(.canChangeUsername)),
            "can_set_stickers": self.flag(data.flags.contains(.canSetStickerSet)),
            "hidden_prehistory": self.flag(!data.flags.contains(.preHistoryEnabled)),
            "has_scheduled": self.flag(data.hasScheduledMessages),
            "can_view_stats": self.flag(data.flags.contains(.canViewStats)),
            "id": self.raw(id),
            "about": data.about ?? "",
            "participants_count": data.participantsSummary.memberCount,
            "admins_count": data.participantsSummary.adminCount,
            "kicked_count": data.participantsSummary.kickedCount,
            "banned_count": data.participantsSummary.kickedCount == nil ? nil : data.participantsSummary.bannedCount ?? 0,
            "read_inbox_max_id": state?["read_inbox_max_id"] ?? 0,
            "read_outbox_max_id": state?["read_outbox_max_id"] ?? 0,
            "unread_count": state?["unread_count"] ?? 0,
            "chat_photo": data.photo.flatMap({ self.photo($0) }) ?? self.object("photoEmpty", ["id": "0"]),
            "notify_settings": self.notifications(id),
            "exported_invite": self.invitation(data.exportedInvitation),
            "bot_info": data.botInfos.map({ self.bot($0.botInfo, $0.peerId) }),
            "pinned_msg_id": self.pinned(data.pinnedMessageId),
            "available_min_id": data.minAvailableMessageId?.id,
            "folder_id": self.folder(id),
            "slowmode_seconds": data.slowModeTimeout,
            "slowmode_next_send_date": data.slowModeValidUntilTimestamp,
            "stats_dc": data.statsDatacenterId == 0 ? nil : data.statsDatacenterId,
            "pts": 0,
            "ttl_period": self.ttl(data.autoremoveTimeout),
            "requests_pending": data.inviteRequestsPending,
            "recent_requesters": data.inviteRequestsPending == nil ? nil : [String](),
            "default_send_as": data.sendAsPeerId.flatMap(self.peer),
            "available_reactions": self.reactions(data.reactionSettings),
            "boosts_applied": data.appliedBoosts,
            "boosts_unrestrict": data.boostsToUnrestrict,
            "stargifts_count": data.starGiftsCount
        ])
        if case let .known(linked) = data.linkedDiscussionPeerId, let linked {
            result["linked_chat_id"] = self.raw(linked)
        }
        if let reference = data.migrationReference {
            result["migrated_from_chat_id"] = self.raw(reference.maxMessageId.peerId)
            result["migrated_from_max_id"] = reference.maxMessageId.id
        }
        if let location = data.peerGeoLocation {
            result["location"] = self.object("channelLocation", [
                "geo_point": self.object("geoPoint", ["long": location.longitude, "lat": location.latitude, "access_hash": "0"]), "address": location.address
            ])
        }
        return result
    }
}
