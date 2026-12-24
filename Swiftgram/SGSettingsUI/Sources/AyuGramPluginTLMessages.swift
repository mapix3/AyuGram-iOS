import Foundation
import Postbox
import TelegramCore

extension AyuGramPluginTL {
    func messageId(_ id: MessageId) -> Int32 {
        return ayuGramMessageId(id)
    }

    func entities(_ values: [MessageTextEntity]) -> [Object] {
        return values.compactMap { entity in
            let offset = entity.range.lowerBound
            let length = entity.range.upperBound - entity.range.lowerBound
            func make(_ name: String, _ key: String? = nil, _ value: Any? = nil) -> Object {
                var result = self.object(name, ["offset": offset, "length": length])
                if let key {
                    result[key] = value
                }
                return result
            }
            switch entity.type {
            case .Unknown, .Custom:
                return make("messageEntityUnknown")
            case .Mention:
                return make("messageEntityMention")
            case .Hashtag:
                return make("messageEntityHashtag")
            case .BotCommand:
                return make("messageEntityBotCommand")
            case .Url:
                return make("messageEntityUrl")
            case .Email:
                return make("messageEntityEmail")
            case .Bold:
                return make("messageEntityBold")
            case .Italic:
                return make("messageEntityItalic")
            case .Code:
                return make("messageEntityCode")
            case let .Pre(language):
                return make("messageEntityPre", "language", language ?? "")
            case let .TextUrl(url):
                return make("messageEntityTextUrl", "url", url)
            case let .TextMention(peerId):
                return make("messageEntityMentionName", "user_id", self.raw(peerId))
            case .PhoneNumber:
                return make("messageEntityPhone")
            case .Strikethrough:
                return make("messageEntityStrike")
            case let .BlockQuote(isCollapsed):
                return make("messageEntityBlockquote", "collapsed", self.flag(isCollapsed))
            case .Underline:
                return make("messageEntityUnderline")
            case .BankCard:
                return make("messageEntityBankCard")
            case .TonAddress:
                return make("messageEntityTonAddress")
            case .Spoiler:
                return make("messageEntitySpoiler")
            case let .CustomEmoji(_, fileId):
                return make("messageEntityCustomEmoji", "document_id", self.long(fileId))
            case let .FormattedDate(_, date):
                return make("messageEntityFormattedDate", "date", date)
            }
        }
    }

    private func isPost(_ message: Message) -> Bool {
        guard let channel = message.peers[message.id.peerId] as? TelegramChannel, case .broadcast = channel.info else {
            return false
        }
        return true
    }

