import Foundation
import UIKit
import SwiftSignalKit
import Display
import TelegramCore
import TelegramPresentationData
import PresentationDataUtils
import OverlayStatusController
import UndoUI
import SGStrings

private func ayuCollectOwnMessageIds(engine: TelegramEngine, peerId: EnginePeer.Id, authorId: EnginePeer.Id) -> Signal<[EngineMessage.Id], NoError> {
    let location: SearchMessagesLocation = .peer(peerId: peerId, fromId: authorId, tags: nil, reactions: nil, threadId: nil, minDate: nil, maxDate: nil)
    func step(state: SearchMessagesState?, collected: [EngineMessage.Id], seen: Set<EngineMessage.Id>, round: Int) -> Signal<[EngineMessage.Id], NoError> {
        return engine.messages.searchMessages(location: location, query: "", state: state, limit: 100)
        |> take(1)
        |> mapToSignal { result, nextState -> Signal<[EngineMessage.Id], NoError> in
            var ids = collected
            var known = seen
            for message in result.messages {
                if message.id.peerId == peerId && message.id.namespace == Namespaces.Message.Cloud && message.author?.id == authorId && !known.contains(message.id) {
                    known.insert(message.id)
                    ids.append(message.id)
                }
            }
            if result.completed || ids.count == collected.count || round >= 500 {
                return .single(ids)
            }
            return step(state: nextState, collected: ids, seen: known, round: round + 1)
        }
    }
    return step(state: nil, collected: [], seen: Set(), round: 0)
}

private func ayuDeleteInChunks(engine: TelegramEngine, ids: [EngineMessage.Id]) -> Signal<Void, NoError> {
    var signals: [Signal<Void, NoError>] = []
    var index = 0
    while index < ids.count {
        let chunk = Array(ids[index ..< min(index + 100, ids.count)])
        signals.append(engine.messages.deleteMessagesInteractively(messageIds: chunk, type: .forEveryone) |> take(1) |> then(.single(Void())) |> take(1))
        index += 100
    }
    if signals.isEmpty {
        return .single(Void())
    }
    return combineLatest(signals) |> map { _ in Void() } |> take(1)
}

extension ChatControllerImpl {
    func ayuDeleteAllMine() {
        guard !self.presentAccountFrozenInfoIfNeeded(), case let .peer(peerId) = self.chatLocation else {
            return
        }
        let presentationData = self.presentationData
        let locale = presentationData.strings.baseLanguageCode
        let alert = textAlertController(context: self.context, title: i18n("Ayu.DeleteMine.Title", locale), text: i18n("Ayu.DeleteMine.Text", locale), actions: [
            TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .destructiveAction, title: presentationData.strings.Common_Delete, action: { [weak self] in
                self?.ayuPerformDeleteAllMine(peerId: peerId)
            })
        ])
        self.present(alert, in: .window(.root))
    }

    private func ayuPerformDeleteAllMine(peerId: EnginePeer.Id) {
        let context = self.context
        let presentationData = self.presentationData
        let locale = presentationData.strings.baseLanguageCode
        let progress = OverlayStatusController(theme: presentationData.theme, type: .loading(cancelled: nil))
        self.present(progress, in: .window(.root))
        let engine = context.engine
        let _ = (ayuCollectOwnMessageIds(engine: engine, peerId: peerId, authorId: context.account.peerId)
        |> mapToSignal { ids -> Signal<Int, NoError> in
            return ayuDeleteInChunks(engine: engine, ids: ids) |> map { _ in ids.count }
        }
        |> deliverOnMainQueue).startStandalone(next: { [weak self, weak progress] count in
            progress?.dismiss()
            guard let self else {
                return
            }
            self.updateChatPresentationInterfaceState(animated: true, interactive: true, { $0.updatedInterfaceState { $0.withoutSelectionState() } })
            let text = count == 0 ? i18n("Ayu.DeleteMine.None", locale) : i18n("Ayu.DeleteMine.Done", locale, "\(count)")
            self.present(UndoOverlayController(presentationData: presentationData, content: .info(title: nil, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, action: { _ in return false }), in: .current)
        })
    }
}
