import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import TelegramUIPreferences
import PresentationDataUtils
import ItemListUI
import PromptUI
import SGSimpleSettings
import SGStrings

private enum AyuPanelsSection: Int32 {
    case preview
    case tabs
    case look
    case size
    case reset
}

private enum AyuPanelsToggle: Equatable {
    case titles, wide, search, newYear, hideBar
}

private enum AyuPanelsSlider: Equatable {
    case height, lift
}

private final class AyuPanelsArguments {
    let tapTab: (String) -> Void
    let toggle: (AyuPanelsToggle, Bool) -> Void
    let slide: (AyuPanelsSlider, Double) -> Void
    let reset: () -> Void

    init(tapTab: @escaping (String) -> Void, toggle: @escaping (AyuPanelsToggle, Bool) -> Void, slide: @escaping (AyuPanelsSlider, Double) -> Void, reset: @escaping () -> Void) {
        self.tapTab = tapTab
        self.toggle = toggle
        self.slide = slide
        self.reset = reset
    }
}

private enum AyuPanelsEntry: ItemListNodeEntry {
    case preview(id: Int, tabs: [AyuGramPanelsPreviewTab], showTitles: Bool, wide: Bool, search: Bool, hidden: Bool, height: Double, lift: Double, hint: String, hiddenText: String)
    case header(id: Int, section: AyuPanelsSection, text: String)
    case tab(id: Int, tabId: String, symbol: String, color: UIColor, title: String, label: String)
    case toggle(id: Int, key: AyuPanelsToggle, symbol: String, color: UIColor, title: String, subtitle: String, value: Bool, enabled: Bool)
    case slider(id: Int, key: AyuPanelsSlider, title: String, value: Double, range: ClosedRange<Double>, unit: String)
    case action(id: Int, title: String, enabled: Bool)
    case footer(id: Int, section: AyuPanelsSection, text: String)

    var section: ItemListSectionId {
        switch self {
        case .preview:
            return AyuPanelsSection.preview.rawValue
        case let .header(_, section, _), let .footer(_, section, _):
            return section.rawValue
        case .tab:
            return AyuPanelsSection.tabs.rawValue
        case .toggle:
            return AyuPanelsSection.look.rawValue
        case .slider:
            return AyuPanelsSection.size.rawValue
        case .action:
            return AyuPanelsSection.reset.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .preview(id, _, _, _, _, _, _, _, _, _):
            return id
        case let .header(id, _, _), let .footer(id, _, _):
            return id
        case let .tab(id, _, _, _, _, _):
            return id
        case let .toggle(id, _, _, _, _, _, _, _):
            return id
        case let .slider(id, _, _, _, _, _):
            return id
        case let .action(id, _, _):
            return id
        }
    }

    static func ==(lhs: AyuPanelsEntry, rhs: AyuPanelsEntry) -> Bool {
        switch (lhs, rhs) {
        case let (.preview(a0, a1, a2, a3, a4, a5, a6, a7, a8, a9), .preview(b0, b1, b2, b3, b4, b5, b6, b7, b8, b9)):
            return a0 == b0 && a1 == b1 && a2 == b2 && a3 == b3 && a4 == b4 && a5 == b5 && a6 == b6 && a7 == b7 && a8 == b8 && a9 == b9
        case let (.header(a0, a1, a2), .header(b0, b1, b2)):
            return a0 == b0 && a1 == b1 && a2 == b2
        case let (.footer(a0, a1, a2), .footer(b0, b1, b2)):
            return a0 == b0 && a1 == b1 && a2 == b2
        case let (.tab(a0, a1, a2, a3, a4, a5), .tab(b0, b1, b2, b3, b4, b5)):
            return a0 == b0 && a1 == b1 && a2 == b2 && a3.isEqual(b3) && a4 == b4 && a5 == b5
        case let (.toggle(a0, a1, a2, a3, a4, a5, a6, a7), .toggle(b0, b1, b2, b3, b4, b5, b6, b7)):
            return a0 == b0 && a1 == b1 && a2 == b2 && a3.isEqual(b3) && a4 == b4 && a5 == b5 && a6 == b6 && a7 == b7
        case let (.slider(a0, a1, a2, a3, a4, a5), .slider(b0, b1, b2, b3, b4, b5)):
            return a0 == b0 && a1 == b1 && a2 == b2 && a3 == b3 && a4 == b4 && a5 == b5
        case let (.action(a0, a1, a2), .action(b0, b1, b2)):
            return a0 == b0 && a1 == b1 && a2 == b2
        default:
            return false
        }
    }

