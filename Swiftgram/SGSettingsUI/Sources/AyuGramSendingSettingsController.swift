import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import ItemListUI
import PromptUI
import SGSimpleSettings
import SGStrings

private enum AyuSendingSection: Int32 {
    case preview
    case text
    case replies
    case input
}

private enum AyuSendingToggle: Equatable {
    case wordReplacement, tidySpaces, antiCaps, capitalizeFirst, hyperlink, skipBots
    case autoQuote, autoQuoteSkipComments, anonymousStickers, withoutVia, keepInlineCaption
    case sendOnReturn, hideSendAs
}

private enum AyuSendingLink: Equatable {
    case sample, rules, hyperlinkTarget
}

private final class AyuSendingArguments {
    var context: AccountContext?
    let toggle: (AyuSendingToggle, Bool) -> Void
    let open: (AyuSendingLink) -> Void

    init(toggle: @escaping (AyuSendingToggle, Bool) -> Void, open: @escaping (AyuSendingLink) -> Void) {
        self.toggle = toggle
        self.open = open
    }
}

private enum AyuSendingEntry: ItemListNodeEntry {
    case preview(id: Int, before: String, after: AyuSendingText, beforeTitle: String, afterTitle: String, unchangedTitle: String, mention: String?)
    case header(id: Int, section: AyuSendingSection, text: String)
    case toggle(id: Int, section: AyuSendingSection, key: AyuSendingToggle, symbol: String, color: UIColor, title: String, subtitle: String?, value: Bool)
    case link(id: Int, section: AyuSendingSection, link: AyuSendingLink, symbol: String?, color: UIColor, title: String, label: String)
    case footer(id: Int, section: AyuSendingSection, text: String)

    var section: ItemListSectionId {
        switch self {
        case .preview:
            return AyuSendingSection.preview.rawValue
        case let .header(_, section, _), let .footer(_, section, _):
            return section.rawValue
        case let .toggle(_, section, _, _, _, _, _, _):
            return section.rawValue
        case let .link(_, section, _, _, _, _, _):
            return section.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .preview(id, _, _, _, _, _, _), let .header(id, _, _), let .footer(id, _, _):
            return id
        case let .toggle(id, _, _, _, _, _, _, _):
            return id
        case let .link(id, _, _, _, _, _, _):
            return id
        }
    }

    static func <(lhs: AyuSendingEntry, rhs: AyuSendingEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let arguments = arguments as! AyuSendingArguments
        switch self {
        case let .preview(_, before, after, beforeTitle, afterTitle, unchangedTitle, mention):
            return AyuGramSendingPreviewItem(context: arguments.context, data: presentationData, before: before, after: after, beforeTitle: beforeTitle, afterTitle: afterTitle, unchangedTitle: unchangedTitle, mentionTitle: mention, sectionId: self.section)
        case let .header(_, _, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .toggle(_, _, key, symbol, color, title, subtitle, value):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon(symbol, color: color), title: title, text: subtitle, value: value, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.toggle(key, value)
            })
        case let .link(_, _, link, symbol, color, title, label):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: symbol.flatMap { ayuGramRowIcon($0, color: color) }, title: title, label: label, sectionId: self.section, style: .blocks, action: {
                arguments.open(link)
            })
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        }
    }
}

func ayuSendingDefaultSample(locale: String) -> String {
    return i18n("Ayu.Sending.PreviewSample", locale)
}

func ayuSendingPreviewSample(locale: String) -> String {
    let custom = AyuGramSending.settings.previewSample
    return custom.isEmpty ? ayuSendingDefaultSample(locale: locale) : custom
}

