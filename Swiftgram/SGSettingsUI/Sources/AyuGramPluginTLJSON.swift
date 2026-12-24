import Foundation
import Postbox
import TelegramCore

struct AyuGramPluginTL {
    typealias Object = [String: Any]

    let accountPeerId: PeerId
    let transaction: Transaction?

    init(accountPeerId: PeerId, transaction: Transaction?) {
        self.accountPeerId = accountPeerId
        self.transaction = transaction
    }

    static func object(_ name: String, _ fields: KeyValuePairs<String, Any?> = [:]) -> Object {
        var result: Object = ["_": name]
        for (key, value) in fields {
            if let value {
                result[key] = value
            }
        }
        return result
    }

    func object(_ name: String, _ fields: KeyValuePairs<String, Any?> = [:]) -> Object {
        return AyuGramPluginTL.object(name, fields)
    }

    func flag(_ value: Bool) -> Bool? {
        return value ? true : nil
    }

    func long(_ value: Int64?) -> String? {
        return value.flatMap(String.init)
    }

    func bytes(_ value: Data?) -> String? {
        return value?.base64EncodedString()
    }

    func raw(_ id: PeerId) -> String {
        return String(id.id._internalGetInt64Value())
    }

    func filled(_ value: String?) -> String? {
        guard let value, !value.isEmpty else {
            return nil
        }
        return value
    }

    func filled(_ value: [Object]) -> [Object]? {
        return value.isEmpty ? nil : value
    }

    private static let adminRights: [(Int32, String)] = [
        (0, "change_info"), (1, "post_messages"), (2, "edit_messages"), (3, "delete_messages"), (4, "ban_users"), (5, "invite_users"),
        (7, "pin_messages"), (9, "add_admins"), (10, "anonymous"), (11, "manage_call"), (12, "other"), (13, "manage_topics"),
        (14, "post_stories"), (15, "edit_stories"), (16, "delete_stories"), (17, "manage_direct_messages"), (18, "manage_ranks"),
        (19, "manage_linked_peers"), (20, "manage_welcome_messages")
    ]

    private static let bannedRights: [(Int32, String)] = [
        (0, "view_messages"), (1, "send_messages"), (2, "send_media"), (3, "send_stickers"), (4, "send_gifs"), (5, "send_games"),
        (6, "send_inline"), (7, "embed_links"), (8, "send_polls"), (10, "change_info"), (15, "invite_users"), (17, "pin_messages"),
        (18, "manage_topics"), (19, "send_photos"), (20, "send_videos"), (21, "send_roundvideos"), (22, "send_audios"),
        (23, "send_voices"), (24, "send_docs"), (25, "send_plain"), (26, "edit_rank"), (27, "send_reactions"), (28, "manage_linked_peers")
    ]

    private func rights(_ name: String, _ value: Int32, _ table: [(Int32, String)]) -> Object {
        var result = self.object(name)
        for (bit, field) in table where value & (1 << bit) != 0 {
            result[field] = true
        }
        return result
    }

    func admin(_ value: TelegramChatAdminRights) -> Object {
        return self.rights("chatAdminRights", value.rights.rawValue, AyuGramPluginTL.adminRights)
    }

    private func banned(_ value: TelegramChatBannedRights) -> Object {
        var result = self.rights("chatBannedRights", value.flags.rawValue, AyuGramPluginTL.bannedRights)
        result["until_date"] = value.untilDate
        return result
    }

    func peer(_ id: PeerId) -> Object {
        switch id.namespace {
        case Namespaces.Peer.CloudGroup:
            return self.object("peerChat", ["chat_id": self.raw(id)])
        case Namespaces.Peer.CloudChannel:
            return self.object("peerChannel", ["channel_id": self.raw(id)])
        case Namespaces.Peer.SecretChat:
            let owner = (self.transaction?.getPeer(id) as? TelegramSecretChat)?.regularPeerId ?? id
            return self.object("peerUser", ["user_id": self.raw(owner)])
        default:
            return self.object("peerUser", ["user_id": self.raw(id)])
        }
    }

    func entity(_ peer: Peer) -> Object? {
        switch peer {
        case let user as TelegramUser:
            return self.user(user)
        case let group as TelegramGroup:
            return self.group(group)
        case let channel as TelegramChannel:
            return self.channel(channel)
        case let secret as TelegramSecretChat:
            return self.transaction?.getPeer(secret.regularPeerId).flatMap(self.entity)
        default:
            return nil
        }
    }

    private func status(_ id: PeerId) -> Object? {
        guard let presence = self.transaction?.getPeerPresence(peerId: id) as? TelegramUserPresence else {
            return nil
        }
        switch presence.status {
        case .none:
            return nil
        case let .present(until):
            let now = Int32(Date().timeIntervalSince1970)
            if until > now {
                return self.object("userStatusOnline", ["expires": until])
            }
            return self.object("userStatusOffline", ["was_online": until])
        case let .recently(isHidden):
            return self.object("userStatusRecently", ["by_me": self.flag(isHidden)])
        case let .lastWeek(isHidden):
            return self.object("userStatusLastWeek", ["by_me": self.flag(isHidden)])
        case let .lastMonth(isHidden):
            return self.object("userStatusLastMonth", ["by_me": self.flag(isHidden)])
        }
    }