    static func <(lhs: AyuPanelsEntry, rhs: AyuPanelsEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let arguments = arguments as! AyuPanelsArguments
        switch self {
        case let .preview(_, tabs, showTitles, wide, search, hidden, height, lift, hint, hiddenText):
            return AyuGramPanelsPreviewItem(data: presentationData, tabs: tabs, showTitles: showTitles, wide: wide, search: search, hidden: hidden, heightOffset: CGFloat(height), lift: CGFloat(lift), hint: hint, hiddenText: hiddenText, tapped: { id in
                arguments.tapTab(id)
            }, sectionId: self.section)
        case let .header(_, _, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .tab(_, tabId, symbol, color, title, label):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon(symbol, color: color), title: title, label: label, sectionId: self.section, style: .blocks, action: {
                arguments.tapTab(tabId)
            })
        case let .toggle(_, key, symbol, color, title, subtitle, value, enabled):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon(symbol, color: enabled ? color : AyuGramRowColor.gray), title: title, text: subtitle, value: value, enabled: enabled, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.toggle(key, value)
            })
        case let .slider(_, key, title, value, range, unit):
            return AyuGramPanelsSliderItem(data: presentationData, title: title, value: value, range: range, unit: unit, updated: { value in
                arguments.slide(key, value)
            }, sectionId: self.section)
        case let .action(_, title, enabled):
            return ItemListActionItem(presentationData: presentationData, systemStyle: .glass, title: title, kind: enabled ? .destructive : .disabled, alignment: .center, sectionId: self.section, style: .blocks, action: {
                if enabled {
                    arguments.reset()
                }
            })
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        }
    }
}

private func ayuPanelsSymbol(_ id: String) -> String {
    switch id {
    case AyuGramTabBarLayout.contacts:
        return "person.crop.circle.fill"
    case AyuGramTabBarLayout.calls:
        return "phone.fill"
    case AyuGramTabBarLayout.chats:
        return "bubble.left.and.bubble.right.fill"
    case AyuGramTabBarLayout.news:
        return "newspaper.fill"
    default:
        return "gearshape.fill"
    }
}

private func ayuPanelsColor(_ id: String) -> UIColor {
    switch id {
    case AyuGramTabBarLayout.contacts:
        return AyuGramRowColor.orange
    case AyuGramTabBarLayout.calls:
        return AyuGramRowColor.green
    case AyuGramTabBarLayout.chats:
        return AyuGramRowColor.blue
    case AyuGramTabBarLayout.news:
        return AyuGramRowColor.pink
    default:
        return AyuGramRowColor.gray
    }
}

private func ayuPanelsDefaultTitle(_ id: String, strings: PresentationStrings) -> String {
    switch id {
    case AyuGramTabBarLayout.contacts:
        return strings.Contacts_Title
    case AyuGramTabBarLayout.calls:
        return strings.Calls_TabTitle
    case AyuGramTabBarLayout.chats:
        return strings.DialogList_Title
    case AyuGramTabBarLayout.news:
        return strings.News_Title
    default:
        return strings.Settings_Title
    }
}

private func ayuPanelsNewsShown() -> Bool {
    return AyuGramTabBarLayout.newsAvailable && !AyuGramTabBarLayout.settings.hideNews
}