    private func header(_ message: Message) -> [String: Any] {
        let isPost = self.isPost(message)
        var result: [String: Any] = [
            "id": self.messageId(message.id),
            "peer_id": self.peer(message.id.peerId),
            "date": message.timestamp
        ]
        result["out"] = self.flag(message.id.peerId == self.accountPeerId || !message.flags.contains(.Incoming))
        result["post"] = self.flag(isPost)
        if let author = message.author, !isPost || author.id != message.id.peerId {
            result["from_id"] = self.peer(author.id)
        }
        var replyTopId: Int32?
        if let threadId = message.threadId, message.id.peerId.namespace == Namespaces.Peer.CloudChannel {
            replyTopId = Int32(clamping: threadId)
        }
        for attribute in message.attributes {
            switch attribute {
            case let value as ConsumableContentMessageAttribute:
                result["media_unread"] = self.flag(!value.consumed)
            case let value as ConsumablePersonalMentionMessageAttribute:
                result["mentioned"] = true
                if !value.consumed {
                    result["media_unread"] = true
                }
            case let value as NotificationInfoMessageAttribute:
                result["silent"] = self.flag(value.flags.contains(.muted))
            case let value as AutoremoveTimeoutMessageAttribute:
                result["ttl_period"] = value.timeout
            case let value as ReplyMessageAttribute:
                var reply = self.object("messageReplyHeader", ["reply_to_msg_id": self.messageId(value.messageId)])
                if value.messageId.peerId != message.id.peerId {
                    reply["reply_to_peer_id"] = self.peer(value.messageId.peerId)
                }
                if let top = value.threadMessageId?.id ?? replyTopId {
                    reply["reply_to_top_id"] = top
                }
                reply["forum_topic"] = self.flag(message.flags.contains(.IsForumTopic) || (message.peers[message.id.peerId] as? TelegramChannel)?.flags.contains(.isForum) ?? false)
                self.quote(value.quote, value.isQuote, into: &reply)
                result["reply_to"] = reply
            case let value as QuotedReplyMessageAttribute:
                var reply = self.object("messageReplyHeader")
                if let peerId = value.peerId {
                    reply["reply_to_peer_id"] = self.peer(peerId)
                }
                reply["reply_from"] = self.object("messageFwdHeader", ["from_id": value.peerId.flatMap(self.peer), "from_name": value.authorName, "date": message.timestamp])
                self.quote(value.quote, value.isQuote, into: &reply)
                result["reply_to"] = reply
            case let value as ReplyStoryAttribute:
                result["reply_to"] = self.object("messageReplyStoryHeader", ["peer": self.peer(value.storyId.peerId), "story_id": value.storyId.id])
            case let value as ReactionsMessageAttribute:
                result["reactions"] = self.reactions(value)
            default:
                break
            }
        }
        if result["reply_to"] == nil, let replyTopId, (message.peers[message.id.peerId] as? TelegramChannel)?.flags.contains(.isForum) ?? false, replyTopId != 1 {
            result["reply_to"] = self.object("messageReplyHeader", ["forum_topic": true, "reply_to_msg_id": replyTopId])
        }
        return result
    }

    private func quote(_ quote: EngineMessageReplyQuote?, _ isQuote: Bool, into reply: inout Object) {
        guard let quote else {
            return
        }
        reply["quote"] = self.flag(isQuote)
        reply["quote_text"] = quote.text
        reply["quote_entities"] = self.filled(self.entities(quote.entities))
        reply["quote_offset"] = quote.offset
    }

    private func reaction(_ value: MessageReaction.Reaction) -> Object {
        switch value {
        case let .builtin(emoji):
            return self.object("reactionEmoji", ["emoticon": emoji])
        case let .custom(fileId):
            return self.object("reactionCustomEmoji", ["document_id": self.long(fileId)])
        case .stars:
            return self.object("reactionPaid")
        }
    }

    private func reactions(_ value: ReactionsMessageAttribute) -> Object? {
        guard !value.reactions.isEmpty else {
            return nil
        }
        return self.object("messageReactions", [
            "can_see_list": self.flag(value.canViewList),
            "reactions_as_tags": self.flag(value.isTags),
            "results": value.reactions.map({ item in
                return self.object("reactionCount", [
                    "flags": item.chosenOrder == nil ? 0 : 1,
                    "chosen_order": item.chosenOrder,
                    "reaction": self.reaction(item.value),
                    "count": item.count
                ])
            })
        ])
    }

    private func forward(_ message: Message, _ info: MessageForwardInfo) -> Object {
        var result = self.object("messageFwdHeader", [
            "imported": self.flag(info.flags.contains(.isImported)),
            "date": info.date,
            "post_author": info.authorSignature,
            "psa_type": info.psaType
        ])
        if let source = info.source ?? info.author {
            result["from_id"] = self.peer(source.id)
            if source is TelegramChannel {
                result["channel_post"] = info.sourceMessageId?.id
            }
        } else {
            result["from_name"] = info.authorSignature ?? ""
            result["post_author"] = nil
        }
        for attribute in message.attributes {
            if let attribute = attribute as? SourceReferenceMessageAttribute {
                result["saved_from_peer"] = self.peer(attribute.messageId.peerId)
                result["saved_from_msg_id"] = self.messageId(attribute.messageId)
            }
        }
        return result
    }

