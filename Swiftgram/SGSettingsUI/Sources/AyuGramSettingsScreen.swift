import Foundation
import UIKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import PresentationDataUtils
import ItemListUI
import PromptUI
import UndoUI
import SGItemListUI
import SGSimpleSettings
import SGStrings
import AyuSpotify
import AyuGramEffects

private enum AyuScreenSection: Int32 {
    case hero, ghost, hide, behavior, content, chats, sending, history, transfer, video, readAll, client, power, powerRules, update, security, support, assistant, donate, pages, other, search, outgoing, playback, messageStyle
}

private enum AyuScreenPage: Equatable {
    case main, privacy, chats, ai, client, security, support, power

    var sections: [AyuScreenSection] {
        switch self {
        case .main:
            if AyuGramLegacySettingsLayout.isEnabled {
                return [.hero, .update] + AyuScreenPage.subpages.flatMap { $0.sections } + [.other]
            }
            return [.hero, .update, .pages, .other]
        case .privacy:
            return [.ghost, .hide, .behavior, .content, .outgoing]
        case .chats:
            return [.chats, .playback, .sending, .history, .transfer, .video, .readAll]
        case .ai:
            return [.assistant]
        case .client:
            return AyuGramLegacySettingsLayout.isEnabled ? [.client, .messageStyle, .power, .powerRules] : [.client, .messageStyle]
        case .power:
            return [.power, .powerRules]
        case .security:
            return [.security]
        case .support:
            return [.support, .donate]
        }
    }

    var titleKey: String {
        switch self {
        case .main:
            return "AyuGram"
        case .privacy:
            return "Ayu.Page.Privacy"
        case .chats:
            return "Ayu.Page.Chats"
        case .ai:
            return "Ayu.AISection"
        case .client:
            return "Ayu.ClientSection"
        case .security:
            return "Ayu.SecuritySection"
        case .support:
            return "Ayu.SupportSection"
        case .power:
            return "Ayu.Power.Section"
        }
    }

    static let subpages: [AyuScreenPage] = [.privacy, .chats, .ai, .client, .security, .support]
}

private enum AyuScreenToggle: Equatable {
    case ghost, read, online, typing, recording, uploading, stories
    case offlineAfterSending, readOnSend, quickToggle
    case ignoreProtection, screenshots, ignoreIOSRestrictions, sensitiveContent, nsfwFilter, loudWarning
    case history, premium
    case scheduleInGhost, disableAds, disableLinkWarning, disableGreeting, dimDeleted, repeatMessage, confirmStickers, confirmGifs, confirmRead, linkedPostMedia, localEdit
    case stripMediaMetadata, randomFileNames, cleanTrackingLinks, blurAppSwitcher, hidePhoneWhileRecording, noVoiceAutoplay, rememberPlaybackSpeed, playerKeepScreenOn, disableHaptics, accentPerAccount, hidePaidReactionGlow, translateInputButton
    case anonymousStats, assistantBubble, disableLiquidGlass, androidInterface, virtualKeyboard, chatCopilot, styleLearning, aiChatCommand, aiSignature
    case server, checkLinks, scriptGuard, sessionGuard, cap60, aiServerHelp, legacyLayout, profileV2, chatListV2, legacyPlayer, lyricsRomanization, appleMusic, musicLinkCards, musicIsland, thermalAdaptive, backgroundPause, heatGuard, powerAll, lowPowerAsHeat
}

private enum AyuScreenLink: Equatable {
    case history, appearance, effects, update, checkUpdates, channel, developer, importChat, silentSending, sessionLog, buildInfo, reportScam, searchEngine, assistant, aiProvider, aiKey, aiModel, donate, aiLanguage, aiPersona, aiStyle, aiChatPrefix, aiTypingSpeed, plugins, supporter, video, profileExtras, deepLinks, hiddenChats, exportSettings, importSettings, ghostExceptions, sendingSettings, swiftgram, swiftgramPro, panels, readAllMessages, chatListLook, fakeLocation, floatingWindow, notificationRules, openById, voiceEffects
    case page(AyuScreenPage)
    case profileDesigner
    case spotify
    case sensitiveContent
}

private enum AyuScreenTint: Equatable {
    case purple, indigo, blue, teal, green, orange, red, pink, gray

    var color: UIColor {
        switch self {
        case .purple: return AyuGramRowColor.purple
        case .indigo: return AyuGramRowColor.indigo
        case .blue: return AyuGramRowColor.blue
        case .teal: return AyuGramRowColor.teal
        case .green: return AyuGramRowColor.green
        case .orange: return AyuGramRowColor.orange
        case .red: return AyuGramRowColor.red
        case .pink: return AyuGramRowColor.pink
        case .gray: return AyuGramRowColor.gray
        }
    }
}

private enum AyuSearchTarget: Equatable {
    case link(AyuScreenLink, row: String?)
    case customIcon
    case sendingRules
    case bioNowPlaying(row: String, fallback: String?)
    case profileExtras(row: String, fallback: String)
    case chatBackground(row: String)
}

private enum AyuScreenPreview: Equatable {
    case deletedEdited(dimmed: Bool)
}

private final class AyuScreenArguments {
    let context: AccountContext
    let toggle: (AyuScreenToggle, Bool) -> Void
    let open: (AyuScreenLink) -> Void
    let rule: (AyuGramPowerRule, Bool) -> Void
    let configureRule: (AyuGramPowerRule) -> Void
    let openFound: (AyuSearchTarget) -> Void
    let openEditedHistory: ([AyuGramHistoryEntry]) -> Void
    let presentInGlobalOverlay: (ViewController) -> Void
    let selectMessageStyle: (PresentationChatMessageStyle) -> Void

    init(context: AccountContext, toggle: @escaping (AyuScreenToggle, Bool) -> Void, open: @escaping (AyuScreenLink) -> Void, rule: @escaping (AyuGramPowerRule, Bool) -> Void, configureRule: @escaping (AyuGramPowerRule) -> Void, openFound: @escaping (AyuSearchTarget) -> Void, openEditedHistory: @escaping ([AyuGramHistoryEntry]) -> Void, presentInGlobalOverlay: @escaping (ViewController) -> Void, selectMessageStyle: @escaping (PresentationChatMessageStyle) -> Void) {
        self.context = context
        self.toggle = toggle
        self.open = open
        self.rule = rule
        self.configureRule = configureRule
        self.openFound = openFound
        self.openEditedHistory = openEditedHistory
        self.presentInGlobalOverlay = presentInGlobalOverlay
        self.selectMessageStyle = selectMessageStyle
    }
}

private enum AyuScreenEntry: ItemListNodeEntry {
    case hero(id: Int, title: String, status: String, detail: String, active: Bool)
    case header(id: Int, section: AyuScreenSection, text: String)
    case toggle(id: Int, section: AyuScreenSection, key: AyuScreenToggle, symbol: String, tint: AyuScreenTint, title: String, subtitle: String?, value: Bool, enabled: Bool)
    case link(id: Int, section: AyuScreenSection, link: AyuScreenLink, symbol: String, tint: AyuScreenTint, title: String, label: String)
    case rule(id: Int, rule: AyuGramPowerRule, symbol: String, tint: AyuScreenTint, title: String, subtitle: String, value: Bool, enabled: Bool)
    case footer(id: Int, section: AyuScreenSection, text: String)
    case preview(id: Int, section: AyuScreenSection, kind: AyuScreenPreview)
    case messageStyle(id: Int, section: AyuScreenSection, title: String, look: PresentationData)
    case foundToggle(id: Int, key: AyuScreenToggle, symbol: String, tint: AyuScreenTint, title: String, detail: String, value: Bool, enabled: Bool, target: AyuSearchTarget)
    case foundRule(id: Int, rule: AyuGramPowerRule, symbol: String, tint: AyuScreenTint, title: String, detail: String, value: Bool, enabled: Bool, target: AyuSearchTarget)
    case found(id: Int, symbol: String, tint: AyuScreenTint, title: String, detail: String, label: String, target: AyuSearchTarget)

    var section: ItemListSectionId {
        switch self {
        case .hero:
            return AyuScreenSection.hero.rawValue
        case let .header(_, section, _), let .footer(_, section, _):
            return section.rawValue
        case let .toggle(_, section, _, _, _, _, _, _, _):
            return section.rawValue
        case let .link(_, section, _, _, _, _, _):
            return section.rawValue
        case .rule:
            return AyuScreenSection.powerRules.rawValue
        case let .preview(_, section, _):
            return section.rawValue
        case let .messageStyle(_, section, _, _):
            return section.rawValue
        case .foundToggle, .foundRule, .found:
            return AyuScreenSection.search.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .hero(id, _, _, _, _), let .header(id, _, _), let .footer(id, _, _):
            return id
        case let .toggle(id, _, _, _, _, _, _, _, _):
            return id
        case let .link(id, _, _, _, _, _, _):
            return id
        case let .rule(id, _, _, _, _, _, _, _):
            return id
        case let .preview(id, _, _):
            return id
        case let .messageStyle(id, _, _, _):
            return id
        case let .foundToggle(id, _, _, _, _, _, _, _, _), let .foundRule(id, _, _, _, _, _, _, _, _):
            return id
        case let .found(id, _, _, _, _, _, _):
            return id
        }
    }

    static func <(lhs: AyuScreenEntry, rhs: AyuScreenEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let arguments = arguments as! AyuScreenArguments
        switch self {
        case let .hero(_, title, status, detail, active):
            return AyuGramSettingsHeroItem(data: presentationData, title: title, status: status, detail: detail, isActive: active, sectionId: self.section)
        case let .header(_, _, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .toggle(_, _, key, symbol, tint, title, subtitle, value, enabled):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuScreenToggleIcon(key, symbol: symbol, tint: tint), title: title, text: subtitle, value: value, enabled: enabled, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.toggle(key, value)
            })
        case let .link(_, _, link, symbol, tint, title, label):
            if case .readAllMessages = link {
                return ItemListActionItem(presentationData: presentationData, systemStyle: .glass, title: title, kind: .destructive, alignment: .natural, sectionId: self.section, style: .blocks, action: {
                    arguments.open(link)
                })
            }
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: ayuScreenLinkIcon(link, symbol: symbol, tint: tint), title: title, label: label, sectionId: self.section, style: .blocks, action: {
                arguments.open(link)
            })
        case let .rule(_, rule, symbol, tint, title, subtitle, value, enabled):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon(symbol, color: tint.color), title: title, text: subtitle, value: value, enabled: enabled, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.rule(rule, value)
            }, longTapAction: {
                arguments.configureRule(rule)
            })
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        case let .preview(_, _, kind):
            switch kind {
            case let .deletedEdited(dimmed):
                return AyuGramDeletedEditedPreviewItem(context: arguments.context, data: presentationData, dimmed: dimmed, sectionId: self.section, openHistory: { records in
                    arguments.openEditedHistory(records)
                }, presentInGlobalOverlay: { controller in
                    arguments.presentInGlobalOverlay(controller)
                })
            }
        case let .messageStyle(_, _, title, look):
            return AyuGramMessageStyleItem(context: arguments.context, data: presentationData, look: look, title: title, sectionId: self.section, selected: { style in
                arguments.selectMessageStyle(style)
            })
        case let .foundToggle(_, key, symbol, tint, title, detail, value, enabled, target):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuScreenToggleIcon(key, symbol: symbol, tint: tint), title: title, text: detail, value: value, enabled: enabled, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.toggle(key, value)
            }, activatedWhileDisabled: {
                arguments.openFound(target)
            }, action: {
                arguments.openFound(target)
            })
        case let .foundRule(_, rule, symbol, tint, title, detail, value, enabled, target):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon(symbol, color: tint.color), title: title, text: detail, value: value, enabled: enabled, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.rule(rule, value)
            }, activatedWhileDisabled: {
                arguments.openFound(target)
            }, action: {
                arguments.openFound(target)
            }, longTapAction: {
                arguments.configureRule(rule)
            })
        case let .found(_, symbol, tint, title, detail, label, target):
            let icon: UIImage
            if case let .link(link, row) = target, row == nil {
                icon = ayuScreenLinkIcon(link, symbol: symbol, tint: tint)
            } else {
                icon = ayuGramRowIcon(symbol, color: tint.color)
            }
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: icon, title: title, label: label, additionalDetailLabel: detail.isEmpty ? nil : detail, additionalDetailLabelMaximumNumberOfLines: detail.contains("\n") ? 0 : 1, sectionId: self.section, style: .blocks, action: {
                arguments.openFound(target)
            })
        }
    }
}

private func ayuScreenToggleIcon(_ key: AyuScreenToggle, symbol: String, tint: AyuScreenTint) -> UIImage {
    if case .premium = key, let image = ayuGramFittedRowImage(PresentationResourcesSettings.premium) {
        return image
    }
    return ayuGramRowIcon(symbol, color: tint.color)
}

private func ayuScreenLinkIcon(_ link: AyuScreenLink, symbol: String, tint: AyuScreenTint) -> UIImage {
    let special: UIImage?
    switch link {
    case .channel:
        special = ayuGramRowImage("AyuUpdatesChannel")
    case .swiftgram:
        special = PresentationResourcesSettings.swiftgram
    case .swiftgramPro:
        special = PresentationResourcesSettings.swiftgramPro
    default:
        special = nil
    }
    return special ?? ayuGramRowIcon(symbol, color: tint.color)
}

private func ayuScreenEntries(page: AyuScreenPage, data: PresentationData, privacy: AyuGramPrivacySettings, extra: AyuGramExtraSettings, client: AyuGramClientSettings, hasAppearance: Bool, update: AyuGramUpdateInfo?) -> [AyuScreenEntry] {
    let all = ayuScreenAllEntries(data: data, privacy: privacy, extra: extra, client: client, hasAppearance: hasAppearance, update: update)
    let sections = Set(page.sections.map { $0.rawValue })
    return all.filter { sections.contains($0.section) }
}

private func ayuScreenPage(for key: AyuScreenToggle, context: AccountContext) -> AyuScreenPage {
    if AyuGramLegacySettingsLayout.isEnabled {
        return .main
    }
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let settings = AyuGramSettings.shared
    let all = ayuScreenAllEntries(data: data, privacy: settings.storedSnapshot, extra: settings.extra, client: settings.client, hasAppearance: ayuGramHasAppearanceEntry, update: nil)
    for page in AyuScreenPage.subpages + [.power] {
        let sections = Set(page.sections.map { $0.rawValue })
        let contains = all.contains(where: { entry in
            if case let .toggle(_, _, entryKey, _, _, _, _, _, _) = entry, entryKey == key {
                return sections.contains(entry.section)
            }
            return false
        })
        if contains {
            return page
        }
    }
    return .main
}

