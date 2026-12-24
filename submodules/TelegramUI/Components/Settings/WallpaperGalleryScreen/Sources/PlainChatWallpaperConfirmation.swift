import Foundation
import UIKit
import Display
import TelegramCore
import TelegramPresentationData
import AccountContext
import PresentationDataUtils
import SGStrings

public func chatIsShownInPlainStyle(context: AccountContext, peerId: EnginePeer.Id?) -> Bool {
    let corners = context.sharedContext.currentPresentationData.with { $0 }.chatBubbleCorners
    if !corners.bubbleMode {
        return true
    }
    if corners.agentChatsKeepBubbles {
        return false
    }
    return chatIsAgentChat(appConfiguration: context.currentAppConfiguration.with { $0 }, peerId: peerId)
}

public func confirmPlainChatWallpaper(context: AccountContext, peerId: EnginePeer.Id?, present: (ViewController) -> Void, cancelled: (() -> Void)? = nil, proceed: @escaping () -> Void) {
    guard chatIsShownInPlainStyle(context: context, peerId: peerId) else {
        proceed()
        return
    }
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let languageCode = presentationData.strings.baseLanguageCode
    present(textAlertController(
        context: context,
        title: i18n("Ayu.PlainWallpaper.WarnTitle", languageCode),
        text: i18n(presentationData.theme.overallDarkAppearance ? "Ayu.PlainWallpaper.WarnText" : "Ayu.PlainWallpaper.WarnTextLight", languageCode),
        actions: [
            TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {
                cancelled?()
            }),
            TextAlertAction(type: .defaultAction, title: i18n("Ayu.PlainWallpaper.WarnSet", languageCode), action: {
                proceed()
            })
        ],
        dismissOnOutsideTap: cancelled == nil
    ))
}