private func ayuSendingEntries(data: PresentationData, accountPeerId: Int64) -> [AyuSendingEntry] {
    let locale = data.strings.baseLanguageCode
    let s: (String) -> String = { i18n($0, locale) }
    let settings = AyuGramSending.settings
    let simple = SGSimpleSettings.shared
    let sample = ayuSendingPreviewSample(locale: locale)
    let targetId = settings.hyperlinkTargets["\(accountPeerId)"]
    let hasTarget = settings.hyperlink && targetId != nil
    let after = AyuSendingPipeline.run(AyuSendingText(text: sample, entities: []), settings: settings, context: AyuSendingContext(isBot: false, isSavedMessages: false, hasHyperlinkTarget: hasTarget))
    let mention = hasTarget ? targetId.flatMap { settings.hyperlinkTitles["\($0)"] } : nil

    var entries: [AyuSendingEntry] = []
    entries.append(.preview(id: 1, before: sample, after: after, beforeTitle: s("Ayu.Sending.PreviewBefore"), afterTitle: s("Ayu.Sending.PreviewAfter"), unchangedTitle: s("Ayu.Sending.PreviewUnchanged"), mention: mention.map { "→ " + $0 }))
    entries.append(.link(id: 2, section: .preview, link: .sample, symbol: "character.cursor.ibeam", color: AyuGramRowColor.gray, title: s("Ayu.Sending.Sample"), label: settings.previewSample.isEmpty ? s("Ayu.Sending.SampleDefault") : ""))

    entries.append(.header(id: 10, section: .text, text: s("Ayu.Sending.TextHeader")))
    entries.append(.toggle(id: 11, section: .text, key: .wordReplacement, symbol: "arrow.left.arrow.right", color: AyuGramRowColor.indigo, title: s("Ayu.Sending.WordReplacement"), subtitle: s("Ayu.Sending.WordReplacementInfo"), value: settings.wordReplacement))
    if settings.wordReplacement {
        let active = settings.rules.filter { $0.enabled }.count
        let label = settings.rules.isEmpty ? s("Ayu.Sending.RulesNone") : i18n("Ayu.Sending.RulesCount", locale, "\(active)", "\(settings.rules.count)")
        entries.append(.link(id: 12, section: .text, link: .rules, symbol: "list.bullet.rectangle", color: AyuGramRowColor.indigo, title: s("Ayu.Sending.Rules"), label: label))
    }
    entries.append(.toggle(id: 13, section: .text, key: .tidySpaces, symbol: "text.alignleft", color: AyuGramRowColor.teal, title: s("Ayu.Sending.TidySpaces"), subtitle: s("Ayu.Sending.TidySpacesInfo"), value: settings.tidySpaces))
    entries.append(.toggle(id: 14, section: .text, key: .antiCaps, symbol: "textformat.size.smaller", color: AyuGramRowColor.orange, title: s("Ayu.Sending.AntiCaps"), subtitle: s("Ayu.Sending.AntiCapsInfo"), value: settings.antiCaps))
    entries.append(.toggle(id: 15, section: .text, key: .capitalizeFirst, symbol: "textformat", color: AyuGramRowColor.green, title: s("Ayu.Sending.Capitalize"), subtitle: s("Ayu.Sending.CapitalizeInfo"), value: settings.capitalizeFirst))
    entries.append(.toggle(id: 16, section: .text, key: .hyperlink, symbol: "person.crop.circle.badge.questionmark", color: AyuGramRowColor.blue, title: s("Ayu.Sending.Hyperlink"), subtitle: s("Ayu.Sending.HyperlinkInfo"), value: settings.hyperlink))
    if settings.hyperlink {
        let label = targetId.flatMap { settings.hyperlinkTitles["\($0)"] } ?? (targetId.map { "\($0)" } ?? s("Ayu.Sending.HyperlinkNone"))
        entries.append(.link(id: 17, section: .text, link: .hyperlinkTarget, symbol: "at", color: AyuGramRowColor.blue, title: s("Ayu.Sending.HyperlinkTarget"), label: label))
    }
    entries.append(.toggle(id: 18, section: .text, key: .skipBots, symbol: "cpu", color: AyuGramRowColor.gray, title: s("Ayu.Sending.SkipBots"), subtitle: s("Ayu.Sending.SkipBotsInfo"), value: settings.skipBots))
    entries.append(.footer(id: 19, section: .text, text: s("Ayu.Sending.TextFooter")))

    entries.append(.header(id: 30, section: .replies, text: s("Ayu.Sending.RepliesHeader")))
    entries.append(.toggle(id: 31, section: .replies, key: .autoQuote, symbol: "text.quote", color: AyuGramRowColor.purple, title: s("Ayu.Sending.AutoQuote"), subtitle: s("Ayu.Sending.AutoQuoteInfo"), value: settings.autoQuote))
    if settings.autoQuote {
        entries.append(.toggle(id: 32, section: .replies, key: .autoQuoteSkipComments, symbol: "bubble.left.and.bubble.right", color: AyuGramRowColor.purple, title: s("Ayu.Sending.AutoQuoteSkipComments"), subtitle: nil, value: settings.autoQuoteSkipComments))
    }
    entries.append(.toggle(id: 33, section: .replies, key: .anonymousStickers, symbol: "eye.slash.fill", color: AyuGramRowColor.pink, title: s("Ayu.Sending.AnonymousStickers"), subtitle: s("Ayu.Sending.AnonymousStickersInfo"), value: settings.anonymousStickers))
    entries.append(.toggle(id: 34, section: .replies, key: .withoutVia, symbol: "link.badge.plus", color: AyuGramRowColor.orange, title: s("Ayu.Sending.WithoutVia"), subtitle: s("Ayu.Sending.WithoutViaInfo"), value: settings.withoutVia))
    if settings.withoutVia {
        entries.append(.toggle(id: 35, section: .replies, key: .keepInlineCaption, symbol: "captions.bubble", color: AyuGramRowColor.orange, title: s("Ayu.Sending.KeepCaption"), subtitle: nil, value: settings.keepInlineCaption))
    }

    entries.append(.header(id: 50, section: .input, text: s("Ayu.Sending.InputHeader")))
    entries.append(.toggle(id: 51, section: .input, key: .sendOnReturn, symbol: "return", color: AyuGramRowColor.teal, title: s("Ayu.Sending.SendOnReturn"), subtitle: s("Ayu.Sending.SendOnReturnInfo"), value: simple.sendWithReturnKey))
    entries.append(.toggle(id: 52, section: .input, key: .hideSendAs, symbol: "person.crop.circle.badge.xmark", color: AyuGramRowColor.gray, title: s("Ayu.Sending.HideSendAs"), subtitle: s("Ayu.Sending.HideSendAsInfo"), value: simple.disableSendAsButton))
    entries.append(.footer(id: 53, section: .input, text: s("Ayu.LocalOnly")))
    return entries
}

