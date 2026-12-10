import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import Postbox
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import ItemListUI
import SGItemListUI
import SGSimpleSettings
import SGStrings

private enum GhostExceptionsSection: Int32, SGItemListSection {
    case info
    case chats
}

private enum GhostExceptionsAction: Hashable {
    case add
    case open(Int64)
}

private typealias GhostExceptionsSettingsEntry = SGItemListUIEntry<GhostExceptionsSection, Int, Int, Int, Int, GhostExceptionsAction>
private typealias GhostExceptionsArguments = SGItemListArguments<Int, Int, Int, Int, GhostExceptionsAction>

private enum GhostExceptionsEntry: ItemListNodeEntry {
    case setting(GhostExceptionsSettingsEntry)
    case chat(Int, EnginePeer?, Int64, String, String)

    var section: ItemListSectionId {
        switch self {
        case let .setting(value):
            return value.section
        case .chat:
            return GhostExceptionsSection.chats.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .setting(value):
            return value.stableId
        case let .chat(id, _, _, _, _):
            return id
        }
    }

    static func < (lhs: GhostExceptionsEntry, rhs: GhostExceptionsEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    static func == (lhs: GhostExceptionsEntry, rhs: GhostExceptionsEntry) -> Bool {
        switch lhs {
        case let .setting(value):
            if case let .setting(other) = rhs {
                return value == other
            }
            return false
        case let .chat(id, peer, peerId, title, label):
            if case let .chat(otherId, otherPeer, otherPeerId, otherTitle, otherLabel) = rhs {
                return id == otherId && peer == otherPeer && peerId == otherPeerId && title == otherTitle && label == otherLabel
            }
            return false
        }
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let args = arguments as! GhostExceptionsArguments
        switch self {
        case let .setting(value):
            return value.item(presentationData: presentationData, arguments: arguments)
        case let .chat(_, peer, peerId, title, label):
            if let peer {
                return ItemListDisclosureItem(presentationData: presentationData, context: args.context, iconPeer: peer, title: title, label: label, sectionId: self.section, style: .blocks, action: {
                    args.action(.open(peerId))
                })
            }
            return ItemListDisclosureItem(presentationData: presentationData, icon: UIImage(systemName: "person.crop.circle.fill")?.withTintColor(presentationData.theme.list.itemSecondaryTextColor, renderingMode: .alwaysOriginal), title: title, label: label, sectionId: self.section, style: .blocks, action: {
                args.action(.open(peerId))
            })
        }
    }
}

private func ayuGhostExceptionLabel(_ exception: AyuGramGhostException, locale: String) -> String {
    let hidden = [exception.hideRead, exception.hideOnline, exception.hideTyping, exception.hideRecording, exception.hideUploading, exception.hideStories].filter { $0 }.count
    if hidden == 0 {
        return i18n("Ayu.GhostExceptions.ShowAll", locale)
    }
    return i18n("Ayu.GhostExceptions.HiddenCount", locale, "\(hidden)")
}

private func ayuGhostSettingsSignal() -> Signal<Int, NoError> {
    return Signal { subscriber in
        var version = 0
        subscriber.putNext(version)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramSettings.didChange, object: nil, queue: .main, using: { _ in
            version += 1
            subscriber.putNext(version)
        })
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
        }
    }
}