private func ayuPanelsIsVisible(_ id: String, calls: CallListSettings) -> Bool {
    switch id {
    case AyuGramTabBarLayout.contacts:
        return calls.showContactsTab && !ayuPanelsNewsShown()
    case AyuGramTabBarLayout.news:
        return ayuPanelsNewsShown()
    case AyuGramTabBarLayout.calls:
        return calls.showTab
    default:
        return true
    }
}

private func ayuPanelsEntries(data: PresentationData, calls: CallListSettings) -> [AyuPanelsEntry] {
    let locale = data.strings.baseLanguageCode
    let s: (String) -> String = { i18n($0, locale) }
    let layout = AyuGramTabBarLayout.settings
    let simple = SGSimpleSettings.shared
    let title: (String) -> String = { id in
        layout.titles[id] ?? ayuPanelsDefaultTitle(id, strings: data.strings)
    }
    let visible = layout.order.filter { ayuPanelsIsVisible($0, calls: calls) }

    var entries: [AyuPanelsEntry] = []
    entries.append(.preview(id: 1, tabs: visible.map { AyuGramPanelsPreviewTab(id: $0, title: title($0), symbol: ayuPanelsSymbol($0), newYear: AyuGramNewYearIcons.isActive) }, showTitles: simple.showTabNames, wide: simple.wideTabBar, search: simple.tabBarSearchEnabled, hidden: simple.hideTabBar, height: layout.heightOffset, lift: layout.lift, hint: s("Ayu.Panels.Hint"), hiddenText: s("Ayu.Panels.HiddenBar")))

    entries.append(.header(id: 10, section: .tabs, text: s("Ayu.Panels.TabsHeader")))
    for (index, id) in layout.order.enumerated() {
        if id == AyuGramTabBarLayout.news && !AyuGramTabBarLayout.newsAvailable {
            continue
        }
        var label = ""
        if id == AyuGramTabBarLayout.contacts && calls.showContactsTab && ayuPanelsNewsShown() {
            label = s("Ayu.Panels.ReplacedByNews")
        } else if !ayuPanelsIsVisible(id, calls: calls) {
            label = s("Ayu.Panels.Hidden")
        } else if layout.titles[id] != nil {
            label = ayuPanelsDefaultTitle(id, strings: data.strings)
        }
        entries.append(.tab(id: 11 + index, tabId: id, symbol: ayuPanelsSymbol(id), color: ayuPanelsIsVisible(id, calls: calls) ? ayuPanelsColor(id) : AyuGramRowColor.gray, title: title(id), label: label))
    }
    entries.append(.footer(id: 19, section: .tabs, text: s("Ayu.Panels.TabsFooter")))

    entries.append(.header(id: 20, section: .look, text: s("Ayu.Panels.LookHeader")))
    entries.append(.toggle(id: 21, key: .titles, symbol: "textformat", color: AyuGramRowColor.indigo, title: s("Ayu.Panels.Titles"), subtitle: s("Ayu.Panels.TitlesInfo"), value: simple.showTabNames, enabled: !simple.hideTabBar))
    entries.append(.toggle(id: 22, key: .wide, symbol: "arrow.left.and.right", color: AyuGramRowColor.teal, title: s("Ayu.Panels.Wide"), subtitle: s("Ayu.Panels.WideInfo"), value: simple.wideTabBar, enabled: !simple.hideTabBar))
    entries.append(.toggle(id: 23, key: .search, symbol: "magnifyingglass", color: AyuGramRowColor.blue, title: s("Ayu.Panels.Search"), subtitle: s("Ayu.Panels.SearchInfo"), value: simple.tabBarSearchEnabled, enabled: !simple.hideTabBar))
    entries.append(.toggle(id: 24, key: .newYear, symbol: "snowflake", color: AyuGramRowColor.teal, title: s("Ayu.Panels.NewYear"), subtitle: s("Ayu.Panels.NewYearInfo"), value: layout.newYearIcons, enabled: !simple.hideTabBar))
    entries.append(.toggle(id: 25, key: .hideBar, symbol: "eye.slash.fill", color: AyuGramRowColor.red, title: s("Ayu.Panels.HideBar"), subtitle: s("Ayu.Panels.HideBarInfo"), value: simple.hideTabBar, enabled: true))

    entries.append(.header(id: 30, section: .size, text: s("Ayu.Panels.SizeHeader")))
    entries.append(.slider(id: 31, key: .height, title: s("Ayu.Panels.Height"), value: layout.heightOffset, range: AyuGramTabBarLayout.heightRange, unit: s("Ayu.Panels.Unit")))
    entries.append(.slider(id: 32, key: .lift, title: s("Ayu.Panels.Lift"), value: layout.lift, range: AyuGramTabBarLayout.liftRange, unit: s("Ayu.Panels.Unit")))
    entries.append(.footer(id: 33, section: .size, text: s("Ayu.Panels.SizeFooter")))

    let isChanged = !layout.isDefault || simple.hideTabBar || simple.wideTabBar || !simple.showTabNames || !calls.showContactsTab || layout.hideNews
    entries.append(.action(id: 40, title: s("Ayu.Panels.Reset"), enabled: isChanged))
    return entries
}