private func ayuSendingChangesSignal() -> Signal<Int, NoError> {
    return Signal { subscriber in
        var version = 0
        subscriber.putNext(version)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramSending.didChange, object: nil, queue: .main, using: { _ in
            version += 1
            subscriber.putNext(version)
        })
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
        }
    }
}

public func ayuGramSendingSettingsController(context: AccountContext) -> ViewController {
    var pushImpl: ((ViewController) -> Void)?
    var presentImpl: ((ViewController) -> Void)?
    let accountPeerId = context.account.peerId.toInt64()

    let arguments = AyuSendingArguments(toggle: { key, value in
        switch key {
        case .sendOnReturn:
            SGSimpleSettings.shared.sendWithReturnKey = value
            NotificationCenter.default.post(name: AyuGramSending.didChange, object: nil)
            return
        case .hideSendAs:
            SGSimpleSettings.shared.disableSendAsButton = value
            NotificationCenter.default.post(name: AyuGramSending.didChange, object: nil)
            return
        default:
            break
        }
        AyuGramSending.update { settings in
            switch key {
            case .wordReplacement: settings.wordReplacement = value
            case .tidySpaces: settings.tidySpaces = value
            case .antiCaps: settings.antiCaps = value
            case .capitalizeFirst: settings.capitalizeFirst = value
            case .hyperlink: settings.hyperlink = value
            case .skipBots: settings.skipBots = value
            case .autoQuote: settings.autoQuote = value
            case .autoQuoteSkipComments: settings.autoQuoteSkipComments = value
            case .anonymousStickers: settings.anonymousStickers = value
            case .withoutVia: settings.withoutVia = value
            case .keepInlineCaption: settings.keepInlineCaption = value
            case .sendOnReturn, .hideSendAs: break
            }
        }
        if key == .hyperlink && value && AyuGramSending.settings.hyperlinkTargets["\(accountPeerId)"] == nil {
            ayuSendingEditHyperlinkTarget(context: context, present: { presentImpl?($0) })
        }
    }, open: { link in
        switch link {
        case .sample:
            let data = context.sharedContext.currentPresentationData.with { $0 }
            let locale = data.strings.baseLanguageCode
            presentImpl?(promptController(context: context, text: i18n("Ayu.Sending.SamplePrompt", locale), value: ayuSendingPreviewSample(locale: locale), characterLimit: 500, apply: { value in
                guard let value else {
                    return
                }
                let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
                AyuGramSending.update { settings in
                    settings.previewSample = trimmed.isEmpty || value == ayuSendingDefaultSample(locale: locale) ? "" : value
                }
            }))
        case .rules:
            pushImpl?(ayuGramSendingRulesController(context: context))
        case .hyperlinkTarget:
            ayuSendingEditHyperlinkTarget(context: context, present: { presentImpl?($0) })
        }
    })
    arguments.context = context

    let signal = combineLatest(context.sharedContext.presentationData, ayuSendingChangesSignal())
    |> deliverOnMainQueue
    |> map { data, _ -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = data.strings.baseLanguageCode
        let entries = ayuSendingEntries(data: data, accountPeerId: accountPeerId)
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(i18n("Ayu.Sending.Title", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks, animateChanges: true), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    pushImpl = { [weak controller] next in
        (controller?.navigationController as? NavigationController)?.pushViewController(next)
    }
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    return controller
}

private func ayuSendingEditHyperlinkTarget(context: AccountContext, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let accountKey = "\(context.account.peerId.toInt64())"
    let settings = AyuGramSending.settings
    let current = settings.hyperlinkTargets[accountKey].map { id -> String in
        if let title = settings.hyperlinkUsernames[accountKey], !title.isEmpty {
            return "@" + title
        }
        return "\(id)"
    }
    let showError: (String) -> Void = { text in
        present(textAlertController(context: context, title: nil, text: text, actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})]))
    }
    present(promptController(context: context, text: i18n("Ayu.Sending.HyperlinkPrompt", locale), subtitle: i18n("Ayu.Sending.HyperlinkPromptInfo", locale), value: current, placeholder: "@username", characterLimit: 64, apply: { value in
        guard let value else {
            return
        }
        var trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            AyuGramSending.update { settings in
                settings.hyperlinkTargets.removeValue(forKey: accountKey)
                settings.hyperlinkUsernames.removeValue(forKey: accountKey)
            }
            return
        }
        if trimmed.hasPrefix("https://t.me/") {
            trimmed = String(trimmed.dropFirst("https://t.me/".count))
        } else if trimmed.hasPrefix("t.me/") {
            trimmed = String(trimmed.dropFirst("t.me/".count))
        }
        if trimmed.hasPrefix("@") {
            trimmed.removeFirst()
        }
        let apply: (EnginePeer?) -> Void = { peer in
            guard let peer else {
                showError(i18n("Ayu.Sending.HyperlinkNotFound", locale))
                return
            }
            guard case .user = peer else {
                showError(i18n("Ayu.Sending.HyperlinkNotUser", locale))
                return
            }
            let id = peer.id.toInt64()
            AyuGramSending.update { settings in
                settings.hyperlinkTargets[accountKey] = id
                settings.hyperlinkTitles["\(id)"] = peer.compactDisplayTitle
                settings.hyperlinkUsernames[accountKey] = peer.addressName ?? ""
            }
        }
        if let id = Int64(trimmed), id > 0 {
            let peerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(id))
            let _ = (context.engine.data.get(TelegramEngine.EngineData.Item.Peer.Peer(id: peerId))
            |> deliverOnMainQueue).startStandalone(next: { peer in
                apply(peer)
            })
            return
        }
        let _ = (context.engine.peers.resolvePeerByName(name: trimmed, referrer: nil)
        |> mapToSignal { result -> Signal<EnginePeer?, NoError> in
            guard case let .result(peer) = result else {
                return .complete()
            }
            return .single(peer)
        }
        |> take(1)
        |> deliverOnMainQueue).startStandalone(next: { peer in
            apply(peer)
        })
    }))
}

