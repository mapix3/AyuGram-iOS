import Foundation
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import SGSimpleSettings

public enum AyuGramMessageStyle {
    public static func current(_ presentationData: PresentationData) -> PresentationChatMessageStyle {
        let corners = presentationData.chatBubbleCorners
        if !corners.bubbleMode {
            return .plain
        }
        return corners.agentChatsKeepBubbles ? .bubbles : .automatic
    }

    public static func set(_ style: PresentationChatMessageStyle, accountManager: AccountManager<TelegramAccountManagerTypes>) {
        self.update(accountManager: accountManager, { settings in
            if style == .plain {
                settings.bubbleMode = false
            } else {
                settings.messageStyle = style
            }
        })
    }

    public static func setBubbleMode(_ value: Bool, accountManager: AccountManager<TelegramAccountManagerTypes>) {
        self.update(accountManager: accountManager, { settings in
            settings.bubbleMode = value
        })
    }

    private static func update(accountManager: AccountManager<TelegramAccountManagerTypes>, _ f: @escaping (inout PresentationChatBubbleSettings) -> Void) {
        var style: PresentationChatMessageStyle = .automatic
        let _ = (updatePresentationThemeSettingsInteractively(accountManager: accountManager, { current in
            var current = current
            f(&current.chatBubbleSettings)
            style = current.chatBubbleSettings.messageStyle
            return current
        })
        |> deliverOnMainQueue).startStandalone(completed: {
            AyuGramSettingsBackup.messageStyle = style.rawValue
        })
    }

    static func prepareExport(_ presentationData: PresentationData) {
        let style = self.current(presentationData)
        if style != .automatic || AyuGramSettingsBackup.messageStyle != nil {
            AyuGramSettingsBackup.messageStyle = style.rawValue
        }
    }

    static func applyAfterImport(accountManager: AccountManager<TelegramAccountManagerTypes>) {
        AyuGramSettingsBackup.messageStyleRestored = { value in
            if let style = PresentationChatMessageStyle(rawValue: value) {
                self.set(style, accountManager: accountManager)
            }
        }
    }
}