    func message(_ message: Message) -> Object {
        AyuGramPluginLocalMessages.shared.note(message)
        var result = self.header(message)
        if let media = message.media.first(where: { $0 is TelegramMediaAction }) as? TelegramMediaAction {
            result["_"] = "messageService"
            result["action"] = self.action(message, media.action)
            return result
        }
        result["_"] = "message"
        result["message"] = message.text
        result["pinned"] = self.flag(message.tags.contains(.pinned))
        result["noforwards"] = self.flag(message.flags.contains(.CopyProtected))
        result["from_scheduled"] = self.flag(message.flags.contains(.WasScheduled) || message.id.namespace == Namespaces.Message.ScheduledCloud)
        result["grouped_id"] = self.long(message.groupingKey)
        if let info = message.forwardInfo {
            result["fwd_from"] = self.forward(message, info)
        }
        var hasSpoiler = false
        for attribute in message.attributes {
            switch attribute {
            case let value as TextEntitiesMessageAttribute:
                result["entities"] = self.filled(self.entities(value.entities))
            case let value as EditedMessageAttribute:
                result["edit_date"] = value.date
                result["edit_hide"] = self.flag(value.isHidden)
            case let value as ViewCountMessageAttribute:
                result["views"] = value.count
                result["forwards"] = result["forwards"] ?? 0
            case let value as ForwardCountMessageAttribute:
                result["forwards"] = value.count
                result["views"] = result["views"] ?? 0
            case let value as AuthorSignatureMessageAttribute:
                result["post_author"] = value.signature
            case let value as InlineBotMessageAttribute:
                result["via_bot_id"] = value.peerId.flatMap(self.raw)
            case let value as ReplyThreadMessageAttribute:
                result["replies"] = self.object("messageReplies", [
                    "comments": self.flag(value.commentsPeerId != nil),
                    "replies": value.count,
                    "replies_pts": 0,
                    "recent_repliers": self.filled(value.latestUsers.map(self.peer)),
                    "channel_id": value.commentsPeerId.flatMap(self.raw),
                    "max_id": value.maxMessageId,
                    "read_max_id": value.maxReadMessageId
                ])
            case let value as RestrictedContentMessageAttribute:
                result["restriction_reason"] = self.reasons(value.rules)
            case let value as EffectMessageAttribute:
                result["effect"] = self.long(value.id)
            case is InvertMediaMessageAttribute:
                result["invert_media"] = true
            case is MediaSpoilerMessageAttribute:
                hasSpoiler = true
            case let value as ReplyMarkupMessageAttribute:
                result["reply_markup"] = self.markup(value)
            default:
                break
            }
        }
        if let media = message.media.compactMap({ self.media($0, message: message, spoiler: hasSpoiler) }).first {
            result["media"] = media
        }
        return result
    }

    private func markup(_ value: ReplyMarkupMessageAttribute) -> Object? {
        if value.flags.contains(.inline) {
            return self.object("replyInlineMarkup", ["rows": value.rows.map({ row in
                return self.object("keyboardInlineButtonRow", ["buttons": row.buttons.map({ button in
                    return self.object("keyboardInlineButton", ["style": self.style(button.style), "text": button.title, "type": self.inline(button.action)])
                })])
            })])
        }
        guard !value.rows.isEmpty else {
            return nil
        }
        return self.object("replyKeyboardMarkup", [
            "resize": self.flag(value.flags.contains(.fit)),
            "single_use": self.flag(value.flags.contains(.once)),
            "selective": self.flag(value.flags.contains(.personal)),
            "persistent": self.flag(value.flags.contains(.persistent)),
            "rows": value.rows.map({ row in
                return self.object("keyboardButtonRow", ["buttons": row.buttons.map({ button in
                    return self.object("keyboardButton", ["style": self.style(button.style), "text": button.title, "type": self.keyboard(button.action)])
                })])
            }),
            "placeholder": value.placeholder
        ])
    }