private enum AyuSendingRulesSection: Int32 {
    case add
    case rules
}

private enum AyuSendingRulesEntry: ItemListNodeEntry {
    case add(id: Int, title: String)
    case rule(id: Int, ruleId: String, title: String, subtitle: String, enabled: Bool)
    case footer(id: Int, section: AyuSendingRulesSection, text: String)

    var section: ItemListSectionId {
        switch self {
        case .add:
            return AyuSendingRulesSection.add.rawValue
        case .rule:
            return AyuSendingRulesSection.rules.rawValue
        case let .footer(_, section, _):
            return section.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .add(id, _), let .footer(id, _, _):
            return id
        case let .rule(id, _, _, _, _):
            return id
        }
    }

    static func <(lhs: AyuSendingRulesEntry, rhs: AyuSendingRulesEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let arguments = arguments as! AyuSendingRulesArguments
        switch self {
        case let .add(_, title):
            return ItemListActionItem(presentationData: presentationData, systemStyle: .glass, title: title, kind: .generic, alignment: .natural, sectionId: self.section, style: .blocks, action: {
                arguments.edit(nil)
            })
        case let .rule(_, ruleId, title, subtitle, enabled):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: title, text: subtitle, value: enabled, maximumNumberOfLines: 2, sectionId: self.section, style: .blocks, updated: { value in
                arguments.setEnabled(ruleId, value)
            }, action: {
                arguments.edit(ruleId)
            }, longTapAction: {
                arguments.more(ruleId)
            })
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        }
    }
}

