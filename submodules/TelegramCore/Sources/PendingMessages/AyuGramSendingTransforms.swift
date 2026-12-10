import Foundation
import Postbox
import SwiftSignalKit
import SGSimpleSettings

func ayuApplySendingTransforms(account: Account, peerId: PeerId, messages: [(Bool, EnqueueMessage)]) -> Signal<[(Bool, EnqueueMessage)], NoError> {
    let settings = AyuGramSending.settings
    let needsText = settings.transformsText
    let needsMedia = settings.anonymousStickers || settings.withoutVia
    guard needsText || needsMedia, peerId.namespace != Namespaces.Peer.SecretChat else {
        return .single(messages)
    }
    let accountPeerId = account.peerId
    let targetId = settings.hyperlinkTarget(accountPeerId: accountPeerId.toInt64())
    return account.postbox.transaction { transaction -> (Bool, PeerId?) in
        var isBot = false
        if let user = transaction.getPeer(peerId) as? TelegramUser, user.botInfo != nil {
            isBot = true
        }
        var target: PeerId?
        if let targetId {
            let candidate = PeerId(namespace: Namespaces.Peer.CloudUser, id: PeerId.Id._internalFromInt64Value(targetId))
            if transaction.getPeer(candidate) != nil {
                target = candidate
            }
        }
        return (isBot, target)
    }
    |> map { isBot, target -> [(Bool, EnqueueMessage)] in
        let context = AyuSendingContext(isBot: isBot, isSavedMessages: peerId == accountPeerId, hasHyperlinkTarget: target != nil)
        var result: [(Bool, EnqueueMessage)] = []
        for (transformed, message) in messages {
            var updated = message
            if needsText {
                updated = ayuSendingTransformText(updated, settings: settings, context: context, target: target)
            }
            if settings.withoutVia {
                updated = AyuInlineBotAttribution.withoutBotLink(updated, keepCaption: settings.keepInlineCaption)
            }
            if settings.anonymousStickers {
                updated = AyuAnonymousStickers.shared.anonymized(updated, account: account, peerId: peerId)
            }
            result.append((transformed, updated))
        }
        return result
    }
}

private func ayuSendingIsProtected(_ type: MessageTextEntityType) -> Bool {
    switch type {
    case .Mention, .Hashtag, .BotCommand, .Url, .Email, .Code, .Pre, .TextUrl, .TextMention, .PhoneNumber, .BankCard, .CustomEmoji:
        return true
    default:
        return false
    }
}

private func ayuSendingExcludesOverlay(_ type: MessageTextEntityType) -> Bool {
    switch type {
    case .Mention, .Hashtag, .BotCommand, .Url, .Email, .Code, .Pre, .TextUrl, .TextMention, .PhoneNumber, .BankCard:
        return true
    default:
        return false
    }
}

private func ayuSendingTransformText(_ message: EnqueueMessage, settings: AyuSendingSettings, context: AyuSendingContext, target: PeerId?) -> EnqueueMessage {
    guard case let .message(text, attributes, inlineStickers, mediaReference, threadId, replyToMessageId, replyToStoryId, localGroupingKey, correlationId, bubbleUpEmojiOrStickersets) = message, !text.isEmpty else {
        return message
    }
    if attributes.contains(where: { $0 is RichTextMessageAttribute || $0 is OutgoingChatContextResultMessageAttribute || $0 is AyuGhostScheduleMessageAttribute }) {
        return message
    }
    let entities = (attributes.first(where: { $0 is TextEntitiesMessageAttribute }) as? TextEntitiesMessageAttribute)?.entities ?? []
    let input = AyuSendingText(text: text, entities: entities.enumerated().map { index, entity in
        return AyuSendingEntity(range: entity.range, isProtected: ayuSendingIsProtected(entity.type), excludesOverlay: ayuSendingExcludesOverlay(entity.type), tag: index)
    })
    let output = AyuSendingPipeline.run(input, settings: settings, context: context)
    if output == input {
        return message
    }
    var updatedEntities: [MessageTextEntity] = []
    for entity in output.entities {
        if entity.tag == AyuSendingEntity.addedOverlay {
            if let target {
                updatedEntities.append(MessageTextEntity(range: entity.range, type: .TextMention(peerId: target)))
            }
        } else if entity.tag >= 0 && entity.tag < entities.count {
            updatedEntities.append(MessageTextEntity(range: entity.range, type: entities[entity.tag].type))
        }
    }
    updatedEntities.sort(by: { lhs, rhs in
        if lhs.range.lowerBound != rhs.range.lowerBound {
            return lhs.range.lowerBound < rhs.range.lowerBound
        }
        return lhs.range.upperBound > rhs.range.upperBound
    })
    var updatedAttributes = attributes.filter { !($0 is TextEntitiesMessageAttribute) }
    if !updatedEntities.isEmpty {
        updatedAttributes.append(TextEntitiesMessageAttribute(entities: updatedEntities))
    }
    return .message(text: output.text, attributes: updatedAttributes, inlineStickers: inlineStickers, mediaReference: mediaReference, threadId: threadId, replyToMessageId: replyToMessageId, replyToStoryId: replyToStoryId, localGroupingKey: localGroupingKey, correlationId: correlationId, bubbleUpEmojiOrStickersets: bubbleUpEmojiOrStickersets)
}