private func ayuScreenAllEntries(data: PresentationData, privacy: AyuGramPrivacySettings, extra: AyuGramExtraSettings, client: AyuGramClientSettings, hasAppearance: Bool, update: AyuGramUpdateInfo?, language: String? = nil, forIndex: Bool = false) -> [AyuScreenEntry] {
    let locale = language ?? data.strings.baseLanguageCode
    func s(_ key: String) -> String {
        return i18n(key, locale)
    }
    let hidden = [privacy.suppressRead, privacy.suppressOnline, privacy.suppressTyping, privacy.suppressRecording, privacy.suppressUploading, privacy.suppressStoryViews]
    let hiddenCount = hidden.filter { $0 }.count
    let ghost = privacy.ghostMode
    var entries: [AyuScreenEntry] = []

    entries.append(.hero(id: 0, title: "AyuGram", status: s(ghost ? "Ayu.HeroGhostOn" : "Ayu.HeroGhostOff"), detail: i18n("Ayu.HeroHidden", locale, "\(hiddenCount)", "\(hidden.count)"), active: ghost || hiddenCount > 0))
    if let update {
        entries.append(.link(id: 50, section: .update, link: .update, symbol: "arrow.down.circle.fill", tint: .green, title: s("Ayu.UpdateAvailable") + " · " + update.version, label: ""))
    }

    let pageItems: [(AyuScreenPage, String, AyuScreenTint, String)] = [
        (.privacy, "eye.slash.fill", .purple, ghost ? s("Ayu.HeroGhostOn") : (hiddenCount > 0 ? "\(hiddenCount)/\(hidden.count)" : "")),
        (.chats, "bubble.left.and.bubble.right.fill", .blue, ""),
        (.ai, "sparkles", .pink, ""),
        (.client, "paintbrush.fill", .orange, ""),
        (.security, "lock.shield.fill", .green, ""),
        (.support, "questionmark.circle.fill", .gray, "")
    ]
    for (index, item) in pageItems.enumerated() {
        entries.append(.link(id: 60 + index, section: .pages, link: .page(item.0), symbol: item.1, tint: item.2, title: s(item.0.titleKey), label: item.3))
    }

    entries.append(.header(id: 80, section: .other, text: s("Ayu.OtherSettings")))
    entries.append(.link(id: 81, section: .other, link: .swiftgram, symbol: "swift", tint: .orange, title: "Swiftgram", label: ""))
    entries.append(.link(id: 82, section: .other, link: .swiftgramPro, symbol: "star.fill", tint: .orange, title: "Swiftgram Pro", label: ""))

    entries.append(.header(id: 100, section: .ghost, text: s("Ayu.Ghost")))
    entries.append(.toggle(id: 110, section: .ghost, key: .ghost, symbol: "eye.slash.fill", tint: .purple, title: s("Ayu.Ghost"), subtitle: s("Ayu.GhostSubtitle"), value: ghost, enabled: true))
    let ghostExceptionCount = AyuGramSettings.shared.ghostExceptions.count
    entries.append(.link(id: 115, section: .ghost, link: .ghostExceptions, symbol: "person.crop.circle.badge.checkmark", tint: .indigo, title: s("Ayu.GhostExceptions.Title"), label: ghostExceptionCount > 0 ? "\(ghostExceptionCount)" : ""))
    entries.append(.footer(id: 120, section: .ghost, text: s("Ayu.GhostFooter")))

    entries.append(.header(id: 200, section: .hide, text: s("Ayu.HideSection")))
    entries.append(.toggle(id: 210, section: .hide, key: .read, symbol: "checkmark.circle.fill", tint: .blue, title: s("Ayu.HideRead"), subtitle: nil, value: privacy.suppressRead, enabled: !ghost))
    entries.append(.toggle(id: 220, section: .hide, key: .online, symbol: "wifi.slash", tint: .green, title: s("Ayu.HideOnline"), subtitle: nil, value: privacy.suppressOnline, enabled: !ghost))
    entries.append(.toggle(id: 230, section: .hide, key: .typing, symbol: "keyboard", tint: .teal, title: s("Ayu.HideTyping"), subtitle: nil, value: privacy.suppressTyping, enabled: !ghost))
    entries.append(.toggle(id: 240, section: .hide, key: .recording, symbol: "mic.slash.fill", tint: .red, title: s("Ayu.HideRecording"), subtitle: nil, value: privacy.suppressRecording, enabled: !ghost))
    entries.append(.toggle(id: 250, section: .hide, key: .uploading, symbol: "icloud.and.arrow.up.fill", tint: .indigo, title: s("Ayu.HideUploading"), subtitle: nil, value: privacy.suppressUploading, enabled: !ghost))
    entries.append(.toggle(id: 260, section: .hide, key: .stories, symbol: "camera.circle.fill", tint: .pink, title: s("Ayu.HideStories"), subtitle: nil, value: privacy.suppressStoryViews, enabled: !ghost))

    entries.append(.header(id: 300, section: .behavior, text: s("Ayu.BehaviorSection")))
    entries.append(.toggle(id: 310, section: .behavior, key: .offlineAfterSending, symbol: "moon.fill", tint: .indigo, title: s("Ayu.OfflineAfterSending"), subtitle: s("Ayu.OfflineAfterSendingInfo"), value: extra.offlineAfterSending, enabled: true))
    entries.append(.toggle(id: 320, section: .behavior, key: .readOnSend, symbol: "arrowshape.turn.up.left.fill", tint: .blue, title: s("Ayu.ReadOnSend"), subtitle: s("Ayu.ReadOnSendInfo"), value: extra.readOnSend, enabled: true))
    entries.append(.footer(id: 340, section: .behavior, text: s("Ayu.QuickToggleInfo")))
    let silentLabels = ["Ayu.SilentNever", "Ayu.SilentInGhost", "Ayu.SilentAlways"]
    entries.append(.link(id: 350, section: .behavior, link: .silentSending, symbol: "bell.slash.fill", tint: .gray, title: s("Ayu.SilentSending"), label: s(silentLabels[Int(max(0, min(2, extra.silentSending)))])))
    entries.append(.link(id: 355, section: .behavior, link: .fakeLocation, symbol: "location.fill", tint: .green, title: s("Ayu.FakeLocation.Title"), label: AyuGramFakeLocation.activePoint != nil ? s("Ayu.FakeLocation.On") : ""))
    entries.append(.link(id: 356, section: .behavior, link: .openById, symbol: "person.text.rectangle.fill", tint: .blue, title: s("Ayu.OpenById.Title"), label: ""))
    entries.append(.toggle(id: 360, section: .behavior, key: .scheduleInGhost, symbol: "clock.badge.checkmark.fill", tint: .teal, title: s("Ayu.ScheduleInGhost"), subtitle: s("Ayu.ScheduleInGhostInfo"), value: extra.scheduleInGhost, enabled: true))

    entries.append(.header(id: 400, section: .content, text: s("Ayu.ContentSection")))
    entries.append(.toggle(id: 410, section: .content, key: .ignoreProtection, symbol: "lock.open.fill", tint: .orange, title: s("Ayu.IgnoreProtection"), subtitle: s("Ayu.IgnoreProtectionInfo"), value: extra.ignoreCopyProtection, enabled: true))
    entries.append(.toggle(id: 420, section: .content, key: .screenshots, symbol: "camera.fill", tint: .gray, title: s("Ayu.AllowScreenshots"), subtitle: s("Ayu.AllowScreenshotsInfo"), value: extra.allowScreenshots, enabled: true))
    entries.append(.toggle(id: 425, section: .content, key: .ignoreIOSRestrictions, symbol: "eye.fill", tint: .blue, title: s("Ayu.IgnoreIOSRestrictions"), subtitle: s("Ayu.IgnoreIOSRestrictionsInfo"), value: extra.ignoreIOSRestrictions, enabled: true))
    entries.append(.toggle(id: 428, section: .content, key: .sensitiveContent, symbol: "exclamationmark.shield.fill", tint: .red, title: s("Ayu.SensitiveContent"), subtitle: nil, value: extra.sensitiveContent, enabled: true))
    entries.append(.toggle(id: 429, section: .content, key: .nsfwFilter, symbol: "eye.trianglebadge.exclamationmark.fill", tint: .pink, title: s("Ayu.NSFWFilter"), subtitle: s("Ayu.NSFWFilterInfo"), value: extra.nsfwFilter, enabled: true))
    entries.append(.toggle(id: 427, section: .content, key: .loudWarning, symbol: "speaker.wave.3.fill", tint: .orange, title: s("Ayu.LoudWarning"), subtitle: s("Ayu.LoudWarningInfo"), value: extra.loudWarning, enabled: true))
    entries.append(.footer(id: 430, section: .content, text: s("Ayu.ContentFooter")))

    entries.append(.header(id: 4301, section: .outgoing, text: s("Ayu.Outgoing.Section")))
    entries.append(.toggle(id: 4302, section: .outgoing, key: .stripMediaMetadata, symbol: "location.slash.fill", tint: .red, title: s("Ayu.StripMetadata"), subtitle: s("Ayu.StripMetadataInfo"), value: extra.stripMediaMetadata, enabled: true))
    entries.append(.toggle(id: 4303, section: .outgoing, key: .randomFileNames, symbol: "shuffle", tint: .indigo, title: s("Ayu.RandomFileNames"), subtitle: s("Ayu.RandomFileNamesInfo"), value: extra.randomFileNames, enabled: true))
    entries.append(.toggle(id: 4304, section: .outgoing, key: .cleanTrackingLinks, symbol: "link.badge.plus", tint: .green, title: s("Ayu.CleanLinks"), subtitle: s("Ayu.CleanLinksInfo"), value: extra.cleanTrackingLinks, enabled: true))
    entries.append(.toggle(id: 4305, section: .outgoing, key: .blurAppSwitcher, symbol: "eye.slash.fill", tint: .gray, title: s("Ayu.BlurSwitcher"), subtitle: s("Ayu.BlurSwitcherInfo"), value: extra.blurAppSwitcher, enabled: true))
    entries.append(.toggle(id: 4307, section: .outgoing, key: .hidePhoneWhileRecording, symbol: "record.circle", tint: .red, title: s("Ayu.HidePhoneRecording"), subtitle: s("Ayu.HidePhoneRecordingInfo"), value: extra.hidePhoneWhileRecording, enabled: true))
    entries.append(.footer(id: 4306, section: .outgoing, text: s("Ayu.Outgoing.Footer")))

    entries.append(.header(id: 431, section: .chats, text: s("Ayu.ChatsSection")))
    entries.append(.toggle(id: 432, section: .chats, key: .disableAds, symbol: "megaphone.fill", tint: .orange, title: s("Ayu.DisableAds"), subtitle: nil, value: extra.disableAds, enabled: true))
    entries.append(.toggle(id: 433, section: .chats, key: .disableLinkWarning, symbol: "link", tint: .blue, title: s("Ayu.DisableLinkWarning"), subtitle: nil, value: extra.disableLinkWarning, enabled: true))
    entries.append(.toggle(id: 434, section: .chats, key: .disableGreeting, symbol: "hand.wave.fill", tint: .green, title: s("Ayu.DisableGreeting"), subtitle: nil, value: extra.disableGreetingSticker, enabled: true))
    entries.append(.toggle(id: 435, section: .chats, key: .dimDeleted, symbol: "circle.lefthalf.filled", tint: .red, title: s("Ayu.DimDeleted"), subtitle: nil, value: extra.dimDeletedMessages, enabled: true))
    entries.append(.toggle(id: 436, section: .chats, key: .repeatMessage, symbol: "arrow.2.squarepath", tint: .indigo, title: s("Ayu.RepeatMessage"), subtitle: nil, value: extra.repeatMessage, enabled: true))
    entries.append(.toggle(id: 437, section: .chats, key: .confirmStickers, symbol: "face.smiling.inverse", tint: .pink, title: s("Ayu.ConfirmStickers"), subtitle: nil, value: extra.confirmStickers, enabled: true))
    entries.append(.toggle(id: 438, section: .chats, key: .confirmGifs, symbol: "play.rectangle.fill", tint: .purple, title: s("Ayu.ConfirmGifs"), subtitle: nil, value: extra.confirmGifs, enabled: true))
    entries.append(.toggle(id: 4384, section: .chats, key: .linkedPostMedia, symbol: "photo.on.rectangle", tint: .blue, title: s("Ayu.LinkedPostMedia"), subtitle: s("Ayu.LinkedPostMediaInfo"), value: extra.linkedPostMedia, enabled: true))
    entries.append(.toggle(id: 4388, section: .chats, key: .localEdit, symbol: "pencil.and.outline", tint: .teal, title: s("Ayu.LocalEdit"), subtitle: s("Ayu.LocalEditInfo"), value: extra.localEdit, enabled: true))
    entries.append(.link(id: 4387, section: .chats, link: .voiceEffects, symbol: "waveform", tint: .orange, title: s("Ayu.VoiceFx.Title"), label: ""))
    entries.append(.link(id: 4385, section: .chats, link: .floatingWindow, symbol: "pip.fill", tint: .blue, title: s("Ayu.Floating.Title"), label: s(AyuGramFloatingCorner.current.titleKey)))
    let notifyRules = AyuGramNotificationRules.current
    entries.append(.link(id: 4386, section: .chats, link: .notificationRules, symbol: "bell.badge.fill", tint: .red, title: s("Ayu.NotifyRules.Title"), label: notifyRules.quietHours || notifyRules.keywordFilter || notifyRules.alertsEnabled ? s("Ayu.NotifyRules.On") : ""))
    entries.append(.footer(id: 439, section: .chats, text: s("Ayu.LocalOnly")))

    entries.append(.header(id: 4391, section: .playback, text: s("Ayu.Playback.Section")))
    entries.append(.toggle(id: 4392, section: .playback, key: .noVoiceAutoplay, symbol: "waveform.slash", tint: .orange, title: s("Ayu.NoVoiceAutoplay"), subtitle: s("Ayu.NoVoiceAutoplayInfo"), value: extra.noVoiceAutoplay, enabled: true))
    entries.append(.toggle(id: 4393, section: .playback, key: .rememberPlaybackSpeed, symbol: "gauge.with.dots.needle.67percent", tint: .blue, title: s("Ayu.RememberSpeed"), subtitle: s("Ayu.RememberSpeedInfo"), value: extra.rememberPlaybackSpeed, enabled: true))
    entries.append(.toggle(id: 4394, section: .playback, key: .playerKeepScreenOn, symbol: "sun.max.fill", tint: .orange, title: s("Ayu.PlayerScreenOn"), subtitle: s("Ayu.PlayerScreenOnInfo"), value: extra.playerKeepScreenOn, enabled: true))
    entries.append(.footer(id: 4395, section: .playback, text: s("Ayu.LocalOnly")))

    let ai = AyuGramAssistantConfig.current
    entries.append(.header(id: 440, section: .assistant, text: s("Ayu.AISection")))
    entries.append(.link(id: 441, section: .assistant, link: .searchEngine, symbol: "magnifyingglass", tint: .blue, title: s("Ayu.SearchEngine"), label: AyuGramSearchEngine.current.title))
    entries.append(.link(id: 442, section: .assistant, link: .assistant, symbol: "sparkles", tint: .purple, title: s("Ayu.Assistant"), label: ""))
    entries.append(.toggle(id: 447, section: .assistant, key: .assistantBubble, symbol: "bubble.left.and.bubble.right.fill", tint: .pink, title: s("Ayu.AIBubble"), subtitle: nil, value: extra.assistantBubble, enabled: true))
    entries.append(.toggle(id: 449, section: .assistant, key: .chatCopilot, symbol: "cloud.fill", tint: .blue, title: s("Ayu.CopilotToggle"), subtitle: nil, value: extra.chatCopilot, enabled: true))
    entries.append(.link(id: 443, section: .assistant, link: .aiProvider, symbol: "server.rack", tint: .teal, title: s("Ayu.AIProvider"), label: ai.provider.title))
    entries.append(.link(id: 444, section: .assistant, link: .aiKey, symbol: "key.fill", tint: .orange, title: s("Ayu.AIKey"), label: ai.key.isEmpty ? s("Ayu.AIKeyNone") : "••••"))
    entries.append(.link(id: 445, section: .assistant, link: .aiModel, symbol: "cpu", tint: .indigo, title: s("Ayu.AIModel"), label: ai.model))
    entries.append(.link(id: 446, section: .assistant, link: .aiLanguage, symbol: "globe", tint: .green, title: s("Ayu.AILanguage"), label: AyuGramAssistantPreferences.language.isEmpty ? s("Ayu.AILanguageAuto") : AyuGramAssistantPreferences.language))
    entries.append(.link(id: 450, section: .assistant, link: .aiPersona, symbol: "person.fill", tint: .purple, title: s("Ayu.AIPersona"), label: AyuGramAssistantPreferences.persona.isEmpty ? "" : "✓"))
    entries.append(.toggle(id: 451, section: .assistant, key: .styleLearning, symbol: "text.bubble.fill", tint: .orange, title: s("Ayu.AIStyleLearn"), subtitle: s("Ayu.AIStyleLearnInfo"), value: AyuGramStyleLearning.enabled, enabled: true))
    entries.append(.link(id: 452, section: .assistant, link: .aiStyle, symbol: "signature", tint: .pink, title: s("Ayu.AIStyle"), label: AyuGramStyleLearning.notes.isEmpty ? "\(AyuGramStyleLearning.samples.count)" : "✓"))
    entries.append(.toggle(id: 453, section: .assistant, key: .aiChatCommand, symbol: "terminal.fill", tint: .purple, title: s("Ayu.AIChatCommand"), subtitle: s("Ayu.AIChatCommandInfo"), value: AyuGramAIStreamSettings.chatCommandEnabled, enabled: true))
    entries.append(.link(id: 454, section: .assistant, link: .aiChatPrefix, symbol: "command", tint: .indigo, title: s("Ayu.AIChatPrefix"), label: AyuGramAIStreamSettings.chatCommandPrefix))
    entries.append(.toggle(id: 455, section: .assistant, key: .aiSignature, symbol: "sparkles", tint: .teal, title: s("Ayu.AISignature"), subtitle: "✨ AyuGram AI", value: AyuGramAIStreamSettings.signatureEnabled, enabled: true))
    let speedKeys = ["Ayu.AITypingSpeedFast", "Ayu.AITypingSpeedNormal", "Ayu.AITypingSpeedSlow"]
    let speedLabel = s(speedKeys[Int(AyuGramAIStreamSettings.typingSpeed)])
    entries.append(.link(id: 456, section: .assistant, link: .aiTypingSpeed, symbol: "gauge.medium", tint: .blue, title: s("Ayu.AITypingSpeed"), label: speedLabel))
    entries.append(.toggle(id: 4479, section: .assistant, key: .aiServerHelp, symbol: "server.rack", tint: .gray, title: s("Ayu.AIServerHelp"), subtitle: s("Ayu.AIServerHelpInfo"), value: AyuGramAssistantPreferences.serverHelp, enabled: AyuGramServer.isEnabled))
    entries.append(.footer(id: 448, section: .assistant, text: s("Ayu.AIFooter")))

    entries.append(.link(id: 490, section: .sending, link: .sendingSettings, symbol: "paperplane.fill", tint: .blue, title: s("Ayu.Sending.Title"), label: ""))
    entries.append(.footer(id: 491, section: .sending, text: s("Ayu.Sending.LinkInfo")))
    entries.append(.header(id: 500, section: .history, text: s("Ayu.History")))
    entries.append(.preview(id: 505, section: .history, kind: .deletedEdited(dimmed: extra.dimDeletedMessages)))
    entries.append(.toggle(id: 510, section: .history, key: .history, symbol: "clock.arrow.circlepath", tint: .teal, title: s("Ayu.History"), subtitle: nil, value: privacy.messageHistory, enabled: true))
    entries.append(.link(id: 520, section: .history, link: .history, symbol: "trash.fill", tint: .red, title: s("Ayu.ViewDeleted"), label: ""))

    entries.append(.header(id: 550, section: .transfer, text: s("Ayu.ChatTransferSection")))
    entries.append(.link(id: 560, section: .transfer, link: .importChat, symbol: "square.and.arrow.down.fill", tint: .green, title: s("Ayu.ImportChat"), label: ""))
    entries.append(.footer(id: 570, section: .transfer, text: s("Ayu.ImportChatFooter")))

    entries.append(.header(id: 580, section: .video, text: s("Ayu.Video.Section")))
    entries.append(.link(id: 585, section: .video, link: .video, symbol: "video.fill", tint: .orange, title: s("Ayu.Video.Title"), label: ""))
    entries.append(.footer(id: 590, section: .video, text: s("Ayu.Video.SectionFooter")))
    entries.append(.link(id: 595, section: .readAll, link: .readAllMessages, symbol: "envelope.open.fill", tint: .red, title: s("Ayu.ReadAll.Title"), label: ""))
    entries.append(.footer(id: 596, section: .readAll, text: s("Ayu.ReadAll.Footer")))

    entries.append(.header(id: 600, section: .client, text: s("Ayu.ClientSection")))
    entries.append(.link(id: 605, section: .client, link: .supporter, symbol: "heart.circle.fill", tint: .red, title: s("Ayu.SupporterBadge"), label: ""))
    entries.append(.toggle(id: 610, section: .client, key: .premium, symbol: "star.fill", tint: .purple, title: s("Ayu.LocalPremium"), subtitle: s("Ayu.LocalPremiumInfo"), value: client.localPremium, enabled: true))
    entries.append(.link(id: 615, section: .client, link: .effects, symbol: "sparkles", tint: .purple, title: s("Ayu.Effects.Title"), label: ""))
    entries.append(.link(id: 616, section: .client, link: .plugins, symbol: "puzzlepiece.extension.fill", tint: .green, title: s("Ayu.Plugins.Title"), label: AyuGramPluginManager.shared.plugins.isEmpty ? "" : "\(AyuGramPluginManager.shared.plugins.filter { $0.enabled }.count)"))
    entries.append(.link(id: 617, section: .client, link: .profileExtras, symbol: "person.crop.circle.badge.plus", tint: .blue, title: s("Ayu.ProfileExtras.Title"), label: ""))
    entries.append(.link(id: 619, section: .client, link: .panels, symbol: "dock.rectangle", tint: .indigo, title: s("Ayu.Panels.Title"), label: ""))
    if hasAppearance {
        entries.append(.link(id: 6195, section: .client, link: .chatListLook, symbol: "list.bullet.rectangle.portrait.fill", tint: .teal, title: s("Ayu.ChatList.Title"), label: ""))
    }
    entries.append(.link(id: 618, section: .client, link: .profileDesigner, symbol: "square.on.square.dashed", tint: .purple, title: s("Ayu.Designer.Title"), label: ""))
    if hasAppearance {
        entries.append(.link(id: 620, section: .client, link: .appearance, symbol: "paintbrush.fill", tint: .pink, title: data.strings.Appearance_Title, label: ""))
        entries.append(.toggle(id: 630, section: .client, key: .disableLiquidGlass, symbol: "drop.fill", tint: .teal, title: s("Ayu.DisableLiquidGlass"), subtitle: s("Ayu.DisableLiquidGlassInfo") + (extra.disableLiquidGlass != AyuLegacyUI.isEnabled ? "\n" + s("Ayu.RestartPending") : ""), value: extra.disableLiquidGlass, enabled: true))
        if extra.disableLiquidGlass || forIndex {
            entries.append(.toggle(id: 631, section: .client, key: .virtualKeyboard, symbol: "keyboard.fill", tint: .gray, title: s("Ayu.VirtualKeyboard"), subtitle: s("Ayu.VirtualKeyboardInfo") + (AyuLegacyUI.isEnabled ? "" : "\n" + s("Ayu.RestartPending")), value: extra.virtualKeyboard, enabled: extra.disableLiquidGlass))
        }
    }
    entries.append(.toggle(id: 635, section: .client, key: .legacyLayout, symbol: "list.bullet.rectangle.fill", tint: .gray, title: s("Ayu.LegacyLayout"), subtitle: s("Ayu.LegacyLayoutInfo") + (AyuGramLegacySettingsLayout.isEnabledOnNextLaunch != AyuGramLegacySettingsLayout.isEnabled ? "\n" + s("Ayu.RestartPending") : ""), value: AyuGramLegacySettingsLayout.isEnabledOnNextLaunch, enabled: true))
    entries.append(.toggle(id: 636, section: .client, key: .profileV2, symbol: "person.crop.rectangle.fill", tint: .blue, title: s("Ayu.ProfileV2"), subtitle: s("Ayu.ProfileV2Info"), value: extra.profileV2, enabled: true))
    entries.append(.toggle(id: 637, section: .client, key: .chatListV2, symbol: "bubble.left.and.text.bubble.right.fill", tint: .indigo, title: s("Ayu.ChatListV2"), subtitle: s("Ayu.ChatListV2Info") + (extra.chatListV2 != AyuGramSettings.chatListV2AtLaunch ? "\n" + s("Ayu.RestartPending") : ""), value: extra.chatListV2, enabled: true))
    entries.append(.header(id: 6371, section: .messageStyle, text: s("Ayu.MessageStyle")))
    entries.append(.messageStyle(id: 6372, section: .messageStyle, title: s("Ayu.MessageStyle"), look: data))
    entries.append(.footer(id: 6373, section: .messageStyle, text: s(AyuGramMessageStyle.current(data).ayuInfoKey)))
    if AyuSpotify.shared.isAvailable {
        entries.append(.link(id: 639, section: .client, link: .spotify, symbol: "dot.radiowaves.left.and.right", tint: .green, title: s("Ayu.Spotify.Title"), label: ayuGramSpotifyStatusText(locale: data.strings.baseLanguageCode)))
        entries.append(.toggle(id: 642, section: .client, key: .appleMusic, symbol: "music.note.list", tint: .red, title: s("Ayu.AppleMusic"), subtitle: s(AyuSpotify.shared.isAppleMusicDenied ? "Ayu.AppleMusicDenied" : "Ayu.AppleMusicInfo"), value: AyuSpotify.shared.isAppleMusicEnabled && !AyuSpotify.shared.isAppleMusicDenied, enabled: true))
    }
    entries.append(.toggle(id: 638, section: .client, key: .legacyPlayer, symbol: "music.note", tint: .pink, title: s("Ayu.LegacyPlayer"), subtitle: s("Ayu.LegacyPlayerInfo"), value: extra.legacyPlayer, enabled: true))
    entries.append(.toggle(id: 641, section: .client, key: .lyricsRomanization, symbol: "character.textbox", tint: .purple, title: s("Ayu.LyricsRomanization"), subtitle: s("Ayu.LyricsRomanizationInfo"), value: extra.lyricsRomanization, enabled: true))
    entries.append(.toggle(id: 643, section: .client, key: .musicLinkCards, symbol: "music.note.list", tint: .pink, title: s("Ayu.MusicLinkCards"), subtitle: s("Ayu.MusicLinkCardsInfo"), value: extra.musicLinkCards, enabled: true))
    entries.append(.toggle(id: 6441, section: .client, key: .disableHaptics, symbol: "iphone.slash", tint: .gray, title: s("Ayu.DisableHaptics"), subtitle: s("Ayu.DisableHapticsInfo"), value: extra.disableHaptics, enabled: true))
    entries.append(.toggle(id: 6442, section: .client, key: .accentPerAccount, symbol: "paintpalette.fill", tint: .purple, title: s("Ayu.AccentPerAccount"), subtitle: s("Ayu.AccentPerAccountInfo"), value: extra.accentPerAccount, enabled: true))
    entries.append(.toggle(id: 6443, section: .client, key: .hidePaidReactionGlow, symbol: "star.slash.fill", tint: .orange, title: s("Ayu.HidePaidGlow"), subtitle: s("Ayu.HidePaidGlowInfo"), value: extra.hidePaidReactionGlow, enabled: true))
    entries.append(.toggle(id: 6444, section: .client, key: .translateInputButton, symbol: "globe", tint: .blue, title: s("Ayu.TranslateButton"), subtitle: s("Ayu.TranslateButtonInfo"), value: extra.translateInputButton, enabled: true))
    entries.append(.toggle(id: 644, section: .client, key: .musicIsland, symbol: "waveform.circle.fill", tint: .indigo, title: s("Ayu.MusicIsland"), subtitle: s("Ayu.MusicIslandInfo"), value: extra.musicIsland, enabled: true))
    entries.append(.footer(id: 650, section: .client, text: s("Ayu.LocalOnly")))
    if !AyuGramLegacySettingsLayout.isEnabled {
        entries.append(.link(id: 648, section: .client, link: .page(.power), symbol: "battery.100percent", tint: .green, title: s("Ayu.Power.Section"), label: ""))
    } else {
        entries.append(.header(id: 6600, section: .power, text: s("Ayu.Power.Section")))
    }
    let powerAll = AyuGramPower.thermalAdaptive && AyuGramPower.allRulesEnabled && AyuGramPower.backgroundPause && AyuGramPower.heatGuard && (UIScreen.main.maximumFramesPerSecond <= 60 || AyuGramPower.cap60)
    entries.append(.toggle(id: 6601, section: .power, key: .powerAll, symbol: "bolt.shield.fill", tint: .green, title: s("Ayu.Power.All"), subtitle: s("Ayu.Power.AllInfo"), value: powerAll, enabled: true))
    if UIScreen.main.maximumFramesPerSecond > 60 {
        entries.append(.toggle(id: 6602, section: .power, key: .cap60, symbol: "battery.75percent", tint: .green, title: s("Ayu.Power.Cap60"), subtitle: s("Ayu.Power.Cap60Info"), value: AyuGramPower.cap60, enabled: true))
    }
    entries.append(.toggle(id: 6603, section: .power, key: .thermalAdaptive, symbol: "thermometer.medium", tint: .orange, title: s("Ayu.Power.Thermal"), subtitle: s("Ayu.Power.ThermalInfo"), value: AyuGramPower.thermalAdaptive, enabled: true))
    entries.append(.toggle(id: 6604, section: .power, key: .backgroundPause, symbol: "pause.circle.fill", tint: .blue, title: s("Ayu.Power.BackgroundPause"), subtitle: s("Ayu.Power.BackgroundPauseInfo"), value: AyuGramPower.backgroundPause, enabled: true))
    entries.append(.toggle(id: 6605, section: .power, key: .heatGuard, symbol: "flame.fill", tint: .red, title: s("Ayu.Power.HeatGuard"), subtitle: s("Ayu.Power.HeatGuardInfo"), value: AyuGramPower.heatGuard, enabled: true))
    entries.append(.header(id: 6620, section: .powerRules, text: s("Ayu.Power.Rules.Header")))
    let rulesEnabled = AyuGramPower.thermalAdaptive
    for (index, rule) in AyuGramPowerRule.allCases.enumerated() {
        let config = AyuGramPower.rule(rule)
        let meta = ayuPowerRuleMeta(rule)
        let subtitle = s(meta.infoKey) + "\n" + ayuPowerRuleSummary(rule, config: config, locale: data.strings.baseLanguageCode)
        entries.append(.rule(id: 6621 + index, rule: rule, symbol: meta.symbol, tint: meta.tint, title: s(meta.titleKey), subtitle: subtitle, value: config.enabled, enabled: rulesEnabled))
    }
    entries.append(.toggle(id: 6650, section: .powerRules, key: .lowPowerAsHeat, symbol: "battery.25percent", tint: .orange, title: s("Ayu.Power.LowPowerAsHeat"), subtitle: s("Ayu.Power.LowPowerAsHeatInfo"), value: AyuGramPower.lowPowerAsHeat, enabled: rulesEnabled))
    entries.append(.footer(id: 6651, section: .powerRules, text: s(rulesEnabled ? "Ayu.Power.Rules.Info" : "Ayu.Power.Rules.Disabled")))

    let security = AyuGramSecurity.shared
    entries.append(.header(id: 690, section: .security, text: s("Ayu.SecuritySection")))
    entries.append(.link(id: 691, section: .security, link: .buildInfo, symbol: security.status == .official ? "checkmark.shield.fill" : "exclamationmark.shield.fill", tint: security.status == .official ? .green : (security.status == .modified ? .red : .gray), title: s("Ayu.BuildStatus"), label: ayuGramBuildStatusTitle(security.status, locale: data.strings.baseLanguageCode)))
    let server = AyuGramServer.isEnabled
    entries.append(.toggle(id: 692, section: .security, key: .server, symbol: "network", tint: .blue, title: s("Ayu.Server.Title"), subtitle: s(server ? "Ayu.Server.Info" : "Ayu.Server.InfoOff"), value: AyuGramServerSwitch.shown, enabled: true))
    entries.append(.toggle(id: 693, section: .security, key: .checkLinks, symbol: "link.badge.plus", tint: .red, title: s("Ayu.Guard.CheckLinks"), subtitle: s("Ayu.Guard.CheckLinksInfo"), value: server && AyuGramLinkSafety.checkLinks, enabled: server))
    let vulnerable = AyuGramLinkSafety.isVulnerableSystem
    entries.append(.toggle(id: 694, section: .security, key: .scriptGuard, symbol: vulnerable ? "exclamationmark.triangle.fill" : "checkmark.shield.fill", tint: vulnerable ? .red : .green, title: s("Ayu.Guard.Script"), subtitle: i18n(vulnerable ? "Ayu.Guard.ScriptVulnerable" : "Ayu.Guard.ScriptSafe", data.strings.baseLanguageCode, AyuGramLinkSafety.systemVersionText), value: AyuGramLinkSafety.scriptGuard, enabled: true))
    entries.append(.toggle(id: 695, section: .security, key: .sessionGuard, symbol: "person.badge.key.fill", tint: .orange, title: s("Ayu.Guard.Session"), subtitle: s("Ayu.Guard.SessionInfo"), value: server && AyuGramLinkSafety.sessionGuard, enabled: server))
    entries.append(.link(id: 696, section: .security, link: .hiddenChats, symbol: "eye.slash.fill", tint: .gray, title: s("Ayu.Hidden.Title"), label: ""))
    entries.append(.toggle(id: 697, section: .security, key: .anonymousStats, symbol: "chart.bar.fill", tint: .indigo, title: s("Ayu.AnonymousStats"), subtitle: nil, value: server && extra.anonymousStats, enabled: server))
    entries.append(.footer(id: 698, section: .security, text: s("Ayu.AnonymousStatsInfo")))

    entries.append(.header(id: 700, section: .support, text: s("Ayu.SupportSection")))
    entries.append(.link(id: 710, section: .support, link: .channel, symbol: "paperplane.fill", tint: .blue, title: s("Ayu.SupportChannel"), label: ""))
    entries.append(.link(id: 720, section: .support, link: .developer, symbol: "person.crop.circle.fill", tint: .purple, title: s("Ayu.SupportDeveloper"), label: ""))
    entries.append(.link(id: 730, section: .support, link: .sessionLog, symbol: "doc.text.fill", tint: .gray, title: s("Ayu.SessionLog"), label: ""))
    entries.append(.link(id: 732, section: .support, link: .exportSettings, symbol: "square.and.arrow.up.fill", tint: .green, title: s("Ayu.Settings.Export"), label: ""))
    entries.append(.link(id: 733, section: .support, link: .importSettings, symbol: "square.and.arrow.down.fill", tint: .orange, title: s("Ayu.Settings.Import"), label: ""))
    entries.append(.link(id: 735, section: .support, link: .deepLinks, symbol: "link.circle.fill", tint: .teal, title: s("Ayu.DeepLink.Title"), label: ""))
    entries.append(.link(id: 740, section: .support, link: .checkUpdates, symbol: "arrow.triangle.2.circlepath", tint: .gray, title: s("Ayu.CheckUpdates"), label: ""))

    entries.append(.header(id: 800, section: .donate, text: s("Ayu.DonateSection")))
    entries.append(.link(id: 810, section: .donate, link: .donate, symbol: "heart.fill", tint: .pink, title: s("Ayu.Donate"), label: ""))
    entries.append(.footer(id: 820, section: .donate, text: s("Ayu.DonateFooter")))
    return entries
}