private final class AyuSendingRulesArguments {
    let edit: (String?) -> Void
    let setEnabled: (String, Bool) -> Void
    let more: (String) -> Void

    init(edit: @escaping (String?) -> Void, setEnabled: @escaping (String, Bool) -> Void, more: @escaping (String) -> Void) {
        self.edit = edit
        self.setEnabled = setEnabled
        self.more = more
    }
}

private func ayuSendingRuleSubtitle(_ rule: AyuSendingRule, locale: String) -> String {
    var parts: [String] = []
    if rule.isRegex {
        parts.append(i18n("Ayu.Sending.Rule.RegexShort", locale))
    }
    if rule.wholeWord {
        parts.append(i18n("Ayu.Sending.Rule.WholeWordShort", locale))
    }
    if rule.caseSensitive {
        parts.append(i18n("Ayu.Sending.Rule.CaseShort", locale))
    }
    if !rule.isValid {
        parts.append(i18n("Ayu.Sending.Rule.Invalid", locale))
    }
    return parts.joined(separator: " · ")
}

func ayuGramSendingRulesController(context: AccountContext) -> ViewController {
    var pushImpl: ((ViewController) -> Void)?
    var presentImpl: ((ViewController) -> Void)?

    let arguments = AyuSendingRulesArguments(edit: { ruleId in
        pushImpl?(ayuGramSendingRuleEditorController(context: context, ruleId: ruleId))
    }, setEnabled: { ruleId, value in
        AyuGramSending.update { settings in
            if let index = settings.rules.firstIndex(where: { $0.id == ruleId }) {
                settings.rules[index].enabled = value
            }
        }
    }, more: { ruleId in
        let data = context.sharedContext.currentPresentationData.with { $0 }
        let locale = data.strings.baseLanguageCode
        let sheet = ActionSheetController(presentationData: data)
        let rules = AyuGramSending.settings.rules
        guard let index = rules.firstIndex(where: { $0.id == ruleId }) else {
            return
        }
        var items: [ActionSheetItem] = []
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Sending.Rule.Edit", locale), action: { [weak sheet] in
            sheet?.dismissAnimated()
            pushImpl?(ayuGramSendingRuleEditorController(context: context, ruleId: ruleId))
        }))
        if index > 0 {
            items.append(ActionSheetButtonItem(title: i18n("Ayu.Sending.Rule.MoveUp", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramSending.update { settings in
                    if let current = settings.rules.firstIndex(where: { $0.id == ruleId }), current > 0 {
                        settings.rules.swapAt(current, current - 1)
                    }
                }
            }))
        }
        if index < rules.count - 1 {
            items.append(ActionSheetButtonItem(title: i18n("Ayu.Sending.Rule.MoveDown", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramSending.update { settings in
                    if let current = settings.rules.firstIndex(where: { $0.id == ruleId }), current < settings.rules.count - 1 {
                        settings.rules.swapAt(current, current + 1)
                    }
                }
            }))
        }
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Sending.Rule.Delete", locale), color: .destructive, action: { [weak sheet] in
            sheet?.dismissAnimated()
            AyuGramSending.update { settings in
                settings.rules.removeAll(where: { $0.id == ruleId })
            }
        }))
        sheet.setItemGroups([
            ActionSheetItemGroup(items: items),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: data.strings.Common_Cancel, action: { [weak sheet] in
                sheet?.dismissAnimated()
            })])
        ])
        presentImpl?(sheet)
    })

    let signal = combineLatest(context.sharedContext.presentationData, ayuSendingChangesSignal())
    |> deliverOnMainQueue
    |> map { data, _ -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = data.strings.baseLanguageCode
        let rules = AyuGramSending.settings.rules
        var entries: [AyuSendingRulesEntry] = []
        entries.append(.add(id: 1, title: i18n("Ayu.Sending.Rule.Add", locale)))
        entries.append(.footer(id: 2, section: .add, text: i18n(rules.isEmpty ? "Ayu.Sending.RulesEmpty" : "Ayu.Sending.RulesHint", locale)))
        for (index, rule) in rules.enumerated() {
            let replacement = rule.replacement.isEmpty ? i18n("Ayu.Sending.Rule.Remove", locale) : "«\(rule.replacement)»"
            entries.append(.rule(id: 100 + index, ruleId: rule.id, title: "«\(rule.source)» → \(replacement)", subtitle: ayuSendingRuleSubtitle(rule, locale: locale), enabled: rule.enabled))
        }
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(i18n("Ayu.Sending.Rules", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks, animateChanges: true), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    pushImpl = { [weak controller] next in
        (controller?.navigationController as? NavigationController)?.pushViewController(next)
    }
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    return controller
}

private enum AyuSendingRuleEditorSection: Int32 {
    case fields
    case replacement
    case options
    case test
    case delete
}

private enum AyuSendingRuleEditorField: Equatable {
    case source, replacement
}

private enum AyuSendingRuleEditorOption: Equatable {
    case wholeWord, caseSensitive, regex
}

private enum AyuSendingRuleEditorEntry: ItemListNodeEntry {
    case header(id: Int, section: AyuSendingRuleEditorSection, text: String)
    case input(id: Int, field: AyuSendingRuleEditorField, value: String, placeholder: String)
    case option(id: Int, option: AyuSendingRuleEditorOption, title: String, subtitle: String?, value: Bool)
    case test(id: Int, before: String, after: AyuSendingText, beforeTitle: String, afterTitle: String, unchangedTitle: String)
    case footer(id: Int, section: AyuSendingRuleEditorSection, text: String)
    case delete(id: Int, title: String)

    var section: ItemListSectionId {
        switch self {
        case let .header(_, section, _), let .footer(_, section, _):
            return section.rawValue
        case let .input(_, field, _, _):
            return (field == .source ? AyuSendingRuleEditorSection.fields : AyuSendingRuleEditorSection.replacement).rawValue
        case .option:
            return AyuSendingRuleEditorSection.options.rawValue
        case .test:
            return AyuSendingRuleEditorSection.test.rawValue
        case .delete:
            return AyuSendingRuleEditorSection.delete.rawValue
        }
    }

    var stableId: Int {
        switch self {
        case let .header(id, _, _), let .footer(id, _, _):
            return id
        case let .input(id, _, _, _):
            return id
        case let .option(id, _, _, _, _):
            return id
        case let .test(id, _, _, _, _, _):
            return id
        case let .delete(id, _):
            return id
        }
    }

    static func <(lhs: AyuSendingRuleEditorEntry, rhs: AyuSendingRuleEditorEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let arguments = arguments as! AyuSendingRuleEditorArguments
        switch self {
        case let .header(_, _, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .input(_, field, value, placeholder):
            return ItemListSingleLineInputItem(presentationData: presentationData, systemStyle: .glass, title: NSAttributedString(), text: value, placeholder: placeholder, type: .regular(capitalization: false, autocorrection: false), clearType: .always, maxLength: field == .source ? 256 : 1024, sectionId: self.section, textUpdated: { text in
                arguments.updateField(field, text)
            }, action: {})
        case let .option(_, option, title, subtitle, value):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: title, text: subtitle, value: value, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                arguments.updateOption(option, value)
            })
        case let .test(_, before, after, beforeTitle, afterTitle, unchangedTitle):
            return AyuGramSendingPreviewItem(context: arguments.context, data: presentationData, before: before, after: after, beforeTitle: beforeTitle, afterTitle: afterTitle, unchangedTitle: unchangedTitle, mentionTitle: nil, sectionId: self.section)
        case let .footer(_, _, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        case let .delete(_, title):
            return ItemListActionItem(presentationData: presentationData, systemStyle: .glass, title: title, kind: .destructive, alignment: .center, sectionId: self.section, style: .blocks, action: {
                arguments.delete()
            })
        }
    }
}

private final class AyuSendingRuleEditorArguments {
    var context: AccountContext?
    let updateField: (AyuSendingRuleEditorField, String) -> Void
    let updateOption: (AyuSendingRuleEditorOption, Bool) -> Void
    let delete: () -> Void

    init(updateField: @escaping (AyuSendingRuleEditorField, String) -> Void, updateOption: @escaping (AyuSendingRuleEditorOption, Bool) -> Void, delete: @escaping () -> Void) {
        self.updateField = updateField
        self.updateOption = updateOption
        self.delete = delete
    }
}

private func ayuSendingRuleTestSample(_ rule: AyuSendingRule, locale: String) -> String {
    let sample = ayuSendingPreviewSample(locale: locale)
    if rule.isRegex || rule.source.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
        return sample
    }
    if sample.range(of: rule.source, options: rule.caseSensitive ? [] : [.caseInsensitive]) != nil {
        return sample
    }
    return i18n("Ayu.Sending.Rule.TestSample", locale, rule.source)
}