enum AyuInlineBotAttribution {
    static func withoutBotLink(_ message: EnqueueMessage, keepCaption: Bool) -> EnqueueMessage {
        guard case let .message(text, attributes, inlineStickers, mediaReference, threadId, replyToMessageId, replyToStoryId, localGroupingKey, correlationId, bubbleUpEmojiOrStickersets) = message else {
            return message
        }
        guard attributes.contains(where: { $0 is OutgoingChatContextResultMessageAttribute }) else {
            return message
        }
        let media = mediaReference?.media
        if let media, !AyuInlineBotAttribution.canSendDirectly(media) {
            return message
        }
        if let file = media as? TelegramMediaFile, AyuInlineBotAttribution.isSound(file) {
            return message
        }
        var updatedAttributes = attributes.filter { attribute in
            return !(attribute is OutgoingChatContextResultMessageAttribute) && !(attribute is InlineBotMessageAttribute) && !(attribute is ReplyMarkupMessageAttribute)
        }
        var updatedText = text
        if media != nil && !keepCaption {
            updatedText = ""
            updatedAttributes = updatedAttributes.filter { !($0 is TextEntitiesMessageAttribute) }
        }
        if media == nil && updatedText.isEmpty {
            return message
        }
        return .message(text: updatedText, attributes: updatedAttributes, inlineStickers: inlineStickers, mediaReference: media.flatMap { AnyMediaReference.standalone(media: $0) }, threadId: threadId, replyToMessageId: replyToMessageId, replyToStoryId: replyToStoryId, localGroupingKey: localGroupingKey, correlationId: correlationId, bubbleUpEmojiOrStickersets: bubbleUpEmojiOrStickersets)
    }

    static func isSound(_ file: TelegramMediaFile) -> Bool {
        if file.isVoice || file.isMusic || file.isInstantVideo {
            return true
        }
        return file.attributes.contains(where: { attribute in
            if case .Audio = attribute {
                return true
            }
            return false
        })
    }

    static func canSendDirectly(_ media: Media) -> Bool {
        if let image = media as? TelegramMediaImage {
            if case .cloud? = image.reference {
                return true
            }
            return false
        }
        if let file = media as? TelegramMediaFile {
            return file.resource is CloudDocumentMediaResource
        }
        return media is TelegramMediaMap || media is TelegramMediaContact
    }
}

final class AyuAnonymousStickers {
    static let shared = AyuAnonymousStickers()

    private struct Pending {
        let originalFileId: MediaId
        let size: Int64?
        let mimeType: String
    }

    private let lock = NSLock()
    private var uploaded: [PeerId: [MediaId: TelegramMediaFile]] = [:]
    private var pending: [PeerId: [Pending]] = [:]
    private var listeners: [PeerId: Disposable] = [:]

