import Foundation
import Postbox
import SwiftSignalKit
import SGSimpleSettings

public func ayuGramPluginTextEntities(_ entities: [AyuGramPluginEntity], text: String) -> [MessageTextEntity] {
    let limit = (text as NSString).length
    var result: [MessageTextEntity] = []
    for entity in entities {
        let lower = entity.offset
        let upper = min(limit, entity.offset + entity.length)
        guard lower >= 0, lower < upper else {
            continue
        }
        let type: MessageTextEntityType
        switch entity.kind {
        case "bold":
            type = .Bold
        case "italic":
            type = .Italic
        case "underline":
            type = .Underline
        case "strikethrough", "strike":
            type = .Strikethrough
        case "code":
            type = .Code
        case "pre":
            type = .Pre(language: entity.language)
        case "text_link", "texturl", "text_url":
            guard let url = entity.url, !url.isEmpty else {
                continue
            }
            type = .TextUrl(url: url)
        case "spoiler":
            type = .Spoiler
        case "blockquote", "quote":
            type = .BlockQuote(isCollapsed: false)
        case "expandable_blockquote":
            type = .BlockQuote(isCollapsed: true)
        case "custom_emoji":
            guard let fileId = entity.documentId else {
                continue
            }
            type = .CustomEmoji(stickerPack: nil, fileId: fileId)
        case "mention_name", "text_mention":
            guard let userId = entity.userId else {
                continue
            }
            type = .TextMention(peerId: PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(userId)))
        case "url":
            type = .Url
        case "mention":
            type = .Mention
        case "hashtag":
            type = .Hashtag
        case "email":
            type = .Email
        case "phone":
            type = .PhoneNumber
        case "bot_command":
            type = .BotCommand
        case "cashtag":
            type = .Hashtag
        case "bank_card":
            type = .BankCard
        default:
            continue
        }
        result.append(MessageTextEntity(range: lower ..< upper, type: type))
    }
    return result
}

public func ayuGramPluginEntities(_ entities: [MessageTextEntity]) -> [AyuGramPluginEntity] {
    var result: [AyuGramPluginEntity] = []
    for entity in entities {
        var value = AyuGramPluginEntity(kind: "", offset: entity.range.lowerBound, length: entity.range.upperBound - entity.range.lowerBound)
        switch entity.type {
        case .Bold:
            value.kind = "bold"
        case .Italic:
            value.kind = "italic"
        case .Underline:
            value.kind = "underline"
        case .Strikethrough:
            value.kind = "strikethrough"
        case .Code:
            value.kind = "code"
        case let .Pre(language):
            value.kind = "pre"
            value.language = language
        case let .TextUrl(url):
            value.kind = "text_link"
            value.url = url
        case .Spoiler:
            value.kind = "spoiler"
        case let .BlockQuote(isCollapsed):
            value.kind = isCollapsed ? "expandable_blockquote" : "blockquote"
        case let .CustomEmoji(_, fileId):
            value.kind = "custom_emoji"
            value.documentId = fileId
        case let .TextMention(peerId):
            value.kind = "mention_name"
            value.userId = peerId.id._internalGetInt64Value()
        case .Url:
            value.kind = "url"
        case .Mention:
            value.kind = "mention"
        case .Hashtag:
            value.kind = "hashtag"
        case .Email:
            value.kind = "email"
        case .PhoneNumber:
            value.kind = "phone"
        case .BotCommand:
            value.kind = "bot_command"
        case .BankCard:
            value.kind = "bank_card"
        default:
            continue
        }
        result.append(value)
    }
    return result
}

public func ayuGramPluginMediaKind(_ media: Media) -> String {
    if media is TelegramMediaImage {
        return "photo"
    }
    guard let file = media as? TelegramMediaFile else {
        return "other"
    }
    if file.isInstantVideo {
        return "round"
    }
    if file.isVoice {
        return "voice"
    }
    if file.isSticker || file.isAnimatedSticker || file.isVideoSticker {
        return "sticker"
    }
    if file.isMusic {
        return "audio"
    }
    if file.isAnimated {
        return "gif"
    }
    if file.isVideo {
        return "video"
    }
    return "document"
}

