import Foundation
import TelegramCore
import AccountContext
import TelegramPresentationData
import Display
import SwiftSignalKit
import UndoUI
import AyuGramProfileExtras
import SGStrings

public func ayuGramFakeNftViewScreen(context: AccountContext, gift: StarGift.UniqueGift, ownerPeerId: EnginePeer.Id? = nil) -> GiftViewScreen {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    if ayuGramOpensAsOwnGift(ownerId: gift.owner?.peerId?.toInt64(), profileId: ownerPeerId?.toInt64(), accountId: context.account.peerId.toInt64()) {
        return GiftViewScreen(
            context: context,
            subject: .uniqueGift(AyuGramFakeNftResolver.shared.cachedGift(slug: gift.slug) ?? gift, nil)
        )
    }
    guard let ownerPeerId, gift.owner?.peerId != ownerPeerId else {
        return GiftViewScreen(
            context: context,
            subject: .uniqueGift(gift.withResellAmounts(nil), nil),
            customAction: GiftViewScreen.CustomAction(title: presentationData.strings.Common_Close, action: {}),
            ayuFakeNft: true
        )
    }
    let displayGift = gift.withResellAmounts(nil).withOwner(.peerId(ownerPeerId))
    var screenRef: (() -> GiftViewScreen?)?
    let screen = GiftViewScreen(
        context: context,
        subject: .uniqueGift(displayGift, nil),
        customAction: GiftViewScreen.CustomAction(title: i18n("Ayu.Nft.ShowRealOwner", presentationData.strings.baseLanguageCode), action: {
            guard let navigationController = screenRef?()?.navigationController as? NavigationController else {
                return
            }
            Queue.mainQueue().after(0.35) {
                navigationController.pushViewController(ayuGramFakeNftViewScreen(context: context, gift: gift))
            }
        }),
        ayuFakeNft: true
    )
    screenRef = { [weak screen] in
        return screen
    }
    if ownerPeerId == context.account.peerId, let entry = ayuGramProfileEntry(peerId: ownerPeerId, refresh: false), let nft = entry.nfts.first(where: { $0.slug?.lowercased() == gift.slug.lowercased() }) {
        let key = nft.key
        let slug = gift.slug
        let accountPeerId = context.account.peerId
        let locale = presentationData.strings.baseLanguageCode
        let report: (AyuGramOwnEditError?) -> Void = { error in
            guard let error else {
                return
            }
            Queue.mainQueue().async {
                guard let screen = screenRef?() else {
                    return
                }
                screen.present(UndoOverlayController(presentationData: presentationData, content: .info(title: nil, text: error.text(locale: locale), timeout: nil, customUndoText: nil), elevatedLayout: false, action: { _ in return true }), in: .current)
            }
        }
        screen.ayuFakeControls = AyuFakeNftControls(
            isPinned: nft.pinned,
            isWearing: entry.statusSlug?.lowercased() == slug.lowercased(),
            togglePin: {
                ayuGramApplyOwnNftAction(accountPeerId: accountPeerId, action: .togglePinned(key: key), completion: report)
            },
            toggleWear: {
                ayuGramApplyOwnNftAction(accountPeerId: accountPeerId, action: .toggleStatus(slug: slug), completion: report)
            }
        )
    }
    return screen
}

public func ayuGramCanAddNftToProfile(context: AccountContext) -> Bool {
    return ayuGramProfileExtrasSupported(context.account.peerId)
}

public func ayuGramAddNftToProfile(context: AccountContext, slug: String, navigationController: NavigationController?, source: ViewController?) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let showText: (String) -> Void = { [weak navigationController] text in
        guard let controller = navigationController?.topViewController as? ViewController else {
            return
        }
        controller.present(UndoOverlayController(presentationData: presentationData, content: .info(title: nil, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, action: { _ in return true }), in: .current)
    }
    let openReorder: () -> Void = { [weak navigationController] in
        AyuGramPendingGiftReorder.shared.request(slug: slug)
        let _ = (context.engine.data.get(TelegramEngine.EngineData.Item.Peer.Peer(id: context.account.peerId))
        |> deliverOnMainQueue).start(next: { [weak navigationController] peer in
            guard let peer, let navigationController else {
                return
            }
            Task { @MainActor in
                context.sharedContext.pushPeerInfoController(context: context, peer: peer, mode: .myProfileGifts, source: source, push: { controller in
                    navigationController.pushViewController(controller, animated: true)
                })
            }
        })
    }
    ayuGramApplyOwnNftAction(accountPeerId: context.account.peerId, action: .add(slug: slug), completion: { error in
        Queue.mainQueue().async {
            if let error {
                if case .exists = error {
                    openReorder()
                } else {
                    showText(error.text(locale: locale))
                }
                return
            }
            openReorder()
        }
    })
}