    private func avatar(_ name: String, _ representations: [TelegramMediaImageRepresentation]) -> Object? {
        guard let first = representations.first, let resource = first.resource as? CloudPeerPhotoSizeMediaResource else {
            return nil
        }
        return self.object(name, [
            "has_video": self.flag(representations.contains(where: { $0.hasVideo })),
            "personal": name == "userProfilePhoto" ? self.flag(first.isPersonal) : nil,
            "photo_id": self.long(resource.photoId ?? 0),
            "stripped_thumb": self.bytes(first.immediateThumbnailData),
            "dc_id": resource.datacenterId
        ])
    }

    private func names(_ usernames: [TelegramPeerUsername]) -> [Object]? {
        return self.filled(usernames.map({ item in
            return self.object("username", [
                "editable": self.flag(item.flags.contains(.isEditable)),
                "active": self.flag(item.flags.contains(.isActive)),
                "username": item.username
            ])
        }))
    }

    private func restrictions(_ info: PeerAccessRestrictionInfo?) -> [Object]? {
        return self.reasons(info?.rules ?? [])
    }

    func reasons(_ rules: [RestrictionRule]) -> [Object]? {
        return self.filled(rules.map({ rule in
            return self.object("restrictionReason", ["platform": rule.platform, "reason": rule.reason, "text": rule.text])
        }))
    }

    private func color(_ color: Int32?, _ emoji: Int64?) -> Object? {
        guard color != nil || emoji != nil else {
            return nil
        }
        return self.object("peerColor", ["color": color, "background_emoji_id": self.long(emoji)])
    }

    private func color(_ color: PeerColor?, _ emoji: Int64?) -> Object? {
        switch color {
        case let .preset(value):
            return self.color(value.rawValue, emoji)
        default:
            return self.color(nil as Int32?, emoji)
        }
    }

    private func emoji(_ status: PeerEmojiStatus?) -> Object? {
        guard let status else {
            return nil
        }
        return self.object("emojiStatus", ["document_id": self.long(status.fileId), "until": status.expirationDate])
    }

    private func user(_ user: TelegramUser) -> Object {
        let isDeleted = user.firstName == nil && user.lastName == nil && user.phone == nil
        let info = user.botInfo
        var result = self.object("user", [
            "self": self.flag(user.id == self.accountPeerId),
            "contact": self.flag(self.transaction?.isPeerContact(peerId: user.id) ?? false),
            "mutual_contact": self.flag(user.flags.contains(.mutualContact)),
            "deleted": self.flag(isDeleted),
            "verified": self.flag(user.flags.contains(.isVerified)),
            "restricted": self.flag(!(user.restrictionInfo?.rules.isEmpty ?? true)),
            "support": self.flag(user.flags.contains(.isSupport)),
            "scam": self.flag(user.flags.contains(.isScam)),
            "fake": self.flag(user.flags.contains(.isFake)),
            "premium": self.flag(user.flags.contains(.isPremium)),
            "close_friend": self.flag(user.flags.contains(.isCloseFriend)),
            "stories_hidden": self.flag(user.storiesHidden ?? false),
            "contact_require_premium": self.flag(user.flags.contains(.requirePremium)),
            "id": self.raw(user.id),
            "access_hash": self.long(user.accessHash?.value)
        ])
        result["first_name"] = user.firstName
        result["last_name"] = user.lastName
        result["username"] = user.username
        result["phone"] = user.phone
        result["photo"] = self.avatar("userProfilePhoto", user.photo)
        result["status"] = info == nil ? self.status(user.id) : nil
        result["restriction_reason"] = self.restrictions(user.restrictionInfo)
        result["emoji_status"] = self.emoji(user.emojiStatus)
        result["usernames"] = self.names(user.usernames)
        result["color"] = self.color(user.nameColor, user.backgroundEmojiId)
        result["profile_color"] = self.color(user.profileColor?.rawValue, user.profileBackgroundEmojiId)
        result["bot_verification_icon"] = self.long(user.verificationIconFileId)
        if let info {
            result["bot"] = true
            result["bot_info_version"] = 1
            result["bot_chat_history"] = self.flag(info.flags.contains(.hasAccessToChatHistory))
            result["bot_nochats"] = self.flag(!info.flags.contains(.worksWithGroups))
            result["bot_inline_geo"] = self.flag(info.flags.contains(.requiresGeolocationForInlineRequests))
            result["bot_attach_menu"] = self.flag(info.flags.contains(.canBeAddedToAttachMenu))
            result["bot_can_edit"] = self.flag(info.flags.contains(.canEdit))
            result["bot_business"] = self.flag(info.flags.contains(.isBusiness))
            result["bot_has_main_app"] = self.flag(info.flags.contains(.hasWebApp))
            result["bot_inline_placeholder"] = info.inlinePlaceholder
            result["bot_active_users"] = user.subscriberCount
        }
        return result
    }