private func ayuPluginOutgoing(accountPeerId: PeerId, peerId: PeerId, mediaBox: MediaBox, message: EnqueueMessage) -> AyuGramPluginOutgoing? {
    guard case let .message(text, attributes, _, mediaReference, threadId, replyToMessageId, _, _, correlationId, _) = message else {
        return nil
    }
    var value = AyuGramPluginOutgoing(accountPeerId: accountPeerId.toInt64(), peerId: peerId.toInt64(), text: text)
    value.token = correlationId ?? 0
    value.threadId = threadId ?? 0
    if let replyToMessageId {
        value.replyPeerId = replyToMessageId.messageId.peerId.toInt64()
        value.replyMessageId = replyToMessageId.messageId.id
    }
    for attribute in attributes {
        if let attribute = attribute as? TextEntitiesMessageAttribute {
            value.entities = ayuGramPluginEntities(attribute.entities)
        } else if let attribute = attribute as? NotificationInfoMessageAttribute {
            value.silent = attribute.flags.contains(.muted)
        } else if let attribute = attribute as? OutgoingScheduleInfoMessageAttribute {
            value.scheduleDate = attribute.scheduleTime
        } else if attribute is MediaSpoilerMessageAttribute {
            value.spoiler = true
        } else if attribute is InvertMediaMessageAttribute {
            value.invertMedia = true
        } else if let attribute = attribute as? EffectMessageAttribute {
            value.effectId = attribute.id
        } else if let attribute = attribute as? OutgoingContentInfoMessageAttribute {
            value.webPreview = !attribute.flags.contains(.disableLinkPreviews)
        } else if let attribute = attribute as? AutoclearTimeoutMessageAttribute {
            value.ttl = attribute.timeout
        }
    }
    if let media = mediaReference?.media {
        value.media = ayuGramPluginMediaKind(media)
        var resource: MediaResource?
        if let image = media as? TelegramMediaImage {
            resource = largestImageRepresentation(image.representations)?.resource
            value.mime = "image/jpeg"
        } else if let file = media as? TelegramMediaFile {
            resource = file.resource
            value.mime = file.mimeType
            value.fileName = file.fileName ?? ""
        }
        if let local = resource as? LocalFileReferenceMediaResource {
            value.path = local.localFilePath
        } else if let resource, let path = mediaBox.completedResourceStoragePath(resource) {
            value.path = path
        }
    }
    return value
}

