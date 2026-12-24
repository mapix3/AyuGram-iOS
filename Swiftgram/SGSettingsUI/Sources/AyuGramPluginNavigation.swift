import Foundation
import UIKit
import Display
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import SGSimpleSettings

enum AyuGramPluginNavigation {
    static func root(of context: AccountContext?) -> NavigationController? {
        return context?.sharedContext.mainWindow?.viewController as? NavigationController
    }

    private static func controllers(of context: AccountContext?) -> [UIViewController] {
        return (AyuGramPluginNavigation.root(of: context)?.viewControllers ?? []).filter { !($0 is AyuGramPluginOwnedScreen) }
    }

    static func top(of context: AccountContext?) -> ViewController? {
        let controller = AyuGramPluginNavigation.controllers(of: context).last
        return (controller as? TabBarController)?.currentController ?? controller as? ViewController
    }

    static func stage(of controller: ViewController, _ context: AccountContext?) -> (AyuGramPluginStage.Kind, Int64, Int64)? {
        var isTab = false
        guard AyuGramPluginNavigation.controllers(of: context).contains(where: { item in
            if let tabs = item as? TabBarController, tabs.controllers.contains(where: { $0 === controller }) {
                isTab = true
            }
            return isTab || item === controller
        }) else {
            return nil
        }
        switch controller {
        case let chat as ChatController:
            guard let peerId = chat.chatLocation.peerId else {
                return nil
            }
            return (.chat, ayuGramDialogId(peerId), chat.chatLocation.threadId ?? 0)
        case let profile as PeerInfoScreen:
            return isTab ? (.settings, 0, 0) : (.profile, ayuGramDialogId(profile.peerId), profile.chatLocation.threadId ?? 0)
        case let list as ChatListController:
            return list.previewing || list.isSideList ? nil : (.dialogs, 0, 0)
        default:
            return nil
        }
    }

    static func chat(of context: AccountContext?) -> ChatController? {
        return AyuGramPluginNavigation.controllers(of: context).last as? ChatController
    }

    static func share(_ context: AccountContext, items: [Any], completion: @escaping (Bool) -> Void) {
        guard !items.isEmpty, let window = context.sharedContext.mainWindow else {
            completion(false)
            return
        }
        let controller = UIActivityViewController(activityItems: items, applicationActivities: nil)
        controller.completionWithItemsHandler = { _, done, _, _ in
            completion(done)
        }
        let view = window.hostView.containerView
        controller.popoverPresentationController?.sourceView = view
        controller.popoverPresentationController?.sourceRect = CGRect(x: view.bounds.midX, y: view.bounds.maxY - 1.0, width: 1.0, height: 1.0)
        context.sharedContext.applicationBindings.presentNativeController(controller)
    }

    static func state(_ context: AccountContext?) -> [String: Any] {
        if let screen = AyuGramPluginOverlays.shared.visible(context) {
            return screen
        }
        switch AyuGramPluginNavigation.controllers(of: context).last {
        case let chat as ChatController:
            guard let peerId = chat.chatLocation.peerId else {
                return ["kind": "chat"]
            }
            return ["kind": "chat", "dialogId": String(ayuGramDialogId(peerId)), "threadId": String(chat.chatLocation.threadId ?? 0)]
        case let profile as PeerInfoScreen:
            return ["kind": "profile", "dialogId": String(ayuGramDialogId(profile.peerId))]
        default:
            return ["kind": "dialogs"]
        }
    }

