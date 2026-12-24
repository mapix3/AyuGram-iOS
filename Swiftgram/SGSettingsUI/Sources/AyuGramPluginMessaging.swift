import Foundation
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext
import SGSimpleSettings

struct AyuGramPluginSending {
    let options: [String: Any]

    private var entities: [AyuGramPluginEntity] {
        return (self.options["entities"] as? [[String: Any]] ?? []).compactMap { AyuGramPluginEntity(dictionary: $0) }
    }

    func converted(_ text: String) -> [MessageTextEntity] {
        return ayuGramPluginTextEntities(self.entities, text: text)
    }

    func attributes(text: String, hasMedia: Bool) -> [MessageAttribute] {
        var result: [MessageAttribute] = []
        let converted = self.converted(text)
        if !converted.isEmpty {
            result.append(TextEntitiesMessageAttribute(entities: converted))
        }
        if self.options.flag("silent") {
            result.append(NotificationInfoMessageAttribute(flags: .muted))
        }
        if let date = self.options.number("scheduleDate"), date > 0 {
            result.append(OutgoingScheduleInfoMessageAttribute(scheduleTime: Int32(clamping: date), repeatPeriod: nil))
        }
        if self.options["webPreview"] != nil, !self.options.flag("webPreview") {
            result.append(OutgoingContentInfoMessageAttribute(flags: [.disableLinkPreviews]))
        }
        if let effect = self.options.number("effectId"), effect != 0 {
            result.append(EffectMessageAttribute(id: effect))
        }
        if self.options.flag("invertMedia") {
            result.append(InvertMediaMessageAttribute())
        }
        if hasMedia {
            if self.options.flag("spoiler") {
                result.append(MediaSpoilerMessageAttribute())
            }
            if let ttl = self.options.number("ttl"), ttl > 0 {
                result.append(AutoclearTimeoutMessageAttribute(timeout: Int32(clamping: ttl), countdownBeginTime: nil))
            }
        }
        return result
    }

    func reply(peerId: PeerId, transaction: Transaction) -> EngineMessageReplySubject? {
        guard let target = self.options.number("replyTo"), target != 0, let id = AyuGramPluginDialogs.messageId(peerId: peerId, target, transaction: transaction) else {
            return nil
        }
        var quote: EngineMessageReplyQuote?
        if let value = self.options["quote"] as? [String: Any], let text = value.text("text"), !text.isEmpty {
            quote = EngineMessageReplyQuote(text: text, offset: value.number("offset").map { Int($0) }, entities: [], media: nil, richText: nil)
        }
        return EngineMessageReplySubject(messageId: id, quote: quote, innerSubject: nil)
    }

    var threadId: Int64? {
        return self.options.number("threadId").flatMap { $0 == 0 ? nil : $0 }
    }
}

extension AyuGramPluginManager {
    private func dialog(_ dialogId: Int64) -> Int64 {
        return dialogId == 0 ? self.currentPeer.map { ayuGramDialogId($0) } ?? 0 : dialogId
    }

    private func enqueue(_ runtime: AyuGramPluginRuntime, context: AccountContext, dialogId: Int64, text: String, options: [String: Any], media: Media?, token: Int64? = nil, completion: @escaping AyuGramPluginCompletion) {
        let sending = AyuGramPluginSending(options: options)
        let target = self.dialog(dialogId)
        let _ = (context.account.postbox.transaction { transaction -> (PeerId, EngineMessageReplySubject?)? in
            guard let peerId = AyuGramPluginDialogs.peerId(target, transaction: transaction), transaction.getPeer(peerId) != nil else {
                return nil
            }
            return (peerId, sending.reply(peerId: peerId, transaction: transaction))
        }
        |> mapToSignal { found -> Signal<(PeerId, [MessageId?])?, NoError> in
            guard let (peerId, reply) = found, runtime.isCurrent else {
                return .single(nil)
            }
            let message = EnqueueMessage.message(text: text, attributes: sending.attributes(text: text, hasMedia: media != nil), inlineStickers: [:], mediaReference: media.map { .standalone(media: $0) }, threadId: sending.threadId, replyToMessageId: reply, replyToStoryId: nil, localGroupingKey: nil, correlationId: token, bubbleUpEmojiOrStickersets: [])
            return enqueueMessages(account: context.account, peerId: peerId, messages: [message])
            |> take(1)
            |> map { ids -> (PeerId, [MessageId?])? in
                return (peerId, ids)
            }
        }).startStandalone(next: { result in
            guard let (peerId, ids) = result else {
                completion(.failure("the chat " + String(target) + " is unknown"))
                return
            }
            let id = ids.first.flatMap { $0 }
            completion(.value(["dialogId": String(ayuGramDialogId(peerId)), "id": id.map { $0.namespace == Namespaces.Message.Cloud ? Int($0.id) : -Int($0.id) } ?? 0]))
        })
    }

    func sendDialog(_ runtime: AyuGramPluginRuntime, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard let context = self.context, let dialogId = arguments.int64(0), let text = arguments.string(1), !text.isEmpty else {
            completion(.arguments)
            return
        }
        self.enqueue(runtime, context: context, dialogId: dialogId, text: String(text.prefix(4096)), options: arguments.object(2), media: nil, completion: completion)
    }

