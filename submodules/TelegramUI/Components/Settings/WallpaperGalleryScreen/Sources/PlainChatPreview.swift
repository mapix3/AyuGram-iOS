import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import AccountContext

public final class PlainChatPreview {
    private struct ThemeKey: Hashable {
        var night: Bool
        var onWallpaper: Bool
    }

    private let context: AccountContext
    private var disposable: Disposable?
    private var themes: [ThemeKey: PresentationTheme] = [:]
    private var usesOLED: Bool = false

    public private(set) var themeSettings: PresentationThemeSettings?
    public var updated: (() -> Void)?

    public init(context: AccountContext) {
        self.context = context
        self.disposable = (context.sharedContext.accountManager.sharedData(keys: [ApplicationSpecificSharedDataKeys.presentationThemeSettings])
        |> map { sharedData -> PresentationThemeSettings in
            return sharedData.entries[ApplicationSpecificSharedDataKeys.presentationThemeSettings]?.get(PresentationThemeSettings.self) ?? PresentationThemeSettings.defaultSettings
        }
        |> deliverOnMainQueue).start(next: { [weak self] themeSettings in
            guard let self, self.update(themeSettings: themeSettings) else {
                return
            }
            self.updated?()
        })
    }

    deinit {
        self.disposable?.dispose()
    }

    @discardableResult
    public func update(themeSettings: PresentationThemeSettings) -> Bool {
        var themeSettings = themeSettings
        themeSettings.chatBubbleSettings.bubbleMode = false
        if let current = self.themeSettings, current == themeSettings {
            return false
        }
        self.themeSettings = themeSettings
        self.themes.removeAll()
        return true
    }

    public func shade(_ presentationData: PresentationData) -> Int32 {
        if let themeSettings = self.themeSettings {
            return themeSettings.chatBubbleSettings.plainShade
        } else if presentationData.chatBubbleCorners.plainOnWallpaper {
            return Int32((presentationData.chatBubbleCorners.plainShade * 100.0).rounded())
        } else {
            return PresentationThemeSettings.defaultSettings.chatBubbleSettings.plainShade
        }
    }

    public func presentationData(_ presentationData: PresentationData, wallpaper: TelegramWallpaper, night: Bool, shade: Int32? = nil) -> PresentationData {
        let shade = shade ?? self.shade(presentationData)
        guard let themeSettings = self.themeSettings else {
            return plainPreviewPresentationData(presentationData, wallpaper: wallpaper, shade: shade)
        }
        let pageTheme = self.theme(themeSettings: themeSettings, night: night, onWallpaper: false)
        let onWallpaper = plainWallpaperNeedsShade(wallpaper, dark: pageTheme.overallDarkAppearance)
        var chatBubbleSettings = themeSettings.chatBubbleSettings
        chatBubbleSettings.plainShade = max(0, min(100, shade))
        return presentationData
            .withUpdated(theme: onWallpaper ? self.theme(themeSettings: themeSettings, night: night, onWallpaper: true) : pageTheme)
            .withUpdated(chatWallpaper: wallpaper)
            .withChatBubbleCorners(presentationData.chatBubbleCorners.withPlainPage(onWallpaper: onWallpaper, settings: chatBubbleSettings))
    }

    private func theme(themeSettings: PresentationThemeSettings, night: Bool, onWallpaper: Bool) -> PresentationTheme {
        if self.usesOLED != AyuGramOLEDMode.isEnabled {
            self.usesOLED = AyuGramOLEDMode.isEnabled
            self.themes.removeAll()
        }
        let key = ThemeKey(night: night, onWallpaper: onWallpaper)
        if let theme = self.themes[key] {
            return theme
        }
        let page = makeBubblelessPresentationTheme(mediaBox: self.context.sharedContext.accountManager.mediaBox, themeSettings: themeSettings, autoNightModeTriggered: night)
        let theme = ayuOLEDAdjustedTheme(onWallpaper ? bubblelessThemeOnWallpaper(page) : page)
        self.themes[key] = theme
        return theme
    }
}