    static func call(_ runtime: AyuGramPythonRuntime, _ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        guard let manager = runtime.manager, let context = manager.context else {
            return .unloaded
        }
        let perform: (@escaping () -> Void) -> AyuGramPluginReply = { body in
            DispatchQueue.main.async {
                if runtime.isCurrent {
                    body()
                }
            }
            return .value(true)
        }
        switch method {
        case "chat.current":
            guard runtime.has("messages.read") else {
                return .value(nil)
            }
            return .value(ayuGramPluginOnMain { AyuGramPluginNavigation.state(context) })
        case "chat.clearSelection":
            return perform {
                AyuGramPluginNavigation.chat(of: context)?.cancelSelectingMessages()
            }
        case "chat.back":
            return perform {
                let _ = AyuGramPluginNavigation.root(of: context)?.popViewController(animated: true)
            }
        case "chat.input":
            return .value(ayuGramPluginOnMain { (AyuGramPluginNavigation.chat(of: context) as? AyuGramPluginChat)?.ayuPluginInput } ?? nil)
        case "chat.setInput":
            let text = arguments.string(0) ?? ""
            return perform {
                (AyuGramPluginNavigation.chat(of: context) as? AyuGramPluginChat)?.ayuPluginSetInput(text)
            }
        case "chat.focusInput":
            let isFocused = arguments.bool(0)
            return perform {
                (AyuGramPluginNavigation.chat(of: context) as? AyuGramPluginChat)?.ayuPluginFocusInput(isFocused)
            }
        case "chat.openMessage":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            AyuGramPluginNavigation.open(runtime, context, dialogId, messageId: arguments.int64(1), isProfile: false)
            return .value(true)
        case "chat.openPeer":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            let options = arguments.object(1)
            AyuGramPluginNavigation.open(runtime, context, dialogId, messageId: options.number("messageId"), isProfile: options.flag("profile"))
            return .value(true)
        default:
            return nil
        }
    }

    private static func open(_ runtime: AyuGramPythonRuntime, _ context: AccountContext, _ dialogId: Int64, messageId: Int64?, isProfile: Bool) {
        let _ = (context.account.postbox.transaction { transaction -> (EnginePeer, MessageId?)? in
            guard let peerId = AyuGramPluginDialogs.peerId(dialogId, transaction: transaction), let peer = transaction.getPeer(peerId) else {
                return nil
            }
            return (EnginePeer(peer), messageId.flatMap { AyuGramPluginDialogs.messageId(peerId: peerId, $0, transaction: transaction) })
        }
        |> deliverOnMainQueue).startStandalone(next: { found in
            guard runtime.isCurrent, let (peer, messageId) = found else {
                runtime.log("warn", "The chat " + String(dialogId) + " is unknown and was not opened")
                return
            }
            if isProfile {
                MainActor.assumeIsolated {
                    context.sharedContext.pushPeerInfoController(context: context, peer: peer, push: { controller in
                        AyuGramPluginNavigation.root(of: context)?.pushViewController(controller)
                    })
                }
            } else {
                context.sharedContext.navigateToChat(accountId: context.account.id, peerId: peer.id, messageId: messageId)
            }
        })
    }

    static func pickPeers(_ runtime: AyuGramPythonRuntime, _ options: [String: Any], completion: @escaping AyuGramPluginCompletion) {
        DispatchQueue.main.async {
            guard runtime.isCurrent, let context = runtime.manager?.context, let root = AyuGramPluginNavigation.root(of: context) else {
                completion(.value([]))
                return
            }
            let isMultiple = options.flag("multiple")
            let filter: ChatListNodePeersFilter = options.flag("users") ? [.onlyPrivateChats, .excludeDisabled, .excludeSecretChats, .excludeSavedMessages] : [.onlyWriteable, .excludeDisabled]
            let controller = context.sharedContext.makePeerSelectionController(PeerSelectionControllerParams(context: context, filter: filter, title: runtime.info.name, multipleSelection: isMultiple))
            let pending = AyuGramPluginBox(completion)
            let finish: ([EnginePeer.Id]) -> Void = { [weak controller] ids in
                controller?.dismiss()
                pending.take()?(.value(ids.map { String(ayuGramDialogId($0)) }))
            }
            controller.peerSelected = { peer, _ in
                finish([peer.id])
            }
            controller.multiplePeersSelected = { peers, _, _, _, _, _ in
                finish(peers.map { $0.id })
            }
            controller.customDismiss = {
                finish([])
            }
            root.pushViewController(controller)
        }
    }
}
