import Foundation
import UIKit
import Display

private final class AyuGramOLEDThemeCache {
    weak var source: PresentationTheme?
    var result: PresentationTheme?
}

private let ayuGramOLEDThemeCache = AyuGramOLEDThemeCache()
private let ayuGramOLEDThemeLock = NSLock()

private func ayuOLEDDarken(_ color: UIColor, _ factor: CGFloat) -> UIColor {
    var red: CGFloat = 0.0
    var green: CGFloat = 0.0
    var blue: CGFloat = 0.0
    var alpha: CGFloat = 0.0
    if !color.getRed(&red, green: &green, blue: &blue, alpha: &alpha) {
        var white: CGFloat = 0.0
        if !color.getWhite(&white, alpha: &alpha) {
            return color
        }
        red = white
        green = white
        blue = white
    }
    return UIColor(red: red * factor, green: green * factor, blue: blue * factor, alpha: alpha)
}

private func ayuOLEDBlack(keepingAlphaOf color: UIColor) -> UIColor {
    var alpha: CGFloat = 1.0
    var white: CGFloat = 0.0
    if !color.getWhite(&white, alpha: &alpha) {
        var red: CGFloat = 0.0
        var green: CGFloat = 0.0
        var blue: CGFloat = 0.0
        if !color.getRed(&red, green: &green, blue: &blue, alpha: &alpha) {
            alpha = 1.0
        }
    }
    return UIColor(white: 0.0, alpha: alpha)
}

