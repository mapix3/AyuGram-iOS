import Foundation
import UIKit
import XCTest
import Postbox
import TelegramCore
import TelegramUIPreferences
import TelegramPresentationData

/// `resolveChatLook`: the chat screen's rule for a chat's theme and wallpaper, which the profile's chat tabs share.
final class ChatLookTests: XCTestCase {
    private let mediaBox = makeTestMediaBox()
    private let baseTheme = makeDefaultPresentationTheme(reference: .dayClassic, serviceBackgroundColor: nil)

    private func inputs(
        bubbleMode: Bool = true,
        chatThemes: [TelegramTheme] = [],
        chatTheme: ChatTheme? = nil,
        chatWallpaper: TelegramWallpaper? = nil,
        isAccountPeer: Bool = false,
        forcesBubbleFreeMode: Bool = false,
        forcedWallpaper: TelegramWallpaper? = nil,
        themeSettings: PresentationThemeSettings = PresentationThemeSettings.defaultSettings,
        darkAppearancePreview: Bool? = nil,
        hasCustomBackdrop: Bool = false
    ) -> ChatLookInputs {
        let corners = PresentationChatBubbleCorners(mainRadius: 16.0, auxiliaryRadius: 8.0, mergeBubbleCorners: true, bubbleMode: bubbleMode)
        return ChatLookInputs(
            base: ChatLook(theme: self.baseTheme, wallpaper: .color(0xffffff), bubbleCorners: corners),
            autoNightModeTriggered: false,
            themeSettings: themeSettings,
            chatThemes: chatThemes,
            chatTheme: chatTheme,
            chatWallpaper: chatWallpaper,
            chatThemePreview: nil,
            darkAppearancePreview: darkAppearancePreview,
            isAccountPeer: isAccountPeer,
            forcesBubbleFreeMode: forcesBubbleFreeMode,
            forcedTheme: nil,
            forcedWallpaper: forcedWallpaper,
            hasCustomBackdrop: hasCustomBackdrop
        )
    }

    private var homeTheme: TelegramTheme {
        return TelegramTheme(id: 1, accessHash: 0, slug: "home", emoticon: "🏠", title: "Home", file: nil, settings: [TelegramThemeSettings(baseTheme: .classic, accentColor: 0xff0000, outgoingAccentColor: nil, messageColors: [0x00ff00], animateMessageColors: false, wallpaper: .color(0x0000ff))], isCreator: false, isDefault: false, installCount: nil)
    }

    func testTheChatsWallpaperReplacesTheAppsWallpaper() {
        let resolution = resolveChatLook(self.inputs(chatWallpaper: .color(0x123456)), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: ChatLookCache())
        XCTAssertEqual(resolution.look.wallpaper, .color(0x123456))
        XCTAssertTrue(resolution.look.theme === self.baseTheme)
        XCTAssertNil(resolution.chatTheme)
    }

    func testAnEmojiChatThemeBringsItsThemeAndWallpaper() {
        let resolution = resolveChatLook(self.inputs(chatThemes: [self.homeTheme], chatTheme: .emoticon("🏠")), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: ChatLookCache())
        XCTAssertEqual(resolution.chatTheme, .emoticon("🏠"))
        XCTAssertFalse(resolution.look.theme === self.baseTheme)
        XCTAssertEqual(resolution.look.wallpaper, resolution.look.theme.chat.defaultWallpaper)
    }

    func testTheAccountPeerHasNoChatTheme() {
        let resolution = resolveChatLook(self.inputs(chatThemes: [self.homeTheme], chatTheme: .emoticon("🏠"), isAccountPeer: true), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: ChatLookCache())
        XCTAssertTrue(resolution.look.theme === self.baseTheme)
        XCTAssertNil(resolution.chatTheme)
    }

    private func look(_ inputs: ChatLookInputs, cache: ChatLookCache = ChatLookCache()) -> ChatLook {
        return resolveChatLook(inputs, resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: cache).look
    }

    private func plainSettings(_ wallpaper: TelegramWallpaper?, shade: Int32 = 65) -> PresentationThemeSettings {
        var settings = PresentationThemeSettings.defaultSettings
        settings.chatBubbleSettings.bubbleMode = false
        settings.chatBubbleSettings.plainShade = shade
        settings.themeSpecificChatWallpapers[settings.theme.index] = wallpaper
        return settings
    }

    func testWithoutBubblesAndWallpaperTheChatSitsOnThePage() {
        let look = self.look(self.inputs(bubbleMode: false, themeSettings: self.plainSettings(nil)))
        XCTAssertEqual(look.wallpaper, bubblelessChatWallpaper(theme: look.theme))
        XCTAssertFalse(look.bubbleCorners.plainOnWallpaper)
        XCTAssertEqual(look.bubbleCorners.plainShade, 0.0)
    }

    func testWithoutBubblesTheChatsWallpaperStaysWithAShade() {
        let look = self.look(self.inputs(bubbleMode: false, chatWallpaper: .color(0x123456), themeSettings: self.plainSettings(nil, shade: 40)))
        XCTAssertEqual(look.wallpaper, .color(0x123456))
        XCTAssertTrue(look.bubbleCorners.plainOnWallpaper)
        XCTAssertEqual(look.bubbleCorners.plainShade, 0.4, accuracy: 0.001)
        XCTAssertFalse(look.theme === self.baseTheme)
    }

