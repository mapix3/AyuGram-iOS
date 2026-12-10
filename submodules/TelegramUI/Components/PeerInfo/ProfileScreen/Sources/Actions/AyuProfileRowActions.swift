import Foundation
import UIKit
import Display
import TelegramCore
import TelegramPresentationData
import UndoUI
import SGStrings
import SGSimpleSettings
import SwiftSignalKit
import AccountContext
import ProfileModel
import SGSettingsUI
import PeerInfoData

func ayuProfileCopyText(environment: ProfileActionEnvironment, text: String) {
    guard !text.isEmpty else {
        return
    }
    UIPasteboard.general.string = text
    environment.toast(.copy(text: environment.presentationData.strings.Conversation_TextCopied))
}

func ayuProfileShowFakePhone(environment: ProfileActionEnvironment, number: String) {
    let presentationData = environment.presentationData
    let languageCode = presentationData.strings.baseLanguageCode
    let actionSheet = ActionSheetController(presentationData: presentationData)
    actionSheet.setItemGroups([
        ActionSheetItemGroup(items: [
            ActionSheetTextItem(title: "⚠️ " + i18n("Ayu.FakeNumber.Title", languageCode), font: .large, parseMarkdown: false),
            ActionSheetTextItem(title: i18n("Ayu.FakeNumber.Text", languageCode, AyuGramProfileEntry.formatNumber(number)), parseMarkdown: false)
        ]),
        ActionSheetItemGroup(items: [
            ActionSheetButtonItem(title: presentationData.strings.Common_Close, color: .accent, action: { [weak actionSheet] in
                actionSheet?.dismissAnimated()
            })
        ])
    ])
    environment.present(actionSheet, in: .window(.root))
}

func ayuProfileMenuFacts(data: PeerInfoScreenData?, accountPeerId: EnginePeer.Id) -> AyuProfileMenuFacts {
    var isSecretChat = false
    var isUser = false
    var isBot = false
    if let chatPeer = data?.chatPeer {
        switch chatPeer {
        case .secretChat:
            isSecretChat = true
        case let .user(user):
            isUser = true
            isBot = user.botInfo != nil
        default:
            break
        }
    }
    let isSelf = data?.peer?.id == accountPeerId
    let plugins = AyuGramPluginManager.shared.menuItems(location: "profile").map { $0.title }
    return AyuProfileMenuFacts(isSecretChat: isSecretChat, isUser: isUser, isBot: isBot, isSelf: isSelf, pluginTitles: plugins)
}

func ayuProfilePerformMenu(environment: ProfileActionEnvironment, command: AyuProfileMenuCommand) {
    let context = environment.context
    guard let chatPeer = environment.data?.chatPeer else {
        return
    }
    let peer = environment.data?.peer ?? chatPeer
    switch command {
    case .history:
        environment.push(ayuGramChatDeletedViewer(context: context, peerId: chatPeer.id, title: peer.debugDisplayTitle))
    case .exportChat:
        var title: String?
        if case .secretChat = chatPeer {
            title = peer.debugDisplayTitle
        }
        ayuGramExportChat(context: context, peerId: chatPeer.id, title: title, present: { controller in
            environment.present(controller, in: .window(.root))
        })
    case .floatChat, .pipChat:
        var isGroup = false
        switch chatPeer {
        case let .channel(channel):
            if case .broadcast = channel.info {
                isGroup = false
            } else {
                isGroup = true
            }
        case .legacyGroup:
            isGroup = true
        default:
            break
        }
        let navigationController = environment.navigationController
        let openChat: () -> Void = { [weak navigationController] in
            guard let navigationController else {
                return
            }
            context.sharedContext.navigateToChatController(NavigateToChatControllerParams(navigationController: navigationController, context: context, chatLocation: .peer(chatPeer), keepStack: .default))
        }
        if case .pipChat = command {
            ayuGramOpenChatPiP(context: context, peerId: chatPeer.id, title: peer.debugDisplayTitle, isGroup: isGroup, present: { text in
                environment.toast(.info(title: nil, text: text, timeout: nil, customUndoText: nil))
            }, openChat: openChat)
        } else {
            ayuGramOpenFloatingChat(context: context, peerId: chatPeer.id, title: peer.debugDisplayTitle, isGroup: isGroup, openChat: openChat)
        }
    case .floatProfile:
        let navigationController = environment.navigationController
        ayuGramOpenFloatingProfile(context: context, peer: peer, openFull: { [weak navigationController] in
            guard let navigationController else {
                return
            }
            Task { @MainActor in
                context.sharedContext.pushPeerInfoController(context: context, peer: peer, push: { [weak navigationController] controller in
                    navigationController?.pushViewController(controller)
                })
            }
        })
    case .peekOnline:
        guard case let .user(user) = chatPeer else {
            return
        }
        let peekPeerId = user.id
        let _ = (context.sharedContext.activeAccountContexts
        |> take(1)
        |> mapToSignal { _, accounts, _ -> Signal<AyuPeekOnlineResult, NoError> in
            let bridges = accounts.map { $0.1.engine }.filter { $0.account.id != context.account.id }
            return context.engine.peers.ayuPeekOnline(peerId: peekPeerId, bridges: bridges)
        }
        |> deliverOnMainQueue).startStandalone(next: { result in
            let locale = environment.presentationData.strings.baseLanguageCode
            let text: String
            switch result {
            case let .peeked(bridge):
                if let bridge, !bridge.isEmpty {
                    text = i18n("Ayu.PeekOnlineVia", locale, bridge)
                } else {
                    text = i18n("Ayu.PeekOnlineDone", locale)
                }
            case .alreadyVisible:
                text = i18n("Ayu.PeekOnlineVisible", locale)
            case .hidden:
                text = i18n("Ayu.PeekOnlineHidden", locale)
            }
            environment.toast(.info(title: nil, text: text, timeout: nil, customUndoText: nil))
        })
    case let .plugin(index, title):
        let items = AyuGramPluginManager.shared.menuItems(location: "profile")
        if index < items.count, items[index].title == title {
            AyuGramPluginManager.shared.menuTapped(items[index], payload: ["peerId": String(chatPeer.id.toInt64())])
        }
    }
}