public func ayuGramGhostExceptionsController(context: AccountContext) -> ViewController {
    var actionImpl: ((GhostExceptionsAction) -> Void)?
    let arguments = GhostExceptionsArguments(context: context, action: { action in
        actionImpl?(action)
    })

    let peersSignal: Signal<(Int, [EnginePeer.Id: EnginePeer]), NoError> = ayuGhostSettingsSignal()
    |> mapToSignal { version -> Signal<(Int, [EnginePeer.Id: EnginePeer]), NoError> in
        let ids = AyuGramSettings.shared.ghostExceptions.keys.map { EnginePeer.Id($0) }
        return context.engine.data.get(EngineDataMap(ids.map(TelegramEngine.EngineData.Item.Peer.Peer.init(id:))))
        |> map { peers -> (Int, [EnginePeer.Id: EnginePeer]) in
            var result: [EnginePeer.Id: EnginePeer] = [:]
            for (id, peer) in peers {
                if let peer {
                    result[id] = peer
                }
            }
            return (version, result)
        }
    }

    let signal = combineLatest(context.sharedContext.presentationData, peersSignal)
    |> map { presentationData, peersData -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = presentationData.strings.baseLanguageCode
        let peers = peersData.1
        let exceptions = AyuGramSettings.shared.ghostExceptions
        var entries: [GhostExceptionsEntry] = []
        entries.append(.setting(.notice(id: 1, section: .info, text: i18n("Ayu.GhostExceptions.Info", locale))))
        entries.append(.setting(.header(id: 10, section: .chats, text: presentationData.strings.ChatListFolder_IncludeChatsTitle, badge: nil)))
        entries.append(.setting(.action(id: 11, section: .chats, actionType: .add, text: i18n("Ayu.GhostExceptions.Select", locale), kind: .generic)))
        let sorted = exceptions.sorted { lhs, rhs in
            let left = peers[EnginePeer.Id(lhs.key)]?.debugDisplayTitle ?? lhs.value.title
            let right = peers[EnginePeer.Id(rhs.key)]?.debugDisplayTitle ?? rhs.value.title
            return left.localizedCaseInsensitiveCompare(right) == .orderedAscending
        }
        for (index, item) in sorted.enumerated() {
            let peer = peers[EnginePeer.Id(item.key)]
            let title = peer?.debugDisplayTitle ?? (item.value.title.isEmpty ? "\(item.key)" : item.value.title)
            entries.append(.chat(100 + index, peer, item.key, title, ayuGhostExceptionLabel(item.value, locale: locale)))
        }
        let state = ItemListControllerState(presentationData: ItemListPresentationData(presentationData), title: .text(i18n("Ayu.GhostExceptions.Title", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: presentationData.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(presentationData), entries: entries, style: .blocks), arguments))
    }

    let controller = ItemListController(context: context, state: signal)
    actionImpl = { [weak controller] action in
        guard let controller else {
            return
        }
        let data = context.sharedContext.currentPresentationData.with { $0 }
        switch action {
        case .add:
            let current = Set(AyuGramSettings.shared.ghostExceptions.keys.map { EnginePeer.Id($0) })
            let selection = context.sharedContext.makeContactMultiselectionController(ContactMultiselectionControllerParams(context: context, mode: .chatSelection(.init(title: i18n("Ayu.GhostExceptions.Title", data.strings.baseLanguageCode), searchPlaceholder: data.strings.ChatListFilter_AddChatsSearchPlaceholder, selectedChats: current, additionalCategories: nil, chatListFilters: nil)), filters: [], alwaysEnabled: true))
            selection.navigationPresentation = .modal
            let _ = (selection.result
            |> take(1)
            |> deliverOnMainQueue).startStandalone(next: { [weak selection] result in
                guard case let .result(ids, _) = result else {
                    selection?.dismiss()
                    return
                }
                let chosen = ids.compactMap { item -> EnginePeer.Id? in
                    if case let .peer(id) = item {
                        return id
                    }
                    return nil
                }
                let _ = (context.engine.data.get(EngineDataMap(chosen.map(TelegramEngine.EngineData.Item.Peer.Peer.init(id:))))
                |> deliverOnMainQueue).startStandalone(next: { peers in
                    let defaultSaveDeleted = AyuGramSettings.shared.storedSnapshot.messageHistory
                    AyuGramSettings.shared.updateGhostExceptions { value in
                        let keep = Set(chosen.map { $0.toInt64() })
                        for key in value.keys where !keep.contains(key) {
                            value.removeValue(forKey: key)
                        }
                        for id in chosen {
                            let key = id.toInt64()
                            var exception = value[key] ?? {
                                var created = AyuGramGhostException()
                                created.saveDeleted = defaultSaveDeleted
                                return created
                            }()
                            if let peer = peers[id] ?? nil {
                                exception.title = peer.debugDisplayTitle
                                switch peer {
                                case .legacyGroup:
                                    exception.isGroup = true
                                case let .channel(channel):
                                    if case .broadcast = channel.info {
                                        exception.isGroup = false
                                    } else {
                                        exception.isGroup = true
                                    }
                                default:
                                    exception.isGroup = false
                                }
                            }
                            value[key] = exception
                        }
                    }
                    selection?.dismiss()
                })
            })
            (controller.navigationController as? NavigationController)?.pushViewController(selection)
        case let .open(peerId):
            (controller.navigationController as? NavigationController)?.pushViewController(ayuGramGhostExceptionController(context: context, peerId: peerId))
        }
    }
    return controller
}

private enum GhostExceptionSection: Int32, SGItemListSection {
    case hide
    case history
    case actions
}

private enum GhostExceptionToggle: Hashable {
    case read
    case online
    case typing
    case recording
    case uploading
    case stories
    case saveDeleted
}

private enum GhostExceptionAction: Hashable {
    case openChat
    case remove
}

private typealias GhostExceptionEntry = SGItemListUIEntry<GhostExceptionSection, GhostExceptionToggle, Int, Int, Int, GhostExceptionAction>
private typealias GhostExceptionArguments = SGItemListArguments<GhostExceptionToggle, Int, Int, Int, GhostExceptionAction>