func ayuGramSendingRuleEditorController(context: AccountContext, ruleId: String?) -> ViewController {
    let existing = ruleId.flatMap { id in AyuGramSending.settings.rules.first(where: { $0.id == id }) }
    let initial = existing ?? AyuSendingRule(source: "", replacement: "")
    let draft = ValuePromise<AyuSendingRule>(initial, ignoreRepeated: true)
    let draftValue = Atomic<AyuSendingRule>(value: initial)
    let updateDraft: ((inout AyuSendingRule) -> Void) -> Void = { f in
        draft.set(draftValue.modify { current in
            var updated = current
            f(&updated)
            return updated
        })
    }
    var dismissImpl: (() -> Void)?

    let arguments = AyuSendingRuleEditorArguments(updateField: { field, text in
        updateDraft { rule in
            switch field {
            case .source:
                rule.source = text
            case .replacement:
                rule.replacement = text
            }
        }
    }, updateOption: { option, value in
        updateDraft { rule in
            switch option {
            case .wholeWord:
                rule.wholeWord = value
            case .caseSensitive:
                rule.caseSensitive = value
            case .regex:
                rule.isRegex = value
            }
        }
    }, delete: {
        guard let ruleId else {
            return
        }
        AyuGramSending.update { settings in
            settings.rules.removeAll(where: { $0.id == ruleId })
        }
        dismissImpl?()
    })
    arguments.context = context

    let signal = combineLatest(context.sharedContext.presentationData, draft.get())
    |> deliverOnMainQueue
    |> map { data, rule -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = data.strings.baseLanguageCode
        let s: (String) -> String = { i18n($0, locale) }
        var entries: [AyuSendingRuleEditorEntry] = []
        entries.append(.header(id: 1, section: .fields, text: s("Ayu.Sending.Rule.Source")))
        entries.append(.input(id: 2, field: .source, value: rule.source, placeholder: s(rule.isRegex ? "Ayu.Sending.Rule.SourceRegexPlaceholder" : "Ayu.Sending.Rule.SourcePlaceholder")))
        entries.append(.header(id: 3, section: .replacement, text: s("Ayu.Sending.Rule.ReplacementHeader")))
        entries.append(.input(id: 4, field: .replacement, value: rule.replacement, placeholder: s("Ayu.Sending.Rule.ReplacementPlaceholder")))
        entries.append(.option(id: 10, option: .wholeWord, title: s("Ayu.Sending.Rule.WholeWord"), subtitle: s("Ayu.Sending.Rule.WholeWordInfo"), value: rule.wholeWord))
        entries.append(.option(id: 11, option: .caseSensitive, title: s("Ayu.Sending.Rule.CaseSensitive"), subtitle: s("Ayu.Sending.Rule.CaseSensitiveInfo"), value: rule.caseSensitive))
        entries.append(.option(id: 12, option: .regex, title: s("Ayu.Sending.Rule.Regex"), subtitle: s("Ayu.Sending.Rule.RegexInfo"), value: rule.isRegex))
        if rule.isRegex && !rule.source.isEmpty && !rule.isValid {
            entries.append(.footer(id: 13, section: .options, text: s("Ayu.Sending.Rule.RegexError")))
        }
        var testSettings = AyuSendingSettings()
        testSettings.wordReplacement = true
        var testRule = rule
        testRule.enabled = true
        testSettings.rules = [testRule]
        let sample = ayuSendingRuleTestSample(rule, locale: locale)
        let after = AyuSendingPipeline.run(AyuSendingText(text: sample, entities: []), settings: testSettings, context: AyuSendingContext(isBot: false, isSavedMessages: false, hasHyperlinkTarget: false))
        entries.append(.header(id: 20, section: .test, text: s("Ayu.Sending.Rule.Test")))
        entries.append(.test(id: 21, before: sample, after: after, beforeTitle: s("Ayu.Sending.PreviewBefore"), afterTitle: s("Ayu.Sending.PreviewAfter"), unchangedTitle: s("Ayu.Sending.PreviewUnchanged")))
        if ruleId != nil {
            entries.append(.delete(id: 30, title: s("Ayu.Sending.Rule.Delete")))
        }
        let canSave = rule.isValid
        let rightButton = ItemListNavigationButton(content: .text(data.strings.Common_Done), style: .bold, enabled: canSave, action: {
            let value = draftValue.with { $0 }
            guard value.isValid else {
                return
            }
            AyuGramSending.update { settings in
                if let index = settings.rules.firstIndex(where: { $0.id == value.id }) {
                    settings.rules[index] = value
                } else {
                    settings.rules.append(value)
                }
                settings.wordReplacement = true
            }
            dismissImpl?()
        })
        let state = ItemListControllerState(presentationData: ItemListPresentationData(data), title: .text(s(ruleId == nil ? "Ayu.Sending.Rule.NewTitle" : "Ayu.Sending.Rule.EditTitle")), leftNavigationButton: nil, rightNavigationButton: rightButton, backNavigationButton: ItemListBackButton(title: data.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(data), entries: entries, style: .blocks, focusItemTag: nil, animateChanges: false), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    dismissImpl = { [weak controller] in
        controller?.view.endEditing(true)
        let _ = (controller?.navigationController as? NavigationController)?.popViewController(animated: true)
    }
    return controller
}