private func ayuScreenApplyToggle(context: AccountContext, key: AyuScreenToggle, value: Bool, present: @escaping (ViewController) -> Void) {
    let settings = AyuGramSettings.shared
    switch key {
    case .ghost: settings.update { $0.ghostMode = value }
    case .read: settings.update { $0.antiRead = value }
    case .online: settings.update { $0.antiOnline = value }
    case .typing: settings.update { $0.antiTyping = value }
    case .recording: settings.update { $0.antiRecording = value }
    case .uploading: settings.update { $0.antiUploading = value }
    case .stories: settings.update { $0.storyPrivacy = value }
    case .history: settings.update { $0.messageHistory = value }
    case .offlineAfterSending: settings.updateExtra { $0.offlineAfterSending = value }
    case .readOnSend: settings.updateExtra { $0.readOnSend = value }
    case .quickToggle: settings.updateExtra { $0.ghostQuickToggle = value }
    case .ignoreProtection: settings.updateExtra { $0.ignoreCopyProtection = value }
    case .screenshots: settings.updateExtra { $0.allowScreenshots = value }
    case .nsfwFilter: settings.updateExtra { $0.nsfwFilter = value }
    case .loudWarning: settings.updateExtra { $0.loudWarning = value }
    case .sensitiveContent:
        let locale = context.sharedContext.currentPresentationData.with { $0 }.strings.baseLanguageCode
        let _ = (contentSettingsConfiguration(network: context.account.network)
        |> deliverOnMainQueue).startStandalone(next: { config in
            guard config.canAdjustSensitiveContent else {
                settings.updateExtra { $0.sensitiveContent = config.sensitiveContentEnabled }
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.SensitiveContentUnavailable", locale), present: present)
                return
            }
            settings.updateExtra { $0.sensitiveContent = value }
            let _ = (updateRemoteContentSettingsConfiguration(postbox: context.account.postbox, network: context.account.network, sensitiveContentEnabled: value)
            |> deliverOnMainQueue).startStandalone(completed: {
                ayuHiddenSettingsToast(context: context, text: i18n(value ? "Ayu.SensitiveContentEnabled" : "Ayu.SensitiveContentDisabled", locale), present: present)
            })
        })
    case .ignoreIOSRestrictions: settings.updateExtra { $0.ignoreIOSRestrictions = value }
    case .premium: settings.updateClient { $0.localPremium = value }
    case .scheduleInGhost: settings.updateExtra { $0.scheduleInGhost = value }
    case .disableAds: settings.updateExtra { $0.disableAds = value }
    case .disableLinkWarning: settings.updateExtra { $0.disableLinkWarning = value }
    case .disableGreeting: settings.updateExtra { $0.disableGreetingSticker = value }
    case .dimDeleted: settings.updateExtra { $0.dimDeletedMessages = value }
    case .repeatMessage: settings.updateExtra { $0.repeatMessage = value }
    case .confirmStickers: settings.updateExtra { $0.confirmStickers = value }
    case .confirmGifs: settings.updateExtra { $0.confirmGifs = value }
    case .linkedPostMedia: settings.updateExtra { $0.linkedPostMedia = value }
    case .localEdit: settings.updateExtra { $0.localEdit = value }
    case .stripMediaMetadata: settings.updateExtra { $0.stripMediaMetadata = value }
    case .randomFileNames: settings.updateExtra { $0.randomFileNames = value }
    case .cleanTrackingLinks: settings.updateExtra { $0.cleanTrackingLinks = value }
    case .blurAppSwitcher: settings.updateExtra { $0.blurAppSwitcher = value }
    case .hidePhoneWhileRecording: settings.updateExtra { $0.hidePhoneWhileRecording = value }
    case .noVoiceAutoplay: settings.updateExtra { $0.noVoiceAutoplay = value }
    case .rememberPlaybackSpeed: settings.updateExtra { $0.rememberPlaybackSpeed = value }
    case .playerKeepScreenOn: settings.updateExtra { $0.playerKeepScreenOn = value }
    case .disableHaptics: settings.updateExtra { $0.disableHaptics = value }
    case .accentPerAccount: settings.updateExtra { $0.accentPerAccount = value }
    case .hidePaidReactionGlow: settings.updateExtra { $0.hidePaidReactionGlow = value }
    case .translateInputButton: settings.updateExtra { $0.translateInputButton = value }
    case .confirmRead: settings.updateExtra { $0.confirmReadReceipt = value }
    case .anonymousStats: settings.updateExtra { $0.anonymousStats = value }
    case .server: AyuGramServerSwitch.set(context: context, value: value, present: present)
    case .checkLinks: AyuGramLinkSafety.checkLinks = value
    case .powerAll:
        if UIScreen.main.maximumFramesPerSecond > 60 {
            AyuGramPower.cap60 = value
        }
        AyuGramPower.thermalAdaptive = value
        AyuGramPower.setAllRulesEnabled(value)
        AyuGramPower.backgroundPause = value
        AyuGramPower.heatGuard = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .cap60:
        AyuGramPower.cap60 = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .thermalAdaptive:
        AyuGramPower.thermalAdaptive = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .backgroundPause:
        AyuGramPower.backgroundPause = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .heatGuard:
        AyuGramPower.heatGuard = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .lowPowerAsHeat:
        AyuGramPower.lowPowerAsHeat = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    case .scriptGuard: AyuGramLinkSafety.scriptGuard = value
    case .sessionGuard: AyuGramLinkSafety.sessionGuard = value
    case .assistantBubble: settings.updateExtra { $0.assistantBubble = value }
    case .chatCopilot: settings.updateExtra { $0.chatCopilot = value }
    case .styleLearning: AyuGramStyleLearning.enabled = value
    case .aiChatCommand: AyuGramAIStreamSettings.chatCommandEnabled = value
    case .aiSignature: AyuGramAIStreamSettings.signatureEnabled = value
    case .aiServerHelp: AyuGramAssistantPreferences.serverHelp = value
    case .legacyLayout:
        AyuGramLegacySettingsLayout.isEnabledOnNextLaunch = value
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let lang = data.strings.baseLanguageCode
        if value != AyuGramLegacySettingsLayout.isEnabled {
            present(textAlertController(context: context, title: i18n("Common.RestartRequired", lang), text: i18n("Ayu.RestartToApply", lang), actions: [
                TextAlertAction(type: .genericAction, title: i18n("Ayu.Later", lang), action: {}),
                TextAlertAction(type: .defaultAction, title: i18n("Common.RestartNow", lang), action: {
                    exit(0)
                })
            ]))
        }
    case .profileV2:
        settings.updateExtra { $0.profileV2 = value }
    case .legacyPlayer:
        settings.updateExtra { $0.legacyPlayer = value }
    case .lyricsRomanization:
        settings.updateExtra { $0.lyricsRomanization = value }
    case .musicLinkCards:
        settings.updateExtra { $0.musicLinkCards = value }
    case .musicIsland:
        settings.updateExtra { $0.musicIsland = value }
    case .appleMusic:
        AyuSpotify.shared.isAppleMusicEnabled = value
    case .chatListV2:
        settings.updateExtra { $0.chatListV2 = value }
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let lang = data.strings.baseLanguageCode
        if value != AyuGramSettings.chatListV2AtLaunch {
            present(textAlertController(context: context, title: i18n("Common.RestartRequired", lang), text: i18n("Ayu.RestartToApply", lang), actions: [
                TextAlertAction(type: .genericAction, title: i18n("Ayu.Later", lang), action: {}),
                TextAlertAction(type: .defaultAction, title: i18n("Common.RestartNow", lang), action: {
                    exit(0)
                })
            ]))
        }
    case .disableLiquidGlass:
        settings.updateExtra {
            $0.disableLiquidGlass = value
            if !value {
                $0.androidInterface = false
            }
        }
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let lang = data.strings.baseLanguageCode
        if value != AyuLegacyUI.isEnabled || AyuAndroidUI.isEnabled {
            present(textAlertController(context: context, title: i18n("Common.RestartRequired", lang), text: i18n("Ayu.RestartToApply", lang), actions: [
                TextAlertAction(type: .genericAction, title: i18n("Ayu.Later", lang), action: {}),
                TextAlertAction(type: .defaultAction, title: i18n("Common.RestartNow", lang), action: {
                    exit(0)
                })
            ]))
        }
    case .virtualKeyboard:
        settings.updateExtra { $0.virtualKeyboard = value }
        AyuVirtualKeyboard.isSuspended = false
        AyuVirtualKeyboard.shared.reloadLanguages()
    case .androidInterface:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let lang = data.strings.baseLanguageCode
        if value && !settings.extra.disableLiquidGlass {
            ayuHiddenSettingsToast(context: context, text: i18n("Ayu.AndroidInterfaceNeedsLegacy", lang), present: present)
            return
        }
        settings.updateExtra { $0.androidInterface = value }
        let nextEnabled = settings.extra.disableLiquidGlass && value
        if nextEnabled != AyuAndroidUI.isEnabled {
            present(textAlertController(context: context, title: i18n("Common.RestartRequired", lang), text: i18n("Ayu.RestartToApply", lang), actions: [
                TextAlertAction(type: .genericAction, title: i18n("Ayu.Later", lang), action: {}),
                TextAlertAction(type: .defaultAction, title: i18n("Common.RestartNow", lang), action: {
                    exit(0)
                })
            ]))
        }
    }
}

