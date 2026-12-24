import Foundation
import UIKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import SGSimpleSettings
import SGStrings

enum AyuGramServerSwitch {
    private(set) static var isAsking = false

    static var shown: Bool {
        return AyuGramServer.isEnabled && !AyuGramServerSwitch.isAsking
    }

    static func set(context: AccountContext, value: Bool, present: @escaping (ViewController) -> Void) {
        if value {
            AyuGramServerSwitch.isAsking = false
            AyuGramServer.setEnabled(true)
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
            return
        }
        guard AyuGramServer.isEnabled, !AyuGramServerSwitch.isAsking else {
            return
        }
        AyuGramServerSwitch.isAsking = true
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let finish: (Bool) -> Void = { off in
            AyuGramServerSwitch.isAsking = false
            if off {
                AyuGramServer.setEnabled(false)
            }
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        }
        present(textAlertController(context: context, title: i18n("Ayu.Server.OffTitle", locale), text: i18n("Ayu.Server.OffText", locale), actions: [
            TextAlertAction(type: .destructiveAction, title: i18n("Ayu.Server.Off", locale), action: {
                finish(true)
            }),
            TextAlertAction(type: .defaultAction, title: i18n("Ayu.Server.Keep", locale), action: {
                finish(false)
            })
        ], actionLayout: .vertical, dismissOnOutsideTap: false))
    }
}

func ayuGramWithServer(context: AccountContext, present: @escaping (ViewController) -> Void, cancelled: @escaping () -> Void = {}, _ action: @escaping () -> Void) {
    if AyuGramServer.isEnabled {
        action()
        return
    }
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    present(textAlertController(context: context, title: i18n("Ayu.Server.Title", locale), text: i18n("Ayu.Server.Needed", locale), actions: [
        TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {
            cancelled()
        }),
        TextAlertAction(type: .defaultAction, title: i18n("Ayu.Server.On", locale), action: {
            AyuGramServer.setEnabled(true)
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
            action()
        })
    ], dismissOnOutsideTap: false))
}