private func ayuGramGhostExceptionController(context: AccountContext, peerId: Int64) -> ViewController {
    var actionImpl: ((GhostExceptionAction) -> Void)?
    let arguments = GhostExceptionArguments(context: context, setBoolValue: { toggle, value in
        AyuGramSettings.shared.updateGhostExceptions { exceptions in
            guard var exception = exceptions[peerId] else {
                return
            }
            switch toggle {
            case .read:
                exception.hideRead = value
            case .online:
                exception.hideOnline = value
            case .typing:
                exception.hideTyping = value
            case .recording:
                exception.hideRecording = value
            case .uploading:
                exception.hideUploading = value
            case .stories:
                exception.hideStories = value
            case .saveDeleted:
                exception.saveDeleted = value
            }
            exceptions[peerId] = exception
        }
    }, action: { action in
        actionImpl?(action)
    })

    let peerSignal = context.engine.data.subscribe(TelegramEngine.EngineData.Item.Peer.Peer(id: EnginePeer.Id(peerId)))
    let signal = combineLatest(context.sharedContext.presentationData, ayuGhostSettingsSignal(), peerSignal)
    |> map { presentationData, _, peer -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = presentationData.strings.baseLanguageCode
        let exception = AyuGramSettings.shared.ghostException(peerId: peerId) ?? AyuGramGhostException()
        let global = AyuGramSettings.shared.storedSnapshot
        let title = peer?.debugDisplayTitle ?? (exception.title.isEmpty ? "\(peerId)" : exception.title)
        var isGroup = exception.isGroup
        if let peer {
            switch peer {
            case .legacyGroup:
                isGroup = true
            case let .channel(channel):
                if case .broadcast = channel.info {
                    isGroup = false
                } else {
                    isGroup = true
                }
            default:
                isGroup = false
            }
        }
        var entries: [GhostExceptionEntry] = []
        entries.append(.header(id: 1, section: .hide, text: i18n("Ayu.GhostExceptions.WhatToHide", locale), badge: nil))
        entries.append(.toggle(id: 2, section: .hide, settingName: .read, value: exception.hideRead, text: i18n("Ayu.HideRead", locale), enabled: global.suppressRead))
        entries.append(.toggle(id: 3, section: .hide, settingName: .online, value: exception.hideOnline, text: i18n("Ayu.HideOnline", locale), enabled: global.suppressOnline))
        entries.append(.toggle(id: 4, section: .hide, settingName: .typing, value: exception.hideTyping, text: i18n("Ayu.HideTyping", locale), enabled: global.suppressTyping))
        entries.append(.toggle(id: 5, section: .hide, settingName: .recording, value: exception.hideRecording, text: i18n("Ayu.HideRecording", locale), enabled: global.suppressRecording))
        entries.append(.toggle(id: 6, section: .hide, settingName: .uploading, value: exception.hideUploading, text: i18n("Ayu.HideUploading", locale), enabled: global.suppressUploading))
        entries.append(.toggle(id: 7, section: .hide, settingName: .stories, value: exception.hideStories, text: i18n("Ayu.HideStories", locale), enabled: global.suppressStoryViews))
        entries.append(.notice(id: 8, section: .hide, text: i18n(isGroup ? "Ayu.GhostExceptions.HideInfoGroup" : "Ayu.GhostExceptions.HideInfo", locale)))
        entries.append(.toggle(id: 20, section: .history, settingName: .saveDeleted, value: exception.saveDeleted, text: i18n("Ayu.GhostExceptions.SaveDeleted", locale), enabled: true))
        entries.append(.notice(id: 21, section: .history, text: i18n("Ayu.GhostExceptions.OnlyOpen", locale)))
        entries.append(.action(id: 30, section: .actions, actionType: .openChat, text: i18n("Ayu.HistoryOpenChat", locale), kind: .generic))
        entries.append(.action(id: 31, section: .actions, actionType: .remove, text: i18n("Ayu.GhostExceptions.Remove", locale), kind: .destructive))
        let state = ItemListControllerState(presentationData: ItemListPresentationData(presentationData), title: .text(title), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: presentationData.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(presentationData), entries: entries, style: .blocks), arguments))
    }

    let controller = ItemListController(context: context, state: signal)
    actionImpl = { [weak controller] action in
        switch action {
        case .openChat:
            context.sharedContext.navigateToChat(accountId: context.account.id, peerId: EnginePeer.Id(peerId), messageId: nil)
        case .remove:
            AyuGramSettings.shared.updateGhostExceptions { exceptions in
                exceptions.removeValue(forKey: peerId)
            }
            controller?.dismiss()
        }
    }
    return controller
}