    private func style(_ value: ReplyMarkupButton.Style?) -> Object? {
        guard let value else {
            return nil
        }
        return self.object("keyboardButtonStyle", [
            "bg_primary": self.flag(value.color == .primary),
            "bg_danger": self.flag(value.color == .danger),
            "bg_success": self.flag(value.color == .success),
            "icon": self.long(value.iconFileId)
        ])
    }

    private func inline(_ action: ReplyMarkupButtonAction) -> Object {
        switch action {
        case let .url(url):
            return self.object("inlineButtonTypeUrl", ["url": url])
        case let .callback(requiresPassword, data):
            return self.object("inlineButtonTypeCallback", ["requires_password": self.flag(requiresPassword), "data": self.bytes(data.makeData())])
        case let .switchInline(samePeer, query, _):
            return self.object("inlineButtonTypeSwitchInline", ["same_peer": self.flag(samePeer), "query": query])
        case .openWebApp:
            return self.object("inlineButtonTypeGame")
        case .payment:
            return self.object("inlineButtonTypeBuy")
        case let .urlAuth(url, buttonId):
            return self.object("inlineButtonTypeUrlAuth", ["url": url, "button_id": buttonId])
        case let .openUserProfile(peerId):
            return self.object("inlineButtonTypeUserProfile", ["user_id": self.raw(peerId)])
        case let .openWebView(url, _):
            return self.object("inlineButtonTypeWebView", ["url": url])
        case let .copyText(payload):
            return self.object("inlineButtonTypeCopy", ["copy_text": payload])
        case .text, .requestPhone, .requestMap, .setupPoll, .requestPeer, .disabled:
            return self.object("inlineButtonTypeDisabled")
        }
    }

    private func keyboard(_ action: ReplyMarkupButtonAction) -> Object {
        switch action {
        case .requestPhone:
            return self.object("buttonTypeRequestPhone")
        case .requestMap:
            return self.object("buttonTypeRequestGeoLocation")
        case let .setupPoll(isQuiz):
            return self.object("buttonTypeRequestPoll", ["quiz": isQuiz])
        case let .openWebView(url, _):
            return self.object("buttonTypeSimpleWebView", ["url": url])
        default:
            return self.object("buttonTypeDefault")
        }
    }

    private func call(_ id: Int64, _ accessHash: Int64) -> Object {
        return self.object("inputGroupCall", ["id": self.long(id), "access_hash": self.long(accessHash)])
    }