private func ayuPanelsChangesSignal() -> Signal<Int, NoError> {
    return Signal { subscriber in
        var version = 0
        subscriber.putNext(version)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramTabBarLayout.didChange, object: nil, queue: .main, using: { _ in
            version += 1
            subscriber.putNext(version)
        })
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
        }
    }
}

public func ayuGramPanelsController(context: AccountContext) -> ViewController {
    var presentImpl: ((ViewController) -> Void)?
    let accountManager = context.sharedContext.accountManager
    let callSettingsPromise = Promise<CallListSettings>(CallListSettings.defaultSettings)
    callSettingsPromise.set(accountManager.sharedData(keys: [ApplicationSpecificSharedDataKeys.callListSettings])
    |> map { sharedData -> CallListSettings in
        return sharedData.entries[ApplicationSpecificSharedDataKeys.callListSettings]?.get(CallListSettings.self) ?? CallListSettings.defaultSettings
    })
    var currentCalls = CallListSettings.defaultSettings
    let callsDisposable = (callSettingsPromise.get() |> deliverOnMainQueue).startStrict(next: { value in
        currentCalls = value
    })

    let setVisible: (String, Bool) -> Void = { id, value in
        let _ = updateCallListSettingsInteractively(accountManager: accountManager, { settings in
            if id == AyuGramTabBarLayout.contacts {
                return settings.withUpdatedShowContactsTab(value)
            }
            return settings.withUpdatedShowTab(value)
        }).startStandalone()
    }

    let rename: (String) -> Void = { id in
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let current = AyuGramTabBarLayout.settings.titles[id] ?? ayuPanelsDefaultTitle(id, strings: data.strings)
        presentImpl?(promptController(context: context, text: i18n("Ayu.Panels.RenamePrompt", locale), value: current, placeholder: ayuPanelsDefaultTitle(id, strings: data.strings), characterLimit: AyuGramTabBarLayout.titleLimit, apply: { value in
            guard let value else {
                return
            }
            let trimmed = AyuGramTabBarLayout.cleanTitle(value)
            AyuGramTabBarLayout.update { settings in
                if trimmed.isEmpty || trimmed == ayuPanelsDefaultTitle(id, strings: data.strings) {
                    settings.titles.removeValue(forKey: id)
                } else {
                    settings.titles[id] = trimmed
                }
            }
        }))
    }

    let arguments = AyuPanelsArguments(tapTab: { id in
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let order = AyuGramTabBarLayout.settings.order
        guard let index = order.firstIndex(of: id) else {
            return
        }
        let sheet = ActionSheetController(presentationData: data)
        var items: [ActionSheetItem] = []
        items.append(ActionSheetTextItem(title: AyuGramTabBarLayout.settings.titles[id] ?? ayuPanelsDefaultTitle(id, strings: data.strings)))
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Panels.Rename", locale), action: { [weak sheet] in
            sheet?.dismissAnimated()
            rename(id)
        }))
        if index > 0 {
            items.append(ActionSheetButtonItem(title: i18n("Ayu.Panels.MoveLeft", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramTabBarLayout.update { settings in
                    settings.order.swapAt(index, index - 1)
                }
            }))
        }
        if index < order.count - 1 {
            items.append(ActionSheetButtonItem(title: i18n("Ayu.Panels.MoveRight", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramTabBarLayout.update { settings in
                    settings.order.swapAt(index, index + 1)
                }
            }))
        }
        if id == AyuGramTabBarLayout.news {
            let hidden = AyuGramTabBarLayout.settings.hideNews
            items.append(ActionSheetButtonItem(title: i18n(hidden ? "Ayu.Panels.ShowTab" : "Ayu.Panels.HideTab", locale), color: hidden ? .accent : .destructive, action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramTabBarLayout.update { settings in
                    settings.hideNews = !hidden
                }
            }))
        }
        if id == AyuGramTabBarLayout.contacts || id == AyuGramTabBarLayout.calls {
            let visible = id == AyuGramTabBarLayout.contacts ? currentCalls.showContactsTab : ayuPanelsIsVisible(id, calls: currentCalls)
            items.append(ActionSheetButtonItem(title: i18n(visible ? "Ayu.Panels.HideTab" : "Ayu.Panels.ShowTab", locale), color: visible ? .destructive : .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                setVisible(id, !visible)
            }))
        }
        if AyuGramTabBarLayout.settings.titles[id] != nil {
            items.append(ActionSheetButtonItem(title: i18n("Ayu.Panels.ResetName", locale), color: .destructive, action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramTabBarLayout.update { settings in
                    settings.titles.removeValue(forKey: id)
                }
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, color: .accent, font: .bold, action: { [weak sheet] in
                sheet?.dismissAnimated()
            })])
        ])
        presentImpl?(sheet)
    }, toggle: { key, value in
        switch key {
        case .titles:
            SGSimpleSettings.shared.showTabNames = value
        case .wide:
            SGSimpleSettings.shared.wideTabBar = value
        case .search:
            SGSimpleSettings.shared.tabBarSearchEnabled = value
        case .newYear:
            AyuGramTabBarLayout.update { $0.newYearIcons = value }
        case .hideBar:
            SGSimpleSettings.shared.hideTabBar = value
        }
        AyuGramTabBarLayout.notifyChanged()
    }, slide: { key, value in
        AyuGramTabBarLayout.update { settings in
            switch key {
            case .height:
                settings.heightOffset = value
            case .lift:
                settings.lift = value
            }
        }
    }, reset: {
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        presentImpl?(textAlertController(context: context, title: i18n("Ayu.Panels.Reset", locale), text: i18n("Ayu.Panels.ResetConfirm", locale), actions: [
            TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .destructiveAction, title: i18n("Ayu.Panels.ResetAction", locale), action: {
                SGSimpleSettings.shared.showTabNames = true
                SGSimpleSettings.shared.wideTabBar = false
                SGSimpleSettings.shared.hideTabBar = false
                AyuGramTabBarLayout.reset()
                AyuGramTabBarLayout.notifyChanged()
                let _ = updateCallListSettingsInteractively(accountManager: accountManager, { settings in
                    return settings.withUpdatedShowContactsTab(true)
                }).startStandalone()
            })
        ]))
    })

    let signal = combineLatest(context.sharedContext.presentationData, callSettingsPromise.get(), ayuPanelsChangesSignal())
    |> deliverOnMainQueue
    |> map { data, calls, _ -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = data.strings.baseLanguageCode
        let entries = ayuPanelsEntries(data: data, calls: calls)
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(i18n("Ayu.Panels.Title", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks, animateChanges: true), arguments))
    }
    |> afterDisposed {
        callsDisposable.dispose()
    }
    let controller = ItemListController(context: context, state: signal)
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    return controller
}