private func ayuHiddenSettingsToast(context: AccountContext, text: String, present: @escaping (ViewController) -> Void) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    present(UndoOverlayController(presentationData: presentationData, content: .info(title: nil, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, action: { _ in return true }))
}

func ayuGramHiddenChatsMenu(context: AccountContext, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let hidden = AyuGramHiddenChats.shared
    var actions: [TextAlertAction] = []
    actions.append(TextAlertAction(type: .defaultAction, title: i18n("Ayu.Vault.Open", locale, ayuGramSettingsVaultBiometryName(locale: locale)), action: {
        ayuGramSettingsOpenHiddenVault(context: context, push: push, present: present)
    }))
    actions.append(TextAlertAction(type: .genericAction, title: i18n("Ayu.Hidden.AddPhrase", locale), action: {
        present(promptController(context: context, text: i18n("Ayu.Hidden.NewPhrase", locale), subtitle: i18n("Ayu.Hidden.NewPhraseInfo", locale), value: "", placeholder: i18n("Ayu.Hidden.PhrasePlaceholder", locale), characterLimit: 128, apply: { value in
            guard let value else {
                return
            }
            if hidden.addPhrase(value) != nil {
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.Hidden.PhraseAdded", locale), present: present)
            } else {
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.Hidden.PhraseInvalid", locale), present: present)
            }
        }))
    }))
    if !hidden.phrases.isEmpty {
        actions.append(TextAlertAction(type: .destructiveAction, title: i18n("Ayu.Hidden.RemovePhrase", locale), action: {
            present(promptController(context: context, text: i18n("Ayu.Hidden.RemovePhraseInfo", locale), value: "", placeholder: i18n("Ayu.Hidden.PhrasePlaceholder", locale), characterLimit: 128, apply: { value in
                guard let value else {
                    return
                }
                guard let toUnmute = hidden.removePhrase(matching: value) else {
                    ayuHiddenSettingsToast(context: context, text: i18n("Ayu.Hidden.WrongPhrase", locale), present: present)
                    return
                }
                for rawPeerId in toUnmute {
                    let _ = context.engine.peers.updatePeerMuteSetting(peerId: EnginePeer.Id(rawPeerId), threadId: nil, muteInterval: nil).startStandalone()
                }
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.Hidden.PhraseRemoved", locale), present: present)
            }))
        }))
    }
    if hidden.isRevealing {
        actions.append(TextAlertAction(type: .genericAction, title: i18n("Ayu.Hidden.Conceal", locale), action: {
            hidden.concealAll()
        }))
    }
    actions.append(TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {}))
    present(textAlertController(context: context, title: i18n("Ayu.Hidden.Title", locale), text: i18n("Ayu.Hidden.Info", locale), actions: actions, actionLayout: .vertical))
}