    func sendFile(_ runtime: AyuGramPluginRuntime, _ arguments: AyuGramPluginArguments, token: Int64? = nil, completion: @escaping AyuGramPluginCompletion) {
        guard let context = self.context, let dialogId = arguments.int64(0), let path = arguments.string(1), let kind = arguments.string(2) else {
            completion(.arguments)
            return
        }
        guard AyuGramPythonHost.Configuration.shares(path) else {
            completion(.failure("the file is outside of the plugin folders: " + path))
            return
        }
        let text = String((arguments.string(3) ?? "").prefix(4096))
        let options = arguments.object(4)
        DispatchQueue.global(qos: .userInitiated).async {
            guard runtime.isCurrent, let attachment = AyuGramPluginAttachment.make(context: context, url: URL(fileURLWithPath: path), kind: kind, options: options) else {
                completion(.failure("the file cannot be read: " + path))
                return
            }
            self.enqueue(runtime, context: context, dialogId: dialogId, text: text, options: options, media: attachment.media, token: token, completion: completion)
        }
    }

    func editDialog(_ runtime: AyuGramPluginRuntime, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard let context = self.context, let dialogId = arguments.int64(0), let messageId = arguments.int64(1), let text = arguments.string(2) else {
            completion(.arguments)
            return
        }
        let options = arguments.object(3)
        if let path = options.text("path"), !AyuGramPythonHost.Configuration.shares(path) {
            completion(.failure("the file is outside of the plugin folders: " + path))
            return
        }
        self.editDialog(runtime, context: context, dialogId: self.dialog(dialogId), messageId: messageId, text: String(text.prefix(4096)), options: options, attempts: 40, completion: completion)
    }

    private func editDialog(_ runtime: AyuGramPluginRuntime, context: AccountContext, dialogId: Int64, messageId: Int64, text: String, options: [String: Any], attempts: Int, completion: @escaping AyuGramPluginCompletion) {
        let _ = (context.account.postbox.transaction { transaction -> MessageId? in
            return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction).flatMap { AyuGramPluginDialogs.messageId(peerId: $0, messageId, transaction: transaction) }
        }
        |> deliverOn(Queue.concurrentDefaultQueue())).startStandalone(next: { id in
            guard runtime.isCurrent, let id else {
                completion(.failure("the message " + String(messageId) + " is unknown"))
                return
            }
            guard id.namespace == Namespaces.Message.Cloud || id.namespace == Namespaces.Message.ScheduledCloud else {
                guard attempts > 0 else {
                    completion(.failure("the message is still being sent"))
                    return
                }
                DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.25, execute: {
                    self.editDialog(runtime, context: context, dialogId: dialogId, messageId: messageId, text: text, options: options, attempts: attempts - 1, completion: completion)
                })
                return
            }
            var media = RequestEditMessageMedia.keep
            if let path = options.text("path") {
                let url = URL(fileURLWithPath: path)
                guard let attachment = AyuGramPluginAttachment.make(context: context, url: url, kind: AyuGramPluginAttachment.kind(of: url), options: options) else {
                    completion(.failure("the file cannot be read: " + path))
                    return
                }
                media = .update(.standalone(media: attachment.media))
            }
            let converted = AyuGramPluginSending(options: options).converted(text)
            let isPlain = options["webPreview"] != nil && !options.flag("webPreview")
            let pending = AyuGramPluginBox(completion)
            let _ = context.engine.messages.requestEditMessage(messageId: id, text: text, media: media, entities: converted.isEmpty ? nil : TextEntitiesMessageAttribute(entities: converted), richText: nil, inlineStickers: [:], disableUrlPreview: isPlain).startStandalone(next: { result in
                if case .done = result {
                    pending.take()?(.value(true))
                }
            }, error: { error in
                pending.take()?(.failure("the message was not edited: " + String(describing: error)))
            }, completed: {
                pending.take()?(.value(true))
            })
        })
    }

    func forward(_ runtime: AyuGramPluginRuntime, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard let context = self.context, let source = arguments.int64(0), let target = arguments.int64(2) else {
            completion(.arguments)
            return
        }
        let ids = arguments.ids(1)
        let options = arguments.object(3)
        let _ = (context.account.postbox.transaction { transaction -> (PeerId, [MessageId])? in
            guard let peerId = AyuGramPluginDialogs.peerId(target, transaction: transaction), transaction.getPeer(peerId) != nil else {
                return nil
            }
            return (peerId, AyuGramPluginDialogs.messageIds(source, ids, transaction: transaction).filter { $0.namespace == Namespaces.Message.Cloud })
        }
        |> mapToSignal { found -> Signal<Bool, NoError> in
            guard let (peerId, ids) = found, !ids.isEmpty, runtime.isCurrent else {
                return .single(false)
            }
            var attributes: [MessageAttribute] = []
            if options.flag("silent") {
                attributes.append(NotificationInfoMessageAttribute(flags: .muted))
            }
            if options.flag("dropAuthor") || options.flag("dropCaptions") {
                attributes.append(ForwardOptionsMessageAttribute(hideNames: options.flag("dropAuthor"), hideCaptions: options.flag("dropCaptions")))
            }
            return enqueueMessages(account: context.account, peerId: peerId, messages: ids.sorted().map { .forward(source: $0, threadId: nil, grouping: .auto, attributes: attributes, correlationId: nil) })
            |> take(1)
            |> map { _ in true }
        }).startStandalone(next: { done in
            completion(done ? .value(true) : .failure("nothing was forwarded"))
        })
    }
}