    func testWithoutBubblesTheAppsWallpaperStaysUnlessTheChatHasItsOwn() {
        let settings = self.plainSettings(.color(0x336699))
        XCTAssertEqual(self.look(self.inputs(bubbleMode: false, themeSettings: settings)).wallpaper, .color(0x336699))
        XCTAssertEqual(self.look(self.inputs(bubbleMode: false, chatWallpaper: .color(0x123456), themeSettings: settings)).wallpaper, .color(0x123456))
    }

    func testAWallpaperTheTextReadsOnNeedsNoShade() {
        let look = self.look(self.inputs(bubbleMode: false, chatWallpaper: .color(0xffffff), themeSettings: self.plainSettings(nil)))
        XCTAssertEqual(look.wallpaper, .color(0xffffff))
        XCTAssertFalse(look.bubbleCorners.plainOnWallpaper)
        XCTAssertTrue(plainWallpaperNeedsShade(.color(0xffffff), dark: true))
        XCTAssertFalse(plainWallpaperNeedsShade(.color(0x101010), dark: true))
    }

    func testOurBackdropCountsAsAWallpaper() {
        let look = self.look(self.inputs(bubbleMode: false, themeSettings: self.plainSettings(nil), hasCustomBackdrop: true))
        XCTAssertTrue(look.bubbleCorners.plainOnWallpaper)
        XCTAssertEqual(look.bubbleCorners.plainShade, 0.65, accuracy: 0.001)
    }

    func testAnAgentChatKeepsItsWallpaperAndLosesItsBubbles() {
        var settings = self.plainSettings(.color(0x336699))
        settings.chatBubbleSettings.messageStyle = .automatic
        let automatic = self.look(self.inputs(forcesBubbleFreeMode: true, themeSettings: settings))
        XCTAssertFalse(automatic.bubbleCorners.bubbleMode)
        XCTAssertTrue(automatic.bubbleCorners.plainOnWallpaper)
        XCTAssertEqual(automatic.wallpaper, .color(0x336699))
        settings.chatBubbleSettings.messageStyle = .bubbles
        let bubbles = self.look(self.inputs(forcesBubbleFreeMode: true, themeSettings: settings))
        XCTAssertTrue(bubbles.bubbleCorners.bubbleMode)
        XCTAssertTrue(bubbles.theme === self.baseTheme)
    }

    func testANewShadeMakesANewThemeSoTheChatRedraws() {
        let cache = ChatLookCache()
        var settings = self.plainSettings(.color(0x336699))
        settings.chatBubbleSettings.messageStyle = .automatic
        let first = self.look(self.inputs(forcesBubbleFreeMode: true, themeSettings: settings), cache: cache)
        settings.chatBubbleSettings.plainShade = 20
        let second = self.look(self.inputs(forcesBubbleFreeMode: true, themeSettings: settings), cache: cache)
        XCTAssertFalse(first.theme === second.theme)
        XCTAssertEqual(second.bubbleCorners.plainShade, 0.2, accuracy: 0.001)
    }

    func testAtNightTheDaysPhotoStaysAndItsPatternDoesNot() {
        var settings = self.plainSettings(.image([], WallpaperSettings()))
        XCTAssertEqual(userChatWallpaper(themeSettings: settings, autoNightModeTriggered: true), .image([], WallpaperSettings()))
        settings.themeSpecificChatWallpapers[settings.theme.index] = .color(0x336699)
        XCTAssertNil(userChatWallpaper(themeSettings: settings, autoNightModeTriggered: true))
        settings.themeSpecificChatWallpapers[settings.automaticThemeSwitchSetting.theme.index] = .color(0x101010)
        XCTAssertEqual(userChatWallpaper(themeSettings: settings, autoNightModeTriggered: true), .color(0x101010))
    }

    func testAForcedWallpaperWinsOverTheChatsAndThePage() {
        let resolution = resolveChatLook(self.inputs(bubbleMode: false, chatWallpaper: .color(0x123456), forcedWallpaper: .color(0xabcdef)), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: ChatLookCache())
        XCTAssertEqual(resolution.look.wallpaper, .color(0xabcdef))
    }

    func testAChatForcedIntoTheBubbleFreeModeKeepsOneThemePerSettings() {
        let cache = ChatLookCache()
        let first = resolveChatLook(self.inputs(forcesBubbleFreeMode: true), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: cache)
        let second = resolveChatLook(self.inputs(forcesBubbleFreeMode: true), resources: ChatLookThemeResources(mediaBox: self.mediaBox), cache: cache)
        XCTAssertFalse(first.look.bubbleCorners.bubbleMode)
        XCTAssertTrue(second.look.theme === first.look.theme)
    }

    func testOnlyTheBotIsForcedIntoTheBubbleFreeMode() {
        XCTAssertTrue(chatForcesBubbleFreeMode(peerId: EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(8597026276))))
        XCTAssertFalse(chatForcesBubbleFreeMode(peerId: EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(1))))
        XCTAssertFalse(chatForcesBubbleFreeMode(peerId: nil))
    }
}