private func ayuOpenKeyEditor(context: AccountContext, gemini: Bool, present: @escaping (ViewController) -> Void) {
    let current = AyuGramAssistantConfig.providerIndex
    let providers = AyuGramAssistantProvider.all
    guard let index = gemini ? providers.firstIndex(where: { $0.id == "gemini" }) : Optional(current), providers.indices.contains(index) else { return }
    let provider = providers[index]
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let hasKey = AyuGramAssistantConfig.hasKey(for: provider)
    let switching = gemini && index != current
    let title = i18n("Ayu.AIKey", locale) + " · " + provider.title
    let message = hasKey ? i18n("Ayu.AIKeyStored", locale) : (gemini ? i18n("Ayu.DeepLink.GeminiKeyInfo", locale) : nil)
    let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
    alert.addTextField { field in
        field.isSecureTextEntry = true
        field.autocorrectionType = .no
        field.autocapitalizationType = .none
        field.spellCheckingType = .no
        field.smartDashesType = .no
        field.smartQuotesType = .no
        field.placeholder = provider.keyHint
    }
    let showFailure = {
        present(textAlertController(context: context, title: nil, text: i18n("Ayu.AIKeyFailed", locale), actions: [
            TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})
        ]))
    }
    alert.addAction(UIAlertAction(title: switching ? i18n("Ayu.AIKeySaveSwitch", locale) : data.strings.Common_Save, style: .default, handler: { [weak alert] _ in
        guard let input = alert?.textFields?.first?.text, !input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        guard AyuGramAssistantConfig.setKey(input, for: provider) else { return showFailure() }
        if switching {
            AyuGramAssistantConfig.providerIndex = index
        }
    }))
    if hasKey && switching {
        alert.addAction(UIAlertAction(title: i18n("Ayu.AIKeySwitch", locale), style: .default, handler: { _ in
            guard AyuGramAssistantConfig.hasKey(for: provider) else { return showFailure() }
            AyuGramAssistantConfig.providerIndex = index
        }))
    }
    if hasKey {
        alert.addAction(UIAlertAction(title: i18n("Ayu.AIKeyDelete", locale), style: .destructive, handler: { _ in
            if !AyuGramAssistantConfig.removeKey(for: provider) { showFailure() }
        }))
    }
    if gemini && !hasKey {
        alert.addAction(UIAlertAction(title: i18n("Ayu.DeepLink.GeminiGet", locale), style: .default, handler: { _ in
            ayuGramOpenLink(context: context, url: "https://aistudio.google.com/apikey")
        }))
    }
    alert.addAction(UIAlertAction(title: data.strings.Common_Cancel, style: .cancel))
    context.sharedContext.mainWindow?.presentNative(alert)
}

