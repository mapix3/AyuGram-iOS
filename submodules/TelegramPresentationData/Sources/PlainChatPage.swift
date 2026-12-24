import Foundation
import UIKit
import Display
import Postbox
import TelegramCore
import TelegramUIPreferences

public struct PlainChatPage {
    public var theme: PresentationTheme
    public var wallpaper: TelegramWallpaper
    public var onWallpaper: Bool

    public init(theme: PresentationTheme, wallpaper: TelegramWallpaper, onWallpaper: Bool) {
        self.theme = theme
        self.wallpaper = wallpaper
        self.onWallpaper = onWallpaper
    }
}

private let plainPageMinimumContrast: CGFloat = 9.0

public func plainShadeColor(dark: Bool, strength: CGFloat) -> UIColor {
    return UIColor(white: dark ? 0.0 : 1.0, alpha: max(0.0, min(1.0, strength)))
}

private func relativeLuminance(_ rgb: UInt32) -> CGFloat {
    func channel(_ shift: UInt32) -> CGFloat {
        let value = CGFloat((rgb >> shift) & 0xff) / 255.0
        return value <= 0.03928 ? value / 12.92 : pow((value + 0.055) / 1.055, 2.4)
    }
    return 0.2126 * channel(16) + 0.7152 * channel(8) + 0.0722 * channel(0)
}

public func plainWallpaperNeedsShade(_ wallpaper: TelegramWallpaper, dark: Bool) -> Bool {
    guard case let .color(color) = wallpaper else {
        return true
    }
    let page = relativeLuminance(color) + 0.05
    let contrast = dark ? 1.05 / page : page / 0.05
    return contrast < plainPageMinimumContrast
}

private func themeOwnWallpaper(_ reference: PresentationThemeReference, colors: PresentationThemeAccentColor?, night: Bool) -> TelegramWallpaper? {
    switch reference {
    case .builtin:
        return colors?.wallpaper
    case let .local(theme):
        return theme.resolvedWallpaper
    case let .cloud(theme):
        if let wallpaper = theme.resolvedWallpaper {
            return wallpaper
        }
        let bases: [TelegramBaseTheme] = night ? [.night, .tinted] : [.classic, .day]
        let settings = theme.theme.settings?.first(where: { bases.contains($0.baseTheme) }) ?? theme.theme.settings?.first
        return settings?.wallpaper
    }
}

public func userChatWallpaper(themeSettings: PresentationThemeSettings, autoNightModeTriggered: Bool) -> TelegramWallpaper? {
    func chosen(_ reference: PresentationThemeReference, night: Bool) -> TelegramWallpaper? {
        var colors = themeSettings.themeSpecificAccentColors[reference.index]
        if night {
            if reference == .builtin(.night) && colors == nil {
                colors = PresentationThemeAccentColor(baseColor: .blue)
            }
        } else if colors?.baseColor == .theme {
            colors = nil
        }
        let stored = themeSettings.themeSpecificChatWallpapers[coloredThemeIndex(reference: reference, accentColor: colors)] ?? themeSettings.themeSpecificChatWallpapers[reference.index]
        if let stored {
            if case .builtin = stored {
                return defaultBuiltinWallpaper(data: .legacy, colors: legacyBuiltinWallpaperGradientColors.map(\.rgb))
            }
            return stored
        }
        return themeOwnWallpaper(reference, colors: colors?.baseColor == .theme ? nil : colors, night: night)
    }

    let result: TelegramWallpaper?
    if autoNightModeTriggered {
        if let wallpaper = chosen(themeSettings.automaticThemeSwitchSetting.theme, night: true) {
            result = wallpaper
        } else if let wallpaper = chosen(themeSettings.theme, night: false) {
            switch wallpaper {
            case .image:
                result = wallpaper
            case .file:
                result = wallpaper.isPattern ? nil : wallpaper
            default:
                result = nil
            }
        } else {
            result = nil
        }
    } else {
        result = chosen(themeSettings.theme, night: false)
    }
    if case .emoticon = result {
        return nil
    }
    return result
}

func plainChatPage(mediaBox: MediaBox, themeSettings: PresentationThemeSettings, autoNightModeTriggered: Bool, wallpaper: TelegramWallpaper?) -> PlainChatPage {
    let theme = makeBubblelessPresentationTheme(mediaBox: mediaBox, themeSettings: themeSettings, autoNightModeTriggered: autoNightModeTriggered)
    guard let wallpaper else {
        return PlainChatPage(theme: ayuOLEDAdjustedTheme(theme), wallpaper: bubblelessChatWallpaper(theme: theme), onWallpaper: false)
    }
    guard plainWallpaperNeedsShade(wallpaper, dark: theme.overallDarkAppearance) else {
        return PlainChatPage(theme: ayuOLEDAdjustedTheme(theme), wallpaper: wallpaper, onWallpaper: false)
    }
    return PlainChatPage(theme: ayuOLEDAdjustedTheme(bubblelessThemeOnWallpaper(theme)), wallpaper: wallpaper, onWallpaper: true)
}

public func plainPreviewPresentationData(_ presentationData: PresentationData, wallpaper: TelegramWallpaper, shade: Int32) -> PresentationData {
    let onWallpaper = plainWallpaperNeedsShade(wallpaper, dark: presentationData.theme.overallDarkAppearance)
    var corners = presentationData.chatBubbleCorners
    corners.bubbleMode = false
    corners.plainOnWallpaper = onWallpaper
    corners.plainShade = onWallpaper ? CGFloat(max(0, min(100, shade))) / 100.0 : 0.0
    let theme = onWallpaper && !presentationData.chatBubbleCorners.plainOnWallpaper ? bubblelessThemeOnWallpaper(presentationData.theme) : presentationData.theme
    return presentationData.withUpdated(theme: theme).withUpdated(chatWallpaper: wallpaper).withChatBubbleCorners(corners)
}