private func ayuPluginUpdated(_ message: EnqueueMessage, from original: AyuGramPluginOutgoing, to updated: AyuGramPluginOutgoing) -> EnqueueMessage? {
    guard case let .message(_, attributes, inlineStickers, mediaReference, threadId, replyToMessageId, replyToStoryId, localGroupingKey, correlationId, bubbleUpEmojiOrStickersets) = message else {
        return message
    }
    if updated.text.isEmpty && mediaReference == nil {
        return nil
    }
    var changed = attributes
    if updated.text != original.text || updated.entities != original.entities {
        changed.removeAll(where: { $0 is TextEntitiesMessageAttribute })
        let entities = ayuGramPluginTextEntities(updated.entities, text: updated.text)
        if !entities.isEmpty {
            changed.append(TextEntitiesMessageAttribute(entities: entities))
        }
    }
    if updated.silent != original.silent {
        changed.removeAll(where: { $0 is NotificationInfoMessageAttribute })
        if updated.silent {
            changed.append(NotificationInfoMessageAttribute(flags: .muted))
        }
    }
    if updated.scheduleDate != original.scheduleDate {
        changed.removeAll(where: { $0 is OutgoingScheduleInfoMessageAttribute })
        if updated.scheduleDate > 0 {
            changed.append(OutgoingScheduleInfoMessageAttribute(scheduleTime: updated.scheduleDate, repeatPeriod: nil))
        }
    }
    if updated.spoiler != original.spoiler {
        changed.removeAll(where: { $0 is MediaSpoilerMessageAttribute })
        if updated.spoiler {
            changed.append(MediaSpoilerMessageAttribute())
        }
    }
    if updated.invertMedia != original.invertMedia {
        changed.removeAll(where: { $0 is InvertMediaMessageAttribute })
        if updated.invertMedia {
            changed.append(InvertMediaMessageAttribute())
        }
    }
    if updated.effectId != original.effectId {
        changed.removeAll(where: { $0 is EffectMessageAttribute })
        if updated.effectId != 0 {
            changed.append(EffectMessageAttribute(id: updated.effectId))
        }
    }
    if updated.webPreview != original.webPreview {
        changed.removeAll(where: { $0 is OutgoingContentInfoMessageAttribute })
        if !updated.webPreview {
            changed.append(OutgoingContentInfoMessageAttribute(flags: [.disableLinkPreviews]))
        }
    }
    if updated.ttl != original.ttl {
        changed.removeAll(where: { $0 is AutoclearTimeoutMessageAttribute })
        if updated.ttl > 0 {
            changed.append(AutoclearTimeoutMessageAttribute(timeout: updated.ttl, countdownBeginTime: nil))
        }
    }
    var reply = replyToMessageId
    if updated.replyMessageId != original.replyMessageId || updated.replyPeerId != original.replyPeerId {
        if updated.replyMessageId > 0 {
            let replyPeerId = PeerId(updated.replyPeerId != 0 ? updated.replyPeerId : updated.peerId)
            reply = EngineMessageReplySubject(messageId: MessageId(peerId: replyPeerId, namespace: Namespaces.Message.Cloud, id: updated.replyMessageId), quote: nil, innerSubject: nil)
        } else {
            reply = nil
        }
    }
    var thread = threadId
    if updated.threadId != original.threadId {
        thread = updated.threadId != 0 ? updated.threadId : nil
    }
    return .message(text: updated.text, attributes: changed, inlineStickers: inlineStickers, mediaReference: mediaReference, threadId: thread, replyToMessageId: reply, replyToStoryId: replyToStoryId, localGroupingKey: localGroupingKey, correlationId: correlationId, bubbleUpEmojiOrStickersets: bubbleUpEmojiOrStickersets)
}

func ayuApplyPluginSendHooks(accountPeerId: PeerId, peerId: PeerId, mediaBox: MediaBox, messages: [(Bool, EnqueueMessage)]) -> Signal<[(Bool, EnqueueMessage)], NoError> {
    if messages.isEmpty || peerId.namespace == Namespaces.Peer.SecretChat {
        return .single(messages)
    }
    let notify: ([(Bool, EnqueueMessage)]) -> Void = { messages in
        guard let didSend = AyuGramPluginHooks.didSend else {
            return
        }
        for (_, message) in messages {
            if case let .message(text, _, _, _, _, _, _, _, _, _) = message, !text.isEmpty {
                didSend(accountPeerId.toInt64(), peerId.toInt64(), text)
            }
        }
    }
    guard let hook = AyuGramPluginHooks.beforeSend, AyuGramPluginHooks.interceptsSending?(accountPeerId.toInt64()) == true else {
        notify(messages)
        return .single(messages)
    }
    let signals = messages.map { item -> Signal<(Bool, EnqueueMessage)?, NoError> in
        guard let original = ayuPluginOutgoing(accountPeerId: accountPeerId, peerId: peerId, mediaBox: mediaBox, message: item.1) else {
            return .single(item)
        }
        return Signal { subscriber in
            hook(original, { decision in
                switch decision {
                case .keep:
                    subscriber.putNext(item)
                case .cancel:
                    subscriber.putNext(nil)
                case let .replace(updated):
                    subscriber.putNext(ayuPluginUpdated(item.1, from: original, to: updated).map { (item.0, $0) })
                }
                subscriber.putCompletion()
            })
            return EmptyDisposable
        }
    }
    return combineLatest(signals)
    |> take(1)
    |> map { items -> [(Bool, EnqueueMessage)] in
        let result = items.compactMap { $0 }
        notify(result)
        return result
    }
}