private func ayuScreenOpenLink(context: AccountContext, link: AyuScreenLink, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    switch link {
    case .swiftgram:
        push(sgSettingsController(context: context))
    case .swiftgramPro:
        if context.sharedContext.immediateSGStatus.status > 1 {
            push(context.sharedContext.makeSGProController(context: context))
        } else if let payWallController = context.sharedContext.makeSGPayWallController(context: context) {
            present(payWallController)
        } else {
            present(context.sharedContext.makeSGUpdateIOSController())
        }
    case .hiddenChats:
        ayuGramHiddenChatsMenu(context: context, push: push, present: present)
    case .spotify:
        ayuGramSpotifySettingsMenu(context: context, showPlayer: true, present: present)
    case .sensitiveContent:
        let locale = context.sharedContext.currentPresentationData.with { $0 }.strings.baseLanguageCode
        let _ = (contentSettingsConfiguration(network: context.account.network)
        |> deliverOnMainQueue).startStandalone(next: { config in
            guard config.canAdjustSensitiveContent else {
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.SensitiveContentUnavailable", locale), present: present)
                return
            }
            let nextValue = !config.sensitiveContentEnabled
            let _ = (updateRemoteContentSettingsConfiguration(postbox: context.account.postbox, network: context.account.network, sensitiveContentEnabled: nextValue)
            |> deliverOnMainQueue).startStandalone(completed: {
                ayuHiddenSettingsToast(context: context, text: i18n(nextValue ? "Ayu.SensitiveContentEnabled" : "Ayu.SensitiveContentDisabled", locale), present: present)
            })
        })
    case .deepLinks:
        push(ayuGramDeepLinksController(context: context))
    case .effects:
        push(ayuGramEffectsController(context: context))
    case .profileDesigner:
        ayuGramOpenProfileDesigner(context: context, push: push, present: present)
    case let .page(page):
        push(ayuGramSettingsScreen(context: context, page: page))
    case .history:
        push(ayuGramDeletedChatsController(context: context, keptMessages: true))
    case .appearance:
        if let controller = ayuGramAppearanceEntryController(context: context) {
            push(controller)
        }
    case .profileExtras:
        push(ayuGramProfileExtrasController(context: context))
    case .plugins:
        push(ayuGramPluginsController(context: context))
    case .update:
        if let info = AyuGramUpdates.shared.availableUpdate {
            present(ayuGramUpdateAlert(context: context, info: info))
        }
    case .checkUpdates:
        AyuGramUpdates.shared.checkResult { result in
            if case let .available(info) = result {
                present(ayuGramUpdateAlert(context: context, info: info))
            } else {
                let data = context.sharedContext.currentPresentationData.with { $0 }
                let key = result == .failed ? "Ayu.UpdateCheckFailed" : "Ayu.UpToDate"
                present(textAlertController(context: context, title: nil, text: i18n(key, data.strings.baseLanguageCode), actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})]))
            }
        }
    case .channel:
        ayuGramOpenLink(context: context, url: AyuGramUpdates.channelURL)
    case .donate:
        push(ayuGramDonateController(context: context))
    case .developer:
        ayuGramOpenDeveloper(context: context)
    case .sessionLog:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let share: (Bool) -> Void = { includeDiagnostics in
            AyuGramSessionLog.prepareShare(includeDiagnostics: includeDiagnostics) { snapshot, reports in
                guard let snapshot else {
                    present(textAlertController(context: context, title: nil, text: i18n("Ayu.SessionLogUnavailable", locale), actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})]))
                    return
                }
                guard let window = context.sharedContext.mainWindow else {
                    try? FileManager.default.removeItem(at: snapshot)
                    return
                }
                let activity = UIActivityViewController(activityItems: [snapshot] + reports, applicationActivities: nil)
                if let view = window.viewController?.view {
                    activity.popoverPresentationController?.sourceView = view
                    activity.popoverPresentationController?.sourceRect = CGRect(origin: CGPoint(x: view.bounds.midX, y: view.bounds.midY), size: CGSize(width: 1.0, height: 1.0))
                }
                activity.completionWithItemsHandler = { _, _, _, _ in
                    try? FileManager.default.removeItem(at: snapshot)
                }
                window.presentNative(activity)
            }
        }
        if AyuGramSessionLog.hasDiagnostics {
            let sheet = ActionSheetController(presentationData: data)
            sheet.setItemGroups([
                ActionSheetItemGroup(items: [
                    ActionSheetTextItem(title: i18n("Ayu.SessionLogPrivacy", locale)),
                    ActionSheetButtonItem(title: i18n("Ayu.SessionLogOnly", locale), action: { [weak sheet] in
                        sheet?.dismissAnimated()
                        share(false)
                    }),
                    ActionSheetButtonItem(title: i18n("Ayu.SessionLogWithDiagnostics", locale), action: { [weak sheet] in
                        sheet?.dismissAnimated()
                        share(true)
                    })
                ]),
                ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, action: { [weak sheet] in
                    sheet?.dismissAnimated()
                })])
            ])
            present(sheet)
        } else {
            share(false)
        }
    case .buildInfo:
        present(ayuGramBuildInfoAlert(context: context))
    case .ghostExceptions:
        push(ayuGramGhostExceptionsController(context: context))
    case .sendingSettings:
        push(ayuGramSendingSettingsController(context: context))
    case .panels:
        push(ayuGramPanelsController(context: context))
    case .chatListLook:
        push(ayuGramChatListLookController(context: context))
    case .fakeLocation:
        push(ayuGramFakeLocationController(context: context))
    case .openById:
        ayuGramOpenByIdPrompt(context: context, push: push, present: present)
    case .floatingWindow:
        push(ayuGramFloatingSettingsController(context: context))
    case .voiceEffects:
        push(ayuGramVoiceEffectsController(context: context))
    case .notificationRules:
        push(ayuGramNotificationRulesController(context: context))
    case .exportSettings:
        AyuGramMessageStyle.prepareExport(context.sharedContext.currentPresentationData.with { $0 })
        ayuGramExportSettings(context: context, present: present)
    case .importSettings:
        AyuGramMessageStyle.applyAfterImport(accountManager: context.sharedContext.accountManager)
        ayuGramImportSettings(context: context, present: present)
    case .reportScam:
        present(ayuGramScamReportPrompt(context: context, completion: {}))
    case .importChat:
        ayuGramImportChat(context: context)
    case .searchEngine:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let sheet = ActionSheetController(presentationData: data)
        let current = Int(AyuGramSettings.shared.extra.searchEngine)
        var items: [ActionSheetItem] = []
        for (index, engine) in AyuGramSearchEngine.all.enumerated() {
            items.append(ActionSheetButtonItem(title: (index == current ? "✓ " : "") + engine.title, color: .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramSettings.shared.updateExtra { $0.searchEngine = Int32(index) }
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
        ])
        present(sheet)
    case .assistant:
        push(ayuGramAssistantController(context: context))
    case .aiProvider:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let sheet = ActionSheetController(presentationData: data)
        let current = AyuGramAssistantConfig.providerIndex
        var items: [ActionSheetItem] = []
        for (index, provider) in AyuGramAssistantProvider.all.enumerated() {
            items.append(ActionSheetButtonItem(title: (index == current ? "✓ " : "") + provider.title, color: .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                let choose = {
                    AyuGramAssistantConfig.providerIndex = index
                    if provider.needsKey && !AyuGramAssistantConfig.hasKey(for: provider) {
                        ayuOpenKeyEditor(context: context, gemini: false, present: present)
                    }
                }
                if provider.id == "ayugram" {
                    ayuGramWithServer(context: context, present: present, choose)
                } else {
                    choose()
                }
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
        ])
        present(sheet)
    case .aiKey:
        ayuOpenKeyEditor(context: context, gemini: false, present: present)
    case .aiLanguage:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        present(promptController(context: context, text: i18n("Ayu.AILanguageInfo", data.strings.baseLanguageCode), value: AyuGramAssistantPreferences.language, placeholder: "English", characterLimit: 40, apply: { value in
            if let value {
                AyuGramAssistantPreferences.language = value
            }
        }))
    case .aiStyle:
        push(ayuGramWritingStyleController(context: context))
    case .aiPersona:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        present(promptController(context: context, text: i18n("Ayu.AIPersonaInfo", data.strings.baseLanguageCode), value: AyuGramAssistantPreferences.persona, placeholder: i18n("Ayu.AIPersonaHint", data.strings.baseLanguageCode), characterLimit: 600, apply: { value in
            if let value {
                AyuGramAssistantPreferences.persona = value
            }
        }))
    case .aiChatPrefix:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        present(promptController(context: context, text: i18n("Ayu.AIChatPrefixInfo", data.strings.baseLanguageCode), value: AyuGramAIStreamSettings.chatCommandPrefix, placeholder: ".ai", characterLimit: 16, apply: { value in
            if let value {
                AyuGramAIStreamSettings.chatCommandPrefix = value
            }
        }))
    case .aiTypingSpeed:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let sheet = ActionSheetController(presentationData: data)
        let current = AyuGramAIStreamSettings.typingSpeed
        var items: [ActionSheetItem] = []
        for (index, key) in ["Ayu.AITypingSpeedFast", "Ayu.AITypingSpeedNormal", "Ayu.AITypingSpeedSlow"].enumerated() {
            let value = Int32(index)
            items.append(ActionSheetButtonItem(title: (value == current ? "✓ " : "") + i18n(key, locale), color: .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramAIStreamSettings.typingSpeed = value
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
        ])
        present(sheet)
    case .supporter:
        ayuGramWithServer(context: context, present: present) {
            push(ayuGramSupporterController(context: context))
        }
    case .video:
        push(ayuGramVideoSettingsController(context: context))
    case .readAllMessages:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        present(textAlertController(context: context, title: i18n("Ayu.ReadAll.ConfirmTitle", locale), text: i18n("Ayu.ReadAll.ConfirmText", locale), actions: [
            TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .destructiveAction, title: i18n("Ayu.ReadAll.Confirm", locale), action: {
                ayuHiddenSettingsToast(context: context, text: i18n("Ayu.ReadAll.Progress", locale), present: present)
                let _ = (context.engine.messages.ayuGramReadAllMessagesOnServer()
                |> deliverOnMainQueue).startStandalone(next: { count in
                    ayuHiddenSettingsToast(context: context, text: i18n("Ayu.ReadAll.Done", locale, "\(count)"), present: present)
                })
            })
        ]))
    case .aiModel:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let config = AyuGramAssistantConfig.current
        present(promptController(context: context, text: i18n("Ayu.AIModel", data.strings.baseLanguageCode) + " · " + config.provider.title, value: config.model, placeholder: config.provider.model, characterLimit: 200, apply: { value in
            if let value {
                AyuGramAssistantConfig.setModel(value.trimmingCharacters(in: .whitespacesAndNewlines))
            }
        }))
    case .silentSending:
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let sheet = ActionSheetController(presentationData: data)
        let current = AyuGramSettings.shared.extra.silentSending
        var items: [ActionSheetItem] = []
        for (index, key) in ["Ayu.SilentNever", "Ayu.SilentInGhost", "Ayu.SilentAlways"].enumerated() {
            let value = Int32(index)
            items.append(ActionSheetButtonItem(title: (value == current ? "✓ " : "") + i18n(key, locale), color: .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramSettings.shared.updateExtra { $0.silentSending = value }
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
        ])
        present(sheet)
    }
}

/// Redesigned AyuGram settings: summary card, grouped Ghost Mode controls,
/// behaviour, content protection, history and client options with icons.
public func ayuGramSettingsScreen(context: AccountContext) -> ViewController {
    return ayuGramSettingsScreen(context: context, page: .main)
}

private func ayuScreenOpenTarget(context: AccountContext, target: AyuSearchTarget, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    switch target {
    case .customIcon:
        push(ayuGramCustomIconController(context: context))
    case .sendingRules:
        push(ayuGramSendingRulesController(context: context))
    case let .bioNowPlaying(row, fallback):
        let controller = ayuGramBioNowPlayingController(context: context)
        (controller as? ItemListController)?.focusRowTitle = row
        (controller as? ItemListController)?.focusRowFallbackTitle = fallback
        push(controller)
    case let .profileExtras(row, fallback):
        let controller = ayuGramProfileExtrasController(context: context)
        (controller as? ItemListController)?.focusRowTitle = row
        (controller as? ItemListController)?.focusRowFallbackTitle = fallback
        push(controller)
    case let .chatBackground(row):
        let controller = ayuGramAppearanceController(context: context, scope: .conversation)
        (controller as? ItemListController)?.focusRowTitle = row
        push(controller)
    case let .link(link, row):
        ayuScreenOpenLink(context: context, link: link, push: { controller in
            if let row, let controller = controller as? ItemListController {
                controller.focusRowTitle = row
            }
            push(controller)
        }, present: present)
    }
}

private func ayuGramSettingsScreen(context: AccountContext, page: AyuScreenPage) -> ViewController {
    var pushController: ((ViewController) -> Void)?
    var presentController: ((ViewController) -> Void)?
    var presentInGlobalOverlayImpl: ((ViewController) -> Void)?
    let searchQuery = ValuePromise<String>("", ignoreRepeated: true)
    let changes = Signal<Int, NoError> { subscriber in
        subscriber.putNext(0)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramSettings.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        let updateObserver = NotificationCenter.default.addObserver(forName: AyuGramUpdates.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        let securityObserver = NotificationCenter.default.addObserver(forName: AyuGramSecurity.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        let fakeLocationObserver = NotificationCenter.default.addObserver(forName: AyuGramFakeLocation.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        let floatingObserver = NotificationCenter.default.addObserver(forName: AyuGramFloatingCorner.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        let searchObservers = [AyuGramSending.didChange, AyuGramVoiceEffectsSettings.didChange, AyuGramAppearance.didChange, AyuGramAdaptiveIcons.didChange].map { name in
            return NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { _ in
                subscriber.putNext(0)
            }
        }
        let notifyRulesObserver = NotificationCenter.default.addObserver(forName: AyuGramNotificationRules.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(0)
        }
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
            NotificationCenter.default.removeObserver(updateObserver)
            NotificationCenter.default.removeObserver(securityObserver)
            NotificationCenter.default.removeObserver(fakeLocationObserver)
            NotificationCenter.default.removeObserver(floatingObserver)
            NotificationCenter.default.removeObserver(notifyRulesObserver)
            searchObservers.forEach { NotificationCenter.default.removeObserver($0) }
        }
    }
    let arguments = AyuScreenArguments(context: context, toggle: { key, value in
        ayuScreenApplyToggle(context: context, key: key, value: value, present: { presentController?($0) })
    }, open: { link in
        ayuScreenOpenLink(context: context, link: link, push: { pushController?($0) }, present: { presentController?($0) })
    }, rule: { rule, value in
        var config = AyuGramPower.rule(rule)
        config.enabled = value
        AyuGramPower.setRule(rule, config)
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    }, configureRule: { rule in
        ayuPresentPowerRuleSheet(context: context, rule: rule, present: { presentController?($0) })
    }, openFound: { target in
        ayuScreenOpenTarget(context: context, target: target, push: { pushController?($0) }, present: { presentController?($0) })
    }, openEditedHistory: { records in
        pushController?(ayuGramHistoryController(context: context, previewRecords: records))
    }, presentInGlobalOverlay: { controller in
        presentInGlobalOverlayImpl?(controller)
    }, selectMessageStyle: { style in
        AyuGramMessageStyle.set(style, accountManager: context.sharedContext.accountManager)
    })
    let hasAppearance = ayuGramHasAppearanceEntry
    let _ = (contentSettingsConfiguration(network: context.account.network)
    |> deliverOnMainQueue).startStandalone(next: { config in
        if AyuGramSettings.shared.extra.sensitiveContent != config.sensitiveContentEnabled {
            AyuGramSettings.shared.updateExtra { $0.sensitiveContent = config.sensitiveContentEnabled }
        }
    })
    let searchSession = AyuGramSettingsSearchSession()
    let signal = combineLatest(context.sharedContext.presentationData, changes, searchQuery.get())
    |> deliverOnMainQueue
    |> map { data, _, query -> (ItemListControllerState, (ItemListNodeState, AyuScreenArguments)) in
        let settings = AyuGramSettings.shared
        let search = searchSession.update(query)
        var entries = ayuScreenEntries(page: page, data: data, privacy: settings.storedSnapshot, extra: settings.extra, client: settings.client, hasAppearance: hasAppearance, update: AyuGramUpdates.shared.availableUpdate)
        if page == .main && !search.query.isEmpty {
            entries = ayuSearchEntries(search, context: context, data: data) ?? entries
        }
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(page == .main ? "" : i18n(page.titleKey, data.strings.baseLanguageCode)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        let listState = ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks, initialScrollToItem: page == .main ? AyuSettingsSearchCoordinator.initialScrollToItem : nil, animateChanges: search.query.isEmpty && !search.isChanged)
        return (state, (listState, arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    if page == .main {
        AyuSettingsSearchCoordinator.attach(to: controller, context: context, query: searchQuery, prepare: {
            let data = context.sharedContext.currentPresentationData.with { $0 }
            let fields = ayuSearchRecords(context: context, data: data).map { $0.fields }
            Queue.concurrentDefaultQueue().async {
                let _ = AyuGramFuzzySearch.search(fields, query: "ayu", fields: { $0 })
            }
        })
    }
    pushController = { [weak controller] next in
        (controller?.navigationController as? NavigationController)?.pushViewController(next)
    }
    presentController = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    presentInGlobalOverlayImpl = { [weak controller] next in
        controller?.presentInGlobalOverlay(next)
    }
    return controller
}

private enum AyuDeepTarget {
    case main
    case geminiKey
    case effects
    case link(AyuScreenLink)
    case deletedChats
    case swiftgram
    case market
    case submitPlugin
    case links
    case spotifyPlayer
}

private let ayuDeepTargets: [(String, AyuDeepTarget, String, Bool)] = [
    ("settings", .main, "AyuGram", false),
    ("history", .link(.history), "Ayu.ViewDeleted", false),
    ("deletedchats", .deletedChats, "Ayu.DeepLink.DeletedChats", false),
    ("appearancesettings", .link(.appearance), "Ayu.DeepLink.Appearance", true),
    ("effects", .effects, "Ayu.DeepLink.Effects", true),
    ("profileextras", .link(.profileExtras), "Ayu.ProfileExtras.Title", false),
    ("spotify", .link(.spotify), "Ayu.Spotify.Title", true),
    ("spotifyplayer", .spotifyPlayer, "Ayu.Spotify.OpenPlayer", true),
    ("plugins", .link(.plugins), "Ayu.Plugins.Title", false),
    ("marketplace", .market, "Ayu.Market.Title", false),
    ("submitplugin", .submitPlugin, "Ayu.Market.Form.Title", false),
    ("assistant", .link(.assistant), "Ayu.Assistant", false),
    ("searchengine", .link(.searchEngine), "Ayu.SearchEngine", false),
    ("aiprovider", .link(.aiProvider), "Ayu.AIProvider", false),
    ("aikey", .link(.aiKey), "Ayu.AIKey", false),
    ("geminikey", .geminiKey, "Ayu.DeepLink.GeminiKey", false),
    ("aimodel", .link(.aiModel), "Ayu.AIModel", false),
    ("ailanguage", .link(.aiLanguage), "Ayu.AILanguage", false),
    ("aipersona", .link(.aiPersona), "Ayu.AIPersona", false),
    ("aistyle", .link(.aiStyle), "Ayu.AIStyle", false),
    ("silentsending", .link(.silentSending), "Ayu.SilentSending", false),
    ("importchat", .link(.importChat), "Ayu.ImportChat", false),
    ("video", .link(.video), "Ayu.Video.Title", false),
    ("supporter", .link(.supporter), "Ayu.SupporterBadge", false),
    ("buildinfo", .link(.buildInfo), "Ayu.BuildStatus", false),
    ("channel", .link(.channel), "Ayu.SupportChannel", false),
    ("developer", .link(.developer), "Ayu.SupportDeveloper", false),
    ("sessionlog", .link(.sessionLog), "Ayu.SessionLog", false),
    ("exportsettings", .link(.exportSettings), "Ayu.Settings.Export", false),
    ("ghostexceptions", .link(.ghostExceptions), "Ayu.GhostExceptions.Title", false),
    ("sendingsettings", .link(.sendingSettings), "Ayu.Sending.Title", false),
    ("panels", .link(.panels), "Ayu.Panels.Title", false),
    ("readall", .link(.readAllMessages), "Ayu.ReadAll.Title", false),
    ("fakelocation", .link(.fakeLocation), "Ayu.FakeLocation.Title", false),
    ("notifyrules", .link(.notificationRules), "Ayu.NotifyRules.Title", false),
    ("openbyid", .link(.openById), "Ayu.OpenById.Title", false),
    ("voiceeffects", .link(.voiceEffects), "Ayu.VoiceFx.Title", false),
    ("importsettings", .link(.importSettings), "Ayu.Settings.Import", false),
    ("checkupdates", .link(.checkUpdates), "Ayu.CheckUpdates", false),
    ("donate", .link(.donate), "Ayu.Donate", false),
    ("swiftgram", .swiftgram, "Swiftgram", false),
    ("links", .links, "Ayu.DeepLink.Title", false)
]

private let ayuDeepAliases: [String: String] = [
    "ayugram": "settings", "main": "settings", "appearance": "appearancesettings", "messagehistory": "history",
    "market": "marketplace", "profile": "profileextras", "ai": "assistant", "aisettings": "aiprovider", "settingsai": "aiprovider", "ghostmode": "ghost", "updates": "checkupdates",
    "log": "sessionlog", "build": "buildinfo", "import": "importchat", "badge": "supporter",
    "videosettings": "video", "sgsettings": "swiftgram",
    "apikey": "aikey", "key": "aikey", "aiapikey": "aikey", "token": "aikey", "groqkey": "aikey", "gemini": "geminikey", "geminiapikey": "geminikey",
    "provider": "aiprovider", "model": "aimodel", "language": "ailanguage", "persona": "aipersona", "style": "aistyle", "search": "searchengine",
    "plugin": "plugins", "marketplaces": "marketplace", "store": "marketplace", "submit": "submitplugin", "assistantsettings": "assistant",
    "deleted": "deletedchats", "effect": "effects", "profileextra": "profileextras", "support": "developer", "fakegeo": "fakelocation", "geo": "fakelocation",
    "notificationrules": "notifyrules", "quiethours": "notifyrules", "keywordfilter": "notifyrules", "deletedalerts": "notifyrules"
]

private let ayuDeepSettingsAliases: [String: String] = [
    "ai": "aiprovider", "assistant": "aiprovider", "aisettings": "aiprovider", "privacy": "ghost", "ghostmode": "ghost"
]

private let ayuDeepToggles: [(String, AyuScreenToggle, String, Bool)] = [
    ("ghost", .ghost, "Ayu.Ghost", false),
    ("hideread", .read, "Ayu.HideRead", false),
    ("hideonline", .online, "Ayu.HideOnline", false),
    ("hidetyping", .typing, "Ayu.HideTyping", false),
    ("hiderecording", .recording, "Ayu.HideRecording", false),
    ("hideuploading", .uploading, "Ayu.HideUploading", false),
    ("hidestories", .stories, "Ayu.HideStories", false),
    ("savehistory", .history, "Ayu.History", false),
    ("offlineaftersending", .offlineAfterSending, "Ayu.OfflineAfterSending", false),
    ("readonsend", .readOnSend, "Ayu.ReadOnSend", false),
    ("scheduleinghost", .scheduleInGhost, "Ayu.ScheduleInGhost", false),
    ("ignoreprotection", .ignoreProtection, "Ayu.IgnoreProtection", false),
    ("screenshots", .screenshots, "Ayu.AllowScreenshots", false),
    ("nsfwfilter", .nsfwFilter, "Ayu.NSFWFilter", false),
    ("loudwarning", .loudWarning, "Ayu.LoudWarning", false),
    ("ignoreiosrestrictions", .ignoreIOSRestrictions, "Ayu.IgnoreIOSRestrictions", false),
    ("disableads", .disableAds, "Ayu.DisableAds", false),
    ("disablelinkwarning", .disableLinkWarning, "Ayu.DisableLinkWarning", false),
    ("disablegreeting", .disableGreeting, "Ayu.DisableGreeting", false),
    ("dimdeleted", .dimDeleted, "Ayu.DimDeleted", false),
    ("repeatmessage", .repeatMessage, "Ayu.RepeatMessage", false),
    ("confirmstickers", .confirmStickers, "Ayu.ConfirmStickers", false),
    ("confirmgifs", .confirmGifs, "Ayu.ConfirmGifs", false),
    ("linkedpostmedia", .linkedPostMedia, "Ayu.LinkedPostMedia", false),
    ("localedit", .localEdit, "Ayu.LocalEdit", false),
    ("stripmetadata", .stripMediaMetadata, "Ayu.StripMetadata", false),
    ("randomfilenames", .randomFileNames, "Ayu.RandomFileNames", false),
    ("cleanlinks", .cleanTrackingLinks, "Ayu.CleanLinks", false),
    ("blurswitcher", .blurAppSwitcher, "Ayu.BlurSwitcher", false),
    ("phonerecording", .hidePhoneWhileRecording, "Ayu.HidePhoneRecording", false),
    ("novoiceautoplay", .noVoiceAutoplay, "Ayu.NoVoiceAutoplay", false),
    ("rememberspeed", .rememberPlaybackSpeed, "Ayu.RememberSpeed", false),
    ("playerscreenon", .playerKeepScreenOn, "Ayu.PlayerScreenOn", false),
    ("disablehaptics", .disableHaptics, "Ayu.DisableHaptics", false),
    ("accentperaccount", .accentPerAccount, "Ayu.AccentPerAccount", false),
    ("hidepaidglow", .hidePaidReactionGlow, "Ayu.HidePaidGlow", false),
    ("translatebutton", .translateInputButton, "Ayu.TranslateButton", false),
    ("assistantbubble", .assistantBubble, "Ayu.AIBubble", false),
    ("copilot", .chatCopilot, "Ayu.CopilotToggle", false),
    ("stylelearning", .styleLearning, "Ayu.AIStyleLearn", false),
    ("localpremium", .premium, "Ayu.LocalPremium", false),
    ("anonymousstats", .anonymousStats, "Ayu.AnonymousStats", false),
    ("cap60", .cap60, "Ayu.Power.Cap60", false),
    ("thermaladaptive", .thermalAdaptive, "Ayu.Power.Thermal", false),
    ("backgroundpause", .backgroundPause, "Ayu.Power.BackgroundPause", false),
    ("heatguard", .heatGuard, "Ayu.Power.HeatGuard", false),
    ("server", .server, "Ayu.Server.Title", false),
    ("checklinks", .checkLinks, "Ayu.Guard.CheckLinks", false),
    ("scriptguard", .scriptGuard, "Ayu.Guard.Script", false),
    ("sessionguard", .sessionGuard, "Ayu.Guard.Session", false),
    ("profilev2", .profileV2, "Ayu.ProfileV2", false),
    ("chatlistv2", .chatListV2, "Ayu.ChatListV2", false),
    ("legacyplayer", .legacyPlayer, "Ayu.LegacyPlayer", false),
    ("romanization", .lyricsRomanization, "Ayu.LyricsRomanization", false),
    ("musiclinkcards", .musicLinkCards, "Ayu.MusicLinkCards", false),
    ("musicisland", .musicIsland, "Ayu.MusicIsland", false),
    ("applemusic", .appleMusic, "Ayu.AppleMusic", false),
    ("disableliquidglass", .disableLiquidGlass, "Ayu.DisableLiquidGlass", true),
    ("virtualkeyboard", .virtualKeyboard, "Ayu.VirtualKeyboard", true)
]

private let ayuDeepMessageStyle = "messagestyle"
private let ayuDeepMessageStyles: [(String, PresentationChatMessageStyle)] = [
    ("auto", .automatic),
    ("plain", .plain),
    ("bubbles", .bubbles)
]

private func ayuDeepMessageStyleTitle(_ style: PresentationChatMessageStyle, locale: String) -> String {
    return i18n("Ayu.MessageStyle", locale) + ": " + i18n(style.ayuTitleKey, locale)
}

private func ayuDeepTitle(_ key: String, locale: String) -> String {
    return key.hasPrefix("Ayu.") ? i18n(key, locale) : key
}

private func ayuDeepOpenCustomPost(context: AccountContext) {
    AyuGramUpdates.customPost(completion: { url in
        ayuGramOpenLink(context: context, url: url)
    })
}

public func ayuGramHandleDeepLink(context: AccountContext, url: URL, navigationController: NavigationController) -> Bool {
    guard url.scheme?.lowercased() == "ayugram" else {
        return false
    }
    if AyuSpotify.shared.handleOpenURL(url) {
        return true
    }
    var parts = [(url.host ?? "").lowercased()] + url.pathComponents.filter { $0 != "/" }.map { $0.lowercased() }
    parts = parts.filter { !$0.isEmpty }
    guard var name = parts.first else {
        return false
    }
    if (name == "settings" || name == "ayugram") && parts.count >= 2 {
        parts.removeFirst()
        name = ayuDeepSettingsAliases[parts[0]] ?? parts[0]
    }
    name = ayuDeepAliases[name] ?? name
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let push: (ViewController) -> Void = { controller in
        navigationController.pushViewController(controller)
    }
    let present: (ViewController) -> Void = { controller in
        context.sharedContext.mainWindow?.present(controller, on: .root)
    }
    if name == "open" {
        return true
    }
    if name == "customicon" {
        push(ayuGramCustomIconController(context: context))
        return true
    }
    if (name == "set" || name == "toggle") && parts.count >= 2 && parts[1] == ayuDeepMessageStyle {
        let raw = parts.count >= 3 ? parts[2] : (URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "value" })?.value ?? "").lowercased()
        guard let style = ayuDeepMessageStyles.first(where: { $0.0 == raw })?.1 else {
            push(ayuGramSettingsScreen(context: context))
            return true
        }
        present(textAlertController(context: context, title: nil, text: i18n("Ayu.DeepLink.TurnOn", locale, ayuDeepMessageStyleTitle(style, locale: locale)), actions: [
            TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {
                AyuGramMessageStyle.set(style, accountManager: context.sharedContext.accountManager)
            })
        ]))
        return true
    }
    if name == "set" || name == "toggle" {
        guard parts.count >= 2, let toggle = ayuDeepToggles.first(where: { $0.0 == parts[1] }) else {
            push(ayuGramSettingsScreen(context: context))
            return true
        }
        if toggle.3 && !ayuGramHasAppearanceEntry {
            ayuDeepOpenCustomPost(context: context)
            return true
        }
        let raw = parts.count >= 3 ? parts[2] : (URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "value" })?.value ?? "").lowercased()
        let value: Bool
        if ["on", "1", "true", "yes", "enable"].contains(raw) {
            value = true
        } else if ["off", "0", "false", "no", "disable"].contains(raw) {
            value = false
        } else {
            push(ayuGramSettingsScreen(context: context))
            return true
        }
        let title = ayuDeepTitle(toggle.2, locale: locale)
        present(textAlertController(context: context, title: nil, text: i18n(value ? "Ayu.DeepLink.TurnOn" : "Ayu.DeepLink.TurnOff", locale, title), actions: [
            TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {
                ayuScreenApplyToggle(context: context, key: toggle.1, value: value, present: present)
            })
        ]))
        return true
    }
    if name == ayuDeepMessageStyle {
        ayuScreenOpenTarget(context: context, target: .link(.page(ayuSearchPage(forSection: AyuScreenSection.messageStyle.rawValue)), row: i18n("Ayu.MessageStyle", locale)), push: push, present: present)
        return true
    }
    if let toggle = ayuDeepToggles.first(where: { $0.0 == name }) {
        if toggle.3 && !ayuGramHasAppearanceEntry {
            ayuDeepOpenCustomPost(context: context)
        } else {
            push(ayuGramSettingsScreen(context: context, page: ayuScreenPage(for: toggle.1, context: context)))
        }
        return true
    }
    guard let target = ayuDeepTargets.first(where: { $0.0 == name }) else {
        push(ayuGramSettingsScreen(context: context))
        return true
    }
    if target.3 && !ayuGramHasAppearanceEntry {
        ayuDeepOpenCustomPost(context: context)
        return true
    }
    switch target.1 {
    case .main:
        push(ayuGramSettingsScreen(context: context))
    case let .link(link):
        let rawId = parts.count >= 2 ? parts[1] : (URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "id" })?.value ?? "")
        if link == .openById, let id = AyuGramOpenById.parse(rawId) {
            ayuGramOpenProfileById(context: context, id: id, push: push, present: present)
        } else {
            ayuScreenOpenLink(context: context, link: link, push: push, present: present)
        }
    case .geminiKey:
        ayuOpenKeyEditor(context: context, gemini: true, present: present)
    case .effects:
        if let controller = ayuGramEffectsEntryController(context: context) {
            push(controller)
        } else {
            ayuDeepOpenCustomPost(context: context)
        }
    case .deletedChats:
        push(ayuGramDeletedChatsController(context: context))
    case .swiftgram:
        push(sgSettingsController(context: context))
    case .market:
        let slug = parts.count >= 2 ? parts[1] : (URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "slug" })?.value ?? "")
        ayuGramWithServer(context: context, present: present) {
            push(slug.isEmpty ? ayuGramMarketController(context: context) : ayuGramMarketPluginController(context: context, slug: slug))
        }
    case .submitPlugin:
        ayuGramWithServer(context: context, present: present) {
            push(ayuGramMarketSubmitController(context: context, completed: {}))
        }
    case .links:
        push(ayuGramDeepLinksController(context: context))
    case .spotifyPlayer:
        if AyuSpotify.shared.isConfigured {
            ayuGramOpenSpotifyPlayer(context: context, present: present)
        } else {
            ayuGramSpotifySettingsMenu(context: context, showPlayer: true, present: present)
        }
    }
    return true
}