public func ayuOLEDAdjustedTheme(_ theme: PresentationTheme) -> PresentationTheme {
    guard AyuGramOLEDMode.isEnabled, theme.overallDarkAppearance else {
        return theme
    }
    ayuGramOLEDThemeLock.lock()
    if let source = ayuGramOLEDThemeCache.source, source === theme, let result = ayuGramOLEDThemeCache.result {
        ayuGramOLEDThemeLock.unlock()
        return result
    }
    ayuGramOLEDThemeLock.unlock()

    let card: CGFloat = 0.55
    let line: CGFloat = 0.7
    let black = UIColor.black

    let list = theme.list.withUpdated(
        blocksBackgroundColor: black,
        modalBlocksBackgroundColor: black,
        plainBackgroundColor: black,
        modalPlainBackgroundColor: black,
        itemBlocksBackgroundColor: ayuOLEDDarken(theme.list.itemBlocksBackgroundColor, card),
        itemModalBlocksBackgroundColor: ayuOLEDDarken(theme.list.itemModalBlocksBackgroundColor, card),
        itemHighlightedBackgroundColor: ayuOLEDDarken(theme.list.itemHighlightedBackgroundColor, 0.75),
        itemBlocksSeparatorColor: ayuOLEDDarken(theme.list.itemBlocksSeparatorColor, line),
        itemPlainSeparatorColor: ayuOLEDDarken(theme.list.itemPlainSeparatorColor, line)
    )

    let chatList = theme.chatList.withUpdated(
        backgroundColor: black,
        itemSeparatorColor: ayuOLEDDarken(theme.chatList.itemSeparatorColor, line),
        itemBackgroundColor: black,
        pinnedItemBackgroundColor: ayuOLEDDarken(theme.chatList.pinnedItemBackgroundColor, card),
        itemHighlightedBackgroundColor: ayuOLEDDarken(theme.chatList.itemHighlightedBackgroundColor, 0.75),
        pinnedItemHighlightedBackgroundColor: ayuOLEDDarken(theme.chatList.pinnedItemHighlightedBackgroundColor, 0.75),
        itemSelectedBackgroundColor: ayuOLEDDarken(theme.chatList.itemSelectedBackgroundColor, 0.75),
        pinnedSearchBarColor: ayuOLEDDarken(theme.chatList.pinnedSearchBarColor, card),
        regularSearchBarColor: ayuOLEDDarken(theme.chatList.regularSearchBarColor, card),
        sectionHeaderFillColor: ayuOLEDDarken(theme.chatList.sectionHeaderFillColor, card)
    )

    let navigationBar = theme.rootController.navigationBar.withUpdated(
        blurredBackgroundColor: ayuOLEDBlack(keepingAlphaOf: theme.rootController.navigationBar.blurredBackgroundColor),
        opaqueBackgroundColor: black,
        separatorColor: ayuOLEDDarken(theme.rootController.navigationBar.separatorColor, line)
    )
    let tabBar = theme.rootController.tabBar.withUpdated(
        backgroundColor: ayuOLEDBlack(keepingAlphaOf: theme.rootController.tabBar.backgroundColor),
        separatorColor: ayuOLEDDarken(theme.rootController.tabBar.separatorColor, line)
    )
    let navigationSearchBar = theme.rootController.navigationSearchBar.withUpdated(
        backgroundColor: black,
        inputFillColor: ayuOLEDDarken(theme.rootController.navigationSearchBar.inputFillColor, card),
        separatorColor: ayuOLEDDarken(theme.rootController.navigationSearchBar.separatorColor, line)
    )
    let rootController = theme.rootController.withUpdated(tabBar: tabBar, navigationBar: navigationBar, navigationSearchBar: navigationSearchBar)

    let actionSheet = theme.actionSheet.withUpdated(
        opaqueItemBackgroundColor: ayuOLEDDarken(theme.actionSheet.opaqueItemBackgroundColor, card),
        itemBackgroundColor: ayuOLEDDarken(theme.actionSheet.itemBackgroundColor, card),
        opaqueItemHighlightedBackgroundColor: ayuOLEDDarken(theme.actionSheet.opaqueItemHighlightedBackgroundColor, 0.75),
        itemHighlightedBackgroundColor: ayuOLEDDarken(theme.actionSheet.itemHighlightedBackgroundColor, 0.75),
        opaqueItemSeparatorColor: ayuOLEDDarken(theme.actionSheet.opaqueItemSeparatorColor, line)
    )

    let contextMenu = theme.contextMenu.withUpdated(
        backgroundColor: ayuOLEDDarken(theme.contextMenu.backgroundColor, card),
        itemSeparatorColor: ayuOLEDDarken(theme.contextMenu.itemSeparatorColor, line),
        sectionSeparatorColor: ayuOLEDDarken(theme.contextMenu.sectionSeparatorColor, card),
        itemBackgroundColor: ayuOLEDDarken(theme.contextMenu.itemBackgroundColor, card),
        itemHighlightedBackgroundColor: ayuOLEDDarken(theme.contextMenu.itemHighlightedBackgroundColor, 0.75)
    )

    let inputPanel = theme.chat.inputPanel.withUpdated(
        panelBackgroundColor: ayuOLEDDarken(theme.chat.inputPanel.panelBackgroundColor, card),
        panelBackgroundColorNoWallpaper: black,
        panelSeparatorColor: ayuOLEDDarken(theme.chat.inputPanel.panelSeparatorColor, line),
        inputBackgroundColor: ayuOLEDDarken(theme.chat.inputPanel.inputBackgroundColor, card)
    )
    let chat = theme.chat.withUpdated(inputPanel: inputPanel)

    let result = PresentationTheme(name: theme.name, index: theme.index, referenceTheme: theme.referenceTheme, overallDarkAppearance: theme.overallDarkAppearance, intro: theme.intro, passcode: theme.passcode, rootController: rootController, list: list, chatList: chatList, chat: chat, actionSheet: actionSheet, contextMenu: contextMenu, inAppNotification: theme.inAppNotification, chart: theme.chart, preview: theme.preview)
    result.forceSync = theme.forceSync
    result.starGift = theme.starGift

    ayuGramOLEDThemeLock.lock()
    ayuGramOLEDThemeCache.source = theme
    ayuGramOLEDThemeCache.result = result
    ayuGramOLEDThemeLock.unlock()
    return result
}