    func anonymized(_ message: EnqueueMessage, account: Account, peerId: PeerId) -> EnqueueMessage {
        guard case let .message(text, attributes, inlineStickers, mediaReference, threadId, replyToMessageId, replyToStoryId, localGroupingKey, correlationId, _) = message else {
            return message
        }
        guard let file = mediaReference?.media as? TelegramMediaFile, file.isSticker || file.isAnimatedSticker || file.isVideoSticker else {
            return message
        }
        var hasPackReference = false
        var updatedFileAttributes: [TelegramMediaFileAttribute] = []
        for attribute in file.attributes {
            if case let .Sticker(displayText, packReference, maskData) = attribute {
                if packReference != nil {
                    hasPackReference = true
                }
                updatedFileAttributes.append(.Sticker(displayText: displayText, packReference: nil, maskData: maskData))
            } else {
                updatedFileAttributes.append(attribute)
            }
        }
        guard hasPackReference else {
            return message
        }
        let updatedAttributes = attributes.filter { attribute in
            return !(attribute is EmojiSearchQueryMessageAttribute) && !(attribute is OutgoingChatContextResultMessageAttribute) && !(attribute is InlineBotMessageAttribute) && !(attribute is ReplyMarkupMessageAttribute)
        }
        let accountPeerId = account.peerId
        self.lock.lock()
        let cached = self.uploaded[accountPeerId]?[file.fileId]
        self.lock.unlock()

        let anonymousFile: TelegramMediaFile
        if let cached {
            anonymousFile = cached
        } else {
            guard let path = account.postbox.mediaBox.completedResourcePath(file.resource) else {
                return message
            }
            let resource = LocalFileReferenceMediaResource(localFilePath: path, randomId: Int64.random(in: Int64.min ... Int64.max), isUniquelyReferencedTemporaryFile: false, size: file.size)
            anonymousFile = TelegramMediaFile(fileId: MediaId(namespace: Namespaces.Media.LocalFile, id: Int64.random(in: Int64.min ... Int64.max)), partialReference: nil, resource: resource, previewRepresentations: file.previewRepresentations, videoThumbnails: [], immediateThumbnailData: file.immediateThumbnailData, mimeType: file.mimeType, size: file.size, attributes: updatedFileAttributes, alternativeRepresentations: [])
            self.lock.lock()
            self.pending[accountPeerId, default: []].append(Pending(originalFileId: file.fileId, size: file.size, mimeType: file.mimeType))
            self.lock.unlock()
            Queue.mainQueue().after(0.3, {
                self.learnUploadedCopies(account: account, peerId: peerId)
            })
        }
        return .message(text: text, attributes: updatedAttributes, inlineStickers: inlineStickers, mediaReference: .standalone(media: anonymousFile), threadId: threadId, replyToMessageId: replyToMessageId, replyToStoryId: replyToStoryId, localGroupingKey: localGroupingKey, correlationId: correlationId, bubbleUpEmojiOrStickersets: [])
    }

    private func learnUploadedCopies(account: Account, peerId: PeerId) {
        let accountPeerId = account.peerId
        self.lock.lock()
        let hasPending = !(self.pending[accountPeerId]?.isEmpty ?? true)
        let isListening = self.listeners[accountPeerId] != nil
        self.lock.unlock()
        if !hasPending || isListening {
            return
        }
        let signal = account.pendingMessageManager.deliveredMessageEvents(peerId: peerId)
        |> mapToSignal { delivered -> Signal<[Message], NoError> in
            let ids = delivered.map { $0.id }
            return account.postbox.transaction { transaction -> [Message] in
                return ids.compactMap { transaction.getMessage($0) }
            }
        }
        |> timeout(120.0, queue: Queue.concurrentDefaultQueue(), alternate: .complete())
        let disposable = signal.start(next: { [weak self] messages in
            self?.match(messages, accountPeerId: accountPeerId)
        }, completed: { [weak self] in
            self?.stopListening(accountPeerId: accountPeerId, clearPending: true)
        })
        self.lock.lock()
        if self.listeners[accountPeerId] == nil {
            self.listeners[accountPeerId] = disposable
            self.lock.unlock()
        } else {
            self.lock.unlock()
            disposable.dispose()
        }
    }

    private func match(_ messages: [Message], accountPeerId: PeerId) {
        self.lock.lock()
        var pending = self.pending[accountPeerId] ?? []
        for message in messages {
            for media in message.media {
                guard let file = media as? TelegramMediaFile, file.fileId.namespace == Namespaces.Media.CloudFile else {
                    continue
                }
                var isAnonymousSticker = false
                for attribute in file.attributes {
                    if case let .Sticker(_, packReference, _) = attribute, packReference == nil {
                        isAnonymousSticker = true
                    }
                }
                guard isAnonymousSticker, let index = pending.firstIndex(where: { $0.size == file.size && $0.mimeType == file.mimeType }) else {
                    continue
                }
                let entry = pending.remove(at: index)
                self.uploaded[accountPeerId, default: [:]][entry.originalFileId] = file
            }
        }
        self.pending[accountPeerId] = pending
        let isDone = pending.isEmpty
        self.lock.unlock()
        if isDone {
            self.stopListening(accountPeerId: accountPeerId, clearPending: false)
        }
    }

    private func stopListening(accountPeerId: PeerId, clearPending: Bool) {
        self.lock.lock()
        let disposable = self.listeners.removeValue(forKey: accountPeerId)
        if clearPending {
            self.pending[accountPeerId] = nil
        }
        self.lock.unlock()
        disposable?.dispose()
    }
}