private final class AyuDeepLinksArguments {
    let copy: (String) -> Void

    init(copy: @escaping (String) -> Void) {
        self.copy = copy
    }
}

private enum AyuDeepLinksEntry: ItemListNodeEntry {
    case header(Int, Int32, String)
    case item(Int, Int32, String, String)
    case footer(Int, Int32, String)

    var section: ItemListSectionId {
        switch self {
        case let .header(_, section, _), let .item(_, section, _, _), let .footer(_, section, _):
            return section
        }
    }

    var stableId: Int {
        switch self {
        case let .header(id, _, _), let .item(id, _, _, _), let .footer(id, _, _):
            return id
        }
    }

    static func < (lhs: AyuDeepLinksEntry, rhs: AyuDeepLinksEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let args = arguments as! AyuDeepLinksArguments
        switch self {
        case let .header(_, _, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .item(_, _, title, link):
            return ItemListDisclosureItem(presentationData: presentationData, title: title, label: link, sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
                args.copy(link)
            })
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        }
    }
}

public func ayuGramDeepLinksController(context: AccountContext) -> ViewController {
    var presentImpl: ((ViewController) -> Void)?
    let arguments = AyuDeepLinksArguments(copy: { link in
        UIPasteboard.general.string = link
        let data = context.sharedContext.currentPresentationData.with { $0 }
        presentImpl?(UndoOverlayController(presentationData: data, content: .copy(text: i18n("Ayu.DeepLink.Copied", data.strings.baseLanguageCode)), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }))
    })
    let signal = context.sharedContext.presentationData
    |> map { data -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = data.strings.baseLanguageCode
        var entries: [AyuDeepLinksEntry] = []
        entries.append(.header(0, 0, i18n("Ayu.DeepLink.Screens", locale)))
        for (index, target) in ayuDeepTargets.enumerated() {
            entries.append(.item(10 + index, 0, ayuDeepTitle(target.2, locale: locale) + (target.3 ? " · Custom" : ""), "ayugram://" + target.0))
        }
        entries.append(.header(500, 1, i18n("Ayu.DeepLink.Toggles", locale)))
        for (index, toggle) in ayuDeepToggles.enumerated() {
            entries.append(.item(510 + index, 1, ayuDeepTitle(toggle.2, locale: locale) + (toggle.3 ? " · Custom" : ""), "ayugram://set/" + toggle.0 + "/on"))
        }
        for (index, style) in ayuDeepMessageStyles.enumerated() {
            entries.append(.item(800 + index, 1, ayuDeepMessageStyleTitle(style.1, locale: locale), "ayugram://set/" + ayuDeepMessageStyle + "/" + style.0))
        }
        entries.append(.footer(900, 1, i18n("Ayu.DeepLink.Footer", locale)))
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(i18n("Ayu.DeepLink.Title", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    return controller
}

private func ayuPowerRuleMeta(_ rule: AyuGramPowerRule) -> (symbol: String, tint: AyuScreenTint, titleKey: String, infoKey: String) {
    let base = ayuPowerRuleMetaBase(rule)
    let tint: AyuScreenTint
    switch base.tint {
    case .blue: tint = .blue
    case .indigo: tint = .indigo
    case .teal: tint = .teal
    case .purple: tint = .purple
    case .pink: tint = .pink
    case .orange: tint = .orange
    case .red: tint = .red
    case .green: tint = .green
    }
    return (base.symbol, tint, base.titleKey, base.infoKey)
}

private struct AyuSearchRecord {
    let id: String
    let entry: AyuScreenEntry?
    let target: AyuSearchTarget
    let title: String
    let symbol: String
    let tint: AyuScreenTint
    let note: String?
    let fields: AyuGramFuzzySearch.Fields

    var path: String {
        return self.fields.breadcrumbs.joined(separator: " › ")
    }
}

private struct AyuSearchRowTitle {
    let row: AyuGramSettingsIndexRow
    let title: String
    let aliases: [String]
}

private struct AyuSearchTitles {
    let strings: PresentationStrings
    let aliases: [String: [String]]
    let rows: [AyuSearchRowTitle]
}

private let ayuSearchLanguages = ["en", "ru", "uk"]
private let ayuSearchMessageStyleId = "block.messageStyle"
private let ayuSearchTitles = Atomic<AyuSearchTitles?>(value: nil)

private func ayuSearchLinkId(_ link: AyuScreenLink) -> String {
    if case let .page(page) = link {
        return "page." + page.titleKey
    }
    return String(describing: link)
}

private func ayuSearchIdentity(_ entry: AyuScreenEntry) -> (id: String, title: String)? {
    switch entry {
    case let .toggle(_, _, key, _, _, title, _, _, _):
        return ("toggle." + String(describing: key), title)
    case let .link(_, _, link, _, _, title, _):
        return ("link." + ayuSearchLinkId(link), title)
    case let .rule(_, rule, _, _, title, _, _, _):
        return ("rule." + rule.rawValue, title)
    case let .messageStyle(_, _, title, _):
        return (ayuSearchMessageStyleId, title)
    default:
        return nil
    }
}

private func ayuSearchPage(forSection section: ItemListSectionId) -> AyuScreenPage {
    if AyuGramLegacySettingsLayout.isEnabled {
        return .main
    }
    for page in AyuScreenPage.subpages + [.power] {
        if page.sections.contains(where: { $0.rawValue == section }) {
            return page
        }
    }
    return .main
}

private func ayuSearchIndexEntries(data: PresentationData, language: String? = nil) -> [AyuScreenEntry] {
    let settings = AyuGramSettings.shared
    return ayuScreenAllEntries(data: data, privacy: settings.storedSnapshot, extra: settings.extra, client: settings.client, hasAppearance: ayuGramHasAppearanceEntry, update: nil, language: language, forIndex: true)
}

private func ayuSearchCachedTitles(data: PresentationData) -> AyuSearchTitles {
    let strings = data.strings
    if let titles = ayuSearchTitles.with({ $0 }), titles.strings === strings {
        return titles
    }
    var aliases: [String: [String]] = [:]
    for language in ayuSearchLanguages {
        for entry in ayuSearchIndexEntries(data: data, language: language) {
            if let (id, title) = ayuSearchIdentity(entry), aliases[id]?.contains(title) != true {
                aliases[id, default: []].append(title)
            }
        }
        aliases[ayuSearchMessageStyleId, default: []] += [PresentationChatMessageStyle.plain, .bubbles].map { i18n($0.ayuTitleKey, language) }
    }
    let rows = ayuGramSettingsIndex.map { row -> AyuSearchRowTitle in
        let isOwn = row.key.contains(".")
        let system = row.system?(strings)
        let named: (String) -> String = { language in
            if !isOwn {
                return system ?? row.key
            } else if let system {
                return i18n(row.key, language, system)
            } else {
                return i18n(row.key, language)
            }
        }
        let title = named(strings.baseLanguageCode).replacingOccurrences(of: "\n", with: " ")
        var others: [String] = []
        for language in ayuSearchLanguages {
            let other = named(language).replacingOccurrences(of: "\n", with: " ")
            if other != title && !others.contains(other) {
                others.append(other)
            }
        }
        return AyuSearchRowTitle(row: row, title: title, aliases: others)
    }
    let titles = AyuSearchTitles(strings: strings, aliases: aliases, rows: rows)
    let _ = ayuSearchTitles.swap(titles)
    return titles
}

private func ayuSearchNestedPage(_ link: String) -> (owner: String, title: String)? {
    switch link {
    case "sendingRules":
        return ("sendingSettings", "Ayu.Sending.Rules")
    case "bioNowPlaying":
        return ("profileExtras", "Ayu.BioNowPlaying.Title")
    case "chatBackground":
        return ("appearance", "Ayu.ConversationBackground")
    default:
        return nil
    }
}

private func ayuSearchFallbackKey(_ key: String) -> String? {
    switch key {
    case "Ayu.ProfileExtras.AyuBio", "Ayu.ProfileExtras.TelegramBio":
        return "Ayu.ProfileExtras.BioSection"
    case "Ayu.ProfileExtras.ClaimNumber":
        return "Ayu.ProfileExtras.NumberSection"
    case "Ayu.ProfileExtras.RemoveBackground", "Ayu.ProfileExtras.Brightness":
        return "Ayu.ProfileExtras.BackgroundSection"
    case "Ayu.ProfileStyle.Reset":
        return "Ayu.ProfileStyle.Section"
    case "Ayu.ProfileStyle.EditGradient", "Ayu.ProfileStyle.ListRemove", "Ayu.ProfileStyle.Blur":
        return "Ayu.ProfileStyle.ListSection"
    case "Ayu.BioNowPlaying.ResetTemplate":
        return "Ayu.BioNowPlaying.TemplateSection"
    default:
        return nil
    }
}

private struct AyuSearchRowState {
    let canEditContentSettings: Bool
    let sending = AyuGramSending.settings
    let notifications = AyuGramNotificationRules.current
    let voice = AyuGramVoiceEffectsSettings.current
    let effects = AyuGramSettings.shared.effects
    let chatList = AyuGramAppearance.shared.effectiveSettings(for: .chatList)

    var showsGradient: Bool {
        return self.chatList.gradient?.isValid == true
    }

    func isAvailable(_ row: AyuGramSettingsIndexRow) -> Bool {
        switch row.key {
        case "Ayu.Effects.GlassBlur":
            return !AyuGramNativeBubbleGlassView.isAvailable
        case "Ayu.FakeLocation.Reset":
            return AyuGramFakeLocation.point != nil
        case "Settings.NY.Style.snow", "Settings.NY.Style.lightning":
            return SGSimpleSettings.shared.canUseNY
        case "Story_StealthMode_Title":
            return SGSimpleSettings.shared.canUseStealthMode
        case "Settings.ContentSettings":
            return self.canEditContentSettings
        case "Ayu.ChatList.AddColor":
            return (self.chatList.gradient?.colors.count ?? 0) < AyuGramChatListGradient.maxColors
        case "Ayu.ChatList.RemoveColor":
            return (self.chatList.gradient?.colors.count ?? 0) > 2
        case "WallpaperPreview_Motion":
            return row.link != "chatListLook" || !(self.showsGradient && self.chatList.gradientEnabled == true)
        default:
            return true
        }
    }

    func parents(_ key: String) -> [(key: String, isOn: Bool)] {
        switch key {
        case "Ayu.Sending.Rules":
            return [("Ayu.Sending.WordReplacement", self.sending.wordReplacement)]
        case "Ayu.Sending.HyperlinkTarget":
            return [("Ayu.Sending.Hyperlink", self.sending.hyperlink)]
        case "Ayu.Sending.AutoQuoteSkipComments":
            return [("Ayu.Sending.AutoQuote", self.sending.autoQuote)]
        case "Ayu.Sending.KeepCaption":
            return [("Ayu.Sending.WithoutVia", self.sending.withoutVia)]
        case "Ayu.NotifyRules.Keywords.List", "Ayu.NotifyRules.Keywords.Hide", "Ayu.NotifyRules.Keywords.Quiet", "Ayu.NotifyRules.Keywords.Mentions":
            return [("Ayu.NotifyRules.Keywords.Toggle", self.notifications.keywordFilter)]
        case "Ayu.VoiceFx.Language", "Ayu.VoiceFx.Words":
            return [("Ayu.VoiceFx.Bleep", self.voice.bleep)]
        case "Ayu.Effects.Grain":
            return [("Ayu.Effects.Master", self.effects.enabled)]
        case "Ayu.Effects.GlassStyle", "Ayu.Effects.GlassPhysics", "Ayu.Effects.GlassClarity", "Ayu.Effects.GlassBlur":
            return [("Ayu.Effects.Master", self.effects.enabled), ("Ayu.Effects.GlassBubbles", self.effects.glassBubbles)]
        case "Ayu.ChatList.AddColor", "Ayu.ChatList.Animated", "Ayu.ChatList.SaveGradient", "Ayu.ChatList.Angle":
            return [("Ayu.ChatList.UseGradient", self.showsGradient)]
        case "Ayu.ChatList.Speed":
            return [("Ayu.ChatList.UseGradient", self.showsGradient), ("Ayu.ChatList.Animated", self.chatList.gradient?.animated == true)]
        case "Ayu.AdaptiveIcons.Color":
            return [("Ayu.AdaptiveIcons", AyuGramAdaptiveIcons.isEnabled)]
        default:
            return []
        }
    }
}

private func ayuSearchRecords(context: AccountContext, data: PresentationData) -> [AyuSearchRecord] {
    let locale = data.strings.baseLanguageCode
    let entries = ayuSearchIndexEntries(data: data)
    let titles = ayuSearchCachedTitles(data: data)
    var headers: [ItemListSectionId: String] = [:]
    for entry in entries {
        if case let .header(_, section, text) = entry, headers[section.rawValue] == nil {
            headers[section.rawValue] = text
        }
    }
    var result: [AyuSearchRecord] = []
    var owners: [String: AyuSearchRecord] = [:]
    for entry in entries {
        guard let (id, title) = ayuSearchIdentity(entry), !title.isEmpty, owners[id] == nil else {
            continue
        }
        var page = ayuSearchPage(forSection: entry.section)
        var keywords: [String] = []
        var phrases: [String] = []
        var note: String?
        var target: AyuSearchTarget = .link(.page(page), row: title)
        var weight = 1.0
        let symbol: String
        let tint: AyuScreenTint
        switch entry {
        case let .toggle(_, _, key, entrySymbol, entryTint, _, subtitle, _, enabled):
            symbol = entrySymbol
            tint = entryTint
            keywords = ayuSearchToggleKeywords[String(describing: key)] ?? []
            phrases = subtitle.flatMap { $0.components(separatedBy: "\n").first }.map { [$0] } ?? []
            if key == .virtualKeyboard && !enabled {
                let switchTitle = i18n("Ayu.DisableLiquidGlass", locale)
                note = i18n("Ayu.Search.NeedsLegacyGlass", locale, switchTitle)
                target = .link(.page(page), row: switchTitle)
            }
        case let .link(_, _, link, entrySymbol, entryTint, _, _):
            symbol = entrySymbol
            tint = entryTint
            keywords = ayuSearchLinkKeywords[ayuSearchLinkId(link)] ?? []
            target = .link(link, row: nil)
            if case let .page(linked) = link {
                page = .main
                phrases = linked.sections.compactMap { headers[$0.rawValue] }
            }
        case let .rule(_, rule, entrySymbol, entryTint, _, subtitle, _, _):
            symbol = entrySymbol
            tint = entryTint
            keywords = ayuSearchRuleKeywords[rule.rawValue] ?? []
            phrases = subtitle.components(separatedBy: "\n").first.map { [$0] } ?? []
        case .messageStyle:
            symbol = "text.bubble.fill"
            tint = .blue
            keywords = ayuSearchBlockKeywords["messageStyle"] ?? []
            phrases = PresentationChatMessageStyle.ayuOrder.map { i18n($0.ayuInfoKey, locale) }
            weight = 1.12
        default:
            continue
        }
        var breadcrumbs: [String] = []
        if page != .main {
            breadcrumbs.append(i18n(page.titleKey, locale))
        }
        if let header = headers[entry.section], header != title, !breadcrumbs.contains(header) {
            breadcrumbs.append(header)
        }
        let aliases = (titles.aliases[id] ?? []).filter { $0 != title }
        let record = AyuSearchRecord(id: id, entry: entry, target: target, title: title, symbol: symbol, tint: tint, note: note, fields: AyuGramFuzzySearch.Fields(title: title, aliases: aliases, keywords: keywords, phrases: phrases, breadcrumbs: breadcrumbs, weight: weight))
        owners[id] = record
        result.append(record)
    }
    let state = AyuSearchRowState(canEditContentSettings: context.currentAppConfiguration.with { $0 }.sgWebSettings.global.canEditSettings)
    for row in titles.rows where state.isAvailable(row.row) {
        let nested = ayuSearchNestedPage(row.row.link)
        let owner = owners["link." + (nested?.owner ?? row.row.link)]
        let missing = state.parents(row.row.key).filter { !$0.isOn }.map { i18n($0.key, locale) }
        let fallback = ayuSearchFallbackKey(row.row.key).map { i18n($0, locale) }
        let target: AyuSearchTarget
        switch row.row.link {
        case "customIcon":
            target = .customIcon
        case "sendingRules":
            target = .sendingRules
        case "bioNowPlaying":
            target = .bioNowPlaying(row: row.title, fallback: fallback)
        case "chatBackground":
            target = .chatBackground(row: row.title)
        default:
            guard let owner, case let .link(link, _) = owner.target else {
                continue
            }
            if link == .profileExtras, let fallback {
                target = .profileExtras(row: row.title, fallback: fallback)
            } else {
                target = .link(link, row: missing.first ?? row.title)
            }
        }
        guard owner != nil || row.row.link == "customIcon" else {
            continue
        }
        var breadcrumbs = owner.map { $0.fields.breadcrumbs + [$0.title] } ?? []
        if let nested {
            breadcrumbs.append(i18n(nested.title, locale))
        }
        let fields = AyuGramFuzzySearch.Fields(title: row.title, aliases: row.aliases, keywords: ayuSearchRowKeywords[row.row.key] ?? [], breadcrumbs: breadcrumbs, weight: 0.93)
        result.append(AyuSearchRecord(id: "row." + row.row.link + "." + row.row.key, entry: nil, target: target, title: row.title, symbol: owner?.symbol ?? "app.fill", tint: owner?.tint ?? .purple, note: missing.isEmpty ? nil : i18n("Ayu.Search.NeedsLegacyGlass", locale, missing.joined(separator: ", ")), fields: fields))
    }
    return result
}

private func ayuSearchEntries(_ search: AyuGramSettingsSearchSession.State, context: AccountContext, data: PresentationData) -> [AyuScreenEntry]? {
    let locale = data.strings.baseLanguageCode
    let records = ayuSearchRecords(context: context, data: data)
    let outcome = AyuGramFuzzySearch.search(records, query: search.query, fields: { $0.fields })
    if outcome.matches.isEmpty {
        return outcome.isFiller ? nil : [.footer(id: search.emptyId, section: .search, text: i18n("Ayu.Search.Empty", locale))]
    }
    var result: [AyuScreenEntry] = [.header(id: search.headerId, section: .search, text: i18n(outcome.isPartial ? "Ayu.Search.Similar" : "Ayu.Search.Results", locale))]
    for (index, match) in outcome.matches.prefix(AyuGramSettingsSearchSession.State.maximumRowCount).enumerated() {
        let record = records[match.index]
        let path = record.path
        switch record.entry {
        case let .toggle(_, _, key, symbol, tint, title, subtitle, value, enabled):
            let detail = [path, record.note, subtitle].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: "\n")
            result.append(.foundToggle(id: search.rowId(index: index, kind: .toggle), key: key, symbol: symbol, tint: tint, title: title, detail: detail, value: value, enabled: enabled, target: record.target))
        case let .rule(_, rule, symbol, tint, title, subtitle, value, enabled):
            result.append(.foundRule(id: search.rowId(index: index, kind: .toggle), rule: rule, symbol: symbol, tint: tint, title: title, detail: path.isEmpty ? subtitle : path + "\n" + subtitle, value: value, enabled: enabled, target: record.target))
        default:
            var label = ""
            if case let .link(_, _, _, _, _, _, value) = record.entry {
                label = value
            } else if case let .messageStyle(_, _, _, look) = record.entry {
                label = i18n(AyuGramMessageStyle.current(look).ayuTitleKey, locale)
            }
            let place = [path, match.reason ?? ""].filter { !$0.isEmpty }.joined(separator: ": ")
            let detail = [place, record.note ?? ""].filter { !$0.isEmpty }.joined(separator: "\n")
            result.append(.found(id: search.rowId(index: index, kind: .link), symbol: record.symbol, tint: record.tint, title: record.title, detail: detail, label: label, target: record.target))
        }
    }
    return result
}

public struct AyuGramSettingsSearchEntry {
    public let id: String
    public let title: String
    public let fields: AyuGramFuzzySearch.Fields
    public let icon: UIImage?
    public let open: (AccountContext, @escaping (ViewController) -> Void) -> Void
}

public func ayuGramSettingsSearchEntries(context: AccountContext) -> [AyuGramSettingsSearchEntry] {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let root = AyuGramSettingsSearchEntry(id: "ayugram.root", title: "AyuGram", fields: AyuGramFuzzySearch.Fields(title: "AyuGram", keywords: ["аюграм", "аю", "ayu", "настройки аюграм", "налаштування аюграм", "ayugram settings"]), icon: ayuGramRowIcon("sparkles", color: AyuGramRowColor.purple), open: { context, push in
        push(ayuGramSettingsScreen(context: context))
    })
    return [root] + ayuSearchRecords(context: context, data: data).map { record in
        let target = record.target
        var title = record.title
        var aliases = record.fields.aliases
        if target == .link(.appearance, row: nil) {
            aliases.insert(title, at: 0)
            title = i18n("Ayu.Search.Appearance", data.strings.baseLanguageCode)
        }
        let icon: UIImage
        if case let .link(link, row) = target, row == nil {
            icon = ayuScreenLinkIcon(link, symbol: record.symbol, tint: record.tint)
        } else {
            icon = ayuGramRowIcon(record.symbol, color: record.tint.color)
        }
        let fields = AyuGramFuzzySearch.Fields(title: title, aliases: aliases, keywords: record.fields.keywords, phrases: record.fields.phrases, breadcrumbs: ["AyuGram"] + record.fields.breadcrumbs, weight: record.fields.weight * 0.9)
        return AyuGramSettingsSearchEntry(id: "ayugram." + record.id, title: title, fields: fields, icon: icon, open: { context, push in
            ayuScreenOpenTarget(context: context, target: target, push: push, present: { controller in
                context.sharedContext.mainWindow?.present(controller, on: .root)
            })
        })
    }
}