    private func action(_ message: Message, _ value: TelegramMediaActionType) -> Object {
        switch value {
        case let .groupCreated(title):
            if message.id.peerId.namespace == Namespaces.Peer.CloudChannel {
                return self.object("messageActionChannelCreate", ["title": title])
            }
            return self.object("messageActionChatCreate", ["title": title, "users": [String]()])
        case let .addedMembers(peerIds):
            return self.object("messageActionChatAddUser", ["users": peerIds.map(self.raw)])
        case let .removedMembers(peerIds):
            return self.object("messageActionChatDeleteUser", ["user_id": peerIds.first.map(self.raw) ?? "0"])
        case let .photoUpdated(image):
            if let photo = image.flatMap({ self.photo($0) }) {
                return self.object("messageActionChatEditPhoto", ["photo": photo])
            }
            return self.object("messageActionChatDeletePhoto")
        case let .titleUpdated(title):
            return self.object("messageActionChatEditTitle", ["title": title])
        case .pinnedMessageUpdated:
            return self.object("messageActionPinMessage")
        case let .joinedByLink(inviter):
            return self.object("messageActionChatJoinedByLink", ["inviter_id": self.raw(inviter)])
        case .joinedByRequest:
            return self.object("messageActionChatJoinedByRequest")
        case let .channelMigratedFromGroup(title, groupId):
            return self.object("messageActionChannelMigrateFrom", ["title": title, "chat_id": self.raw(groupId)])
        case let .groupMigratedToChannel(channelId):
            return self.object("messageActionChatMigrateTo", ["channel_id": self.raw(channelId)])
        case .historyCleared:
            return self.object("messageActionHistoryClear")
        case .historyScreenshot:
            return self.object("messageActionScreenshotTaken")
        case let .messageAutoremoveTimeoutUpdated(period, source):
            return self.object("messageActionSetMessagesTTL", ["period": period, "auto_setting_from": source.flatMap(self.raw)])
        case let .gameScore(gameId, score):
            return self.object("messageActionGameScore", ["game_id": self.long(gameId), "score": score])
        case let .phoneCall(callId, reason, duration, isVideo):
            return self.object("messageActionPhoneCall", ["video": self.flag(isVideo), "call_id": self.long(callId), "reason": reason.flatMap(self.discarded), "duration": duration])
        case let .paymentSent(currency, totalAmount, invoiceSlug, isRecurringInit, isRecurringUsed):
            return self.object("messageActionPaymentSent", [
                "recurring_init": self.flag(isRecurringInit), "recurring_used": self.flag(isRecurringUsed), "currency": currency,
                "total_amount": self.long(totalAmount), "invoice_slug": invoiceSlug
            ])
        case let .customText(text, _, _):
            return self.object("messageActionCustomAction", ["message": text])
        case let .botDomainAccessGranted(domain):
            return self.object("messageActionBotAllowed", ["domain": domain])
        case .botAppAccessGranted:
            return self.object("messageActionBotAllowed", ["from_request": true])
        case .attachMenuBotAllowed:
            return self.object("messageActionBotAllowed", ["attach_menu": true])
        case .peerJoined:
            return self.object("messageActionContactSignUp")
        case let .geoProximityReached(from, to, distance):
            return self.object("messageActionGeoProximityReached", ["from_id": self.peer(from), "to_id": self.peer(to), "distance": distance])
        case let .groupPhoneCall(callId, accessHash, scheduleDate, duration):
            if let scheduleDate {
                return self.object("messageActionGroupCallScheduled", ["call": self.call(callId, accessHash), "schedule_date": scheduleDate])
            }
            return self.object("messageActionGroupCall", ["call": self.call(callId, accessHash), "duration": duration])
        case let .inviteToGroupPhoneCall(callId, accessHash, peerIds):
            return self.object("messageActionInviteToGroupCall", ["call": self.call(callId, accessHash), "users": peerIds.map(self.raw)])
        case let .webViewData(text):
            return self.object("messageActionWebViewDataSent", ["text": text])
        case let .giftPremium(currency, amount, days, cryptoCurrency, cryptoAmount, text, entities):
            return self.object("messageActionGiftPremium", [
                "currency": currency, "amount": self.long(amount), "days": days, "crypto_currency": cryptoCurrency,
                "crypto_amount": self.long(cryptoAmount), "message": self.text(text, entities)
            ])
        case let .giftStars(currency, amount, count, cryptoCurrency, cryptoAmount, transactionId):
            return self.object("messageActionGiftStars", [
                "currency": currency, "amount": self.long(amount), "stars": self.long(count), "crypto_currency": cryptoCurrency,
                "crypto_amount": self.long(cryptoAmount), "transaction_id": transactionId
            ])
        case let .giftCode(slug, fromGiveaway, isUnclaimed, boostPeerId, months, currency, amount, cryptoCurrency, cryptoAmount, text, entities):
            return self.object("messageActionGiftCode", [
                "via_giveaway": self.flag(fromGiveaway), "unclaimed": self.flag(isUnclaimed), "boost_peer": boostPeerId.flatMap(self.peer),
                "days": months * 30, "slug": slug, "currency": currency, "amount": self.long(amount), "crypto_currency": cryptoCurrency,
                "crypto_amount": self.long(cryptoAmount), "message": self.text(text, entities)
            ])
        case let .giveawayLaunched(stars):
            return self.object("messageActionGiveawayLaunch", ["stars": self.long(stars)])
        case let .giveawayResults(winners, unclaimed, stars):
            return self.object("messageActionGiveawayResults", ["stars": self.flag(stars), "winners_count": winners, "unclaimed_count": unclaimed])
        case let .boostsApplied(boosts):
            return self.object("messageActionBoostApply", ["boosts": boosts])
        case let .topicCreated(title, iconColor, iconFileId):
            return self.object("messageActionTopicCreate", ["title": title, "icon_color": iconColor, "icon_emoji_id": self.long(iconFileId)])
        case let .topicEdited(components):
            var result = self.object("messageActionTopicEdit")
            for component in components {
                switch component {
                case let .title(title):
                    result["title"] = title
                case let .iconFileId(fileId):
                    result["icon_emoji_id"] = self.long(fileId ?? 0)
                case let .isClosed(isClosed):
                    result["closed"] = isClosed
                case let .isHidden(isHidden):
                    result["hidden"] = isHidden
                }
            }
            return result
        case let .suggestedProfilePhoto(image):
            if let photo = image.flatMap({ self.photo($0) }) {
                return self.object("messageActionSuggestProfilePhoto", ["photo": photo])
            }
            return self.object("messageActionEmpty")
        case let .requestedPeer(buttonId, peerIds):
            return self.object("messageActionRequestedPeer", ["button_id": buttonId, "peers": peerIds.map(self.peer)])
        case let .paidMessagesRefunded(count, stars):
            return self.object("messageActionPaidMessagesRefunded", ["count": count, "stars": self.long(stars)])
        case let .paidMessagesPriceEdited(stars, broadcastMessagesAllowed):
            return self.object("messageActionPaidMessagesPrice", ["broadcast_messages_allowed": self.flag(broadcastMessagesAllowed), "stars": self.long(stars)])
        case let .todoCompletions(completed, incompleted):
            return self.object("messageActionTodoCompletions", ["completed": completed, "incompleted": incompleted])
        case let .copyProtectionToggle(previousValue, newValue):
            return self.object("messageActionNoForwardsToggle", ["prev_value": previousValue, "new_value": newValue])
        case let .copyProtectionRequest(hasExpired, previousValue, newValue):
            return self.object("messageActionNoForwardsRequest", ["expired": self.flag(hasExpired), "prev_value": previousValue, "new_value": newValue])
        case let .botInvite(inviterId):
            return self.object("messageActionBotInvite", ["inviter_id": self.raw(inviterId)])
        case let .managedBotCreated(botId):
            return self.object("messageActionManagedBotCreated", ["bot_id": self.raw(botId)])
        case let .communityChanged(communityId):
            return self.object("messageActionChangeCommunity", ["community_id": communityId.flatMap(self.raw)])
        case let .joinedViaCommunity(communityId):
            return self.object("messageActionChatJoinedViaCommunity", ["community_id": self.raw(communityId)])
        case .noPaidMessagesTokenUsed:
            return self.object("messageActionNoPaidMessagesTokenUsed")
        default:
            return self.object("messageActionEmpty")
        }
    }

    private func discarded(_ reason: PhoneCallDiscardReason) -> Object {
        switch reason {
        case .missed:
            return self.object("phoneCallDiscardReasonMissed")
        case .disconnect:
            return self.object("phoneCallDiscardReasonDisconnect")
        case .hangup:
            return self.object("phoneCallDiscardReasonHangup")
        case .busy:
            return self.object("phoneCallDiscardReasonBusy")
        }
    }

    private func text(_ text: String?, _ entities: [MessageTextEntity]?) -> Object? {
        guard let text else {
            return nil
        }
        return self.object("textWithEntities", ["text": text, "entities": self.entities(entities ?? [])])
    }
}