    private func group(_ group: TelegramGroup) -> Object {
        var isCreator = false
        var rights: Object?
        switch group.role {
        case .creator:
            isCreator = true
        case let .admin(value, _):
            rights = self.admin(value)
        case .member:
            break
        }
        return self.object("chat", [
            "creator": self.flag(isCreator),
            "left": self.flag(group.membership != .Member),
            "deactivated": self.flag(group.flags.contains(.deactivated)),
            "call_active": self.flag(group.flags.contains(.hasVoiceChat)),
            "call_not_empty": self.flag(group.flags.contains(.hasActiveVoiceChat)),
            "noforwards": self.flag(group.flags.contains(.copyProtectionEnabled)),
            "id": self.raw(group.id),
            "title": group.title,
            "photo": self.avatar("chatPhoto", group.photo) ?? self.object("chatPhotoEmpty"),
            "participants_count": group.participantCount,
            "date": group.creationDate,
            "version": group.version,
            "migrated_to": group.migrationReference.flatMap({ self.object("inputChannel", ["channel_id": self.raw($0.peerId), "access_hash": self.long($0.accessHash)]) }),
            "admin_rights": rights,
            "default_banned_rights": group.defaultBannedRights.flatMap(self.banned)
        ])
    }

    private func channel(_ channel: TelegramChannel) -> Object {
        var result = self.object("channel", [
            "creator": self.flag(channel.flags.contains(.isCreator)),
            "left": self.flag(channel.participationStatus != .member),
            "verified": self.flag(channel.flags.contains(.isVerified)),
            "restricted": self.flag(!(channel.restrictionInfo?.rules.isEmpty ?? true)),
            "scam": self.flag(channel.flags.contains(.isScam)),
            "has_geo": self.flag(channel.flags.contains(.hasGeo)),
            "call_active": self.flag(channel.flags.contains(.hasVoiceChat)),
            "call_not_empty": self.flag(channel.flags.contains(.hasActiveVoiceChat)),
            "fake": self.flag(channel.flags.contains(.isFake)),
            "gigagroup": self.flag(channel.flags.contains(.isGigagroup)),
            "noforwards": self.flag(channel.flags.contains(.copyProtectionEnabled)),
            "join_to_send": self.flag(channel.flags.contains(.joinToSend)),
            "join_request": self.flag(channel.flags.contains(.requestToJoin)),
            "forum": self.flag(channel.flags.contains(.isForum)),
            "monoforum": self.flag(channel.flags.contains(.isMonoforum)),
            "stories_hidden": self.flag(channel.storiesHidden ?? false),
            "id": self.raw(channel.id),
            "access_hash": self.long(channel.accessHash?.value),
            "title": channel.title,
            "username": channel.username,
            "photo": self.avatar("chatPhoto", channel.photo) ?? self.object("chatPhotoEmpty"),
            "date": channel.creationDate
        ])
        switch channel.info {
        case let .broadcast(info):
            result["broadcast"] = true
            result["signatures"] = self.flag(info.flags.contains(.messagesShouldHaveSignatures))
            result["signature_profiles"] = self.flag(info.flags.contains(.messagesShouldHaveProfiles))
            result["has_link"] = self.flag(info.flags.contains(.hasDiscussionGroup))
        case let .group(info):
            result["megagroup"] = true
            result["slowmode_enabled"] = self.flag(info.flags.contains(.slowModeEnabled))
        }
        result["restriction_reason"] = self.restrictions(channel.restrictionInfo)
        result["admin_rights"] = channel.adminRights.flatMap(self.admin)
        result["banned_rights"] = channel.bannedRights.flatMap(self.banned)
        result["default_banned_rights"] = channel.defaultBannedRights.flatMap(self.banned)
        result["usernames"] = self.names(channel.usernames)
        result["color"] = self.color(channel.nameColor, channel.backgroundEmojiId)
        result["profile_color"] = self.color(channel.profileColor?.rawValue, channel.profileBackgroundEmojiId)
        result["emoji_status"] = self.emoji(channel.emojiStatus)
        result["level"] = channel.approximateBoostLevel
        result["subscription_until_date"] = channel.subscriptionUntilDate
        result["bot_verification_icon"] = self.long(channel.verificationIconFileId)
        result["linked_monoforum_id"] = channel.linkedMonoforumId.flatMap(self.raw)
        if let count = (self.transaction?.getPeerCachedData(peerId: channel.id) as? CachedChannelData)?.participantsSummary.memberCount {
            result["participants_count"] = count
        }
        return result
    }
}
