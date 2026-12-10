import Foundation
import UIKit
import Display
import AccountContext
import TelegramPresentationData
import SGStrings
import SGSimpleSettings

struct AyuPowerRuleMeta {
    let symbol: String
    let tint: AyuGramPowerRuleTint
    let titleKey: String
    let infoKey: String
}

enum AyuGramPowerRuleTint {
    case blue, indigo, teal, purple, pink, orange, red, green
}

func ayuPowerRuleMetaBase(_ rule: AyuGramPowerRule) -> AyuPowerRuleMeta {
    switch rule {
    case .frameRate:
        return AyuPowerRuleMeta(symbol: "speedometer", tint: .blue, titleKey: "Ayu.PowerRule.FrameRate", infoKey: "Ayu.PowerRule.FrameRateInfo")
    case .resolution:
        return AyuPowerRuleMeta(symbol: "square.resize.down", tint: .indigo, titleKey: "Ayu.PowerRule.Resolution", infoKey: "Ayu.PowerRule.ResolutionInfo")
    case .blur:
        return AyuPowerRuleMeta(symbol: "drop.halffull", tint: .teal, titleKey: "Ayu.PowerRule.Blur", infoKey: "Ayu.PowerRule.BlurInfo")
    case .metal:
        return AyuPowerRuleMeta(symbol: "light.max", tint: .orange, titleKey: "Ayu.PowerRule.Metal", infoKey: "Ayu.PowerRule.MetalInfo")
    case .motion:
        return AyuPowerRuleMeta(symbol: "waveform", tint: .pink, titleKey: "Ayu.PowerRule.Motion", infoKey: "Ayu.PowerRule.MotionInfo")
    case .effects:
        return AyuPowerRuleMeta(symbol: "snowflake", tint: .blue, titleKey: "Ayu.PowerRule.Effects", infoKey: "Ayu.PowerRule.EffectsInfo")
    case .orbits:
        return AyuPowerRuleMeta(symbol: "circle.dotted.circle", tint: .purple, titleKey: "Ayu.PowerRule.Orbits", infoKey: "Ayu.PowerRule.OrbitsInfo")
    case .profileVideo:
        return AyuPowerRuleMeta(symbol: "play.rectangle.fill", tint: .red, titleKey: "Ayu.PowerRule.ProfileVideo", infoKey: "Ayu.PowerRule.ProfileVideoInfo")
    case .chatVideo:
        return AyuPowerRuleMeta(symbol: "photo.on.rectangle.angled", tint: .green, titleKey: "Ayu.PowerRule.ChatVideo", infoKey: "Ayu.PowerRule.ChatVideoInfo")
    case .badge:
        return AyuPowerRuleMeta(symbol: "sparkles", tint: .purple, titleKey: "Ayu.PowerRule.Badge", infoKey: "Ayu.PowerRule.BadgeInfo")
    }
}

func ayuPowerRuleValueText(_ rule: AyuGramPowerRule, value: Int) -> String {
    switch rule {
    case .frameRate:
        return "\(value) FPS"
    case .resolution:
        return "\(value)%"
    default:
        return "\(value)"
    }
}

func ayuPowerRuleSummary(_ rule: AyuGramPowerRule, config: AyuGramPowerRuleConfig, locale: String) -> String {
    guard config.enabled else {
        return i18n("Ayu.PowerRule.Off", locale)
    }
    var text = i18n("Ayu.PowerLevel.\(config.level)", locale)
    if let value = config.value {
        text += " · " + ayuPowerRuleValueText(rule, value: value)
    }
    if config != AyuGramPowerRuleConfig.defaults(rule) {
        text += " · " + i18n("Ayu.PowerRule.Custom", locale)
    }
    return text
}

func ayuPresentPowerRuleSheet(context: AccountContext, rule: AyuGramPowerRule, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let sheet = ActionSheetController(presentationData: data)
    let meta = ayuPowerRuleMetaBase(rule)
    let config = AyuGramPower.rule(rule)

    func apply(_ update: (inout AyuGramPowerRuleConfig) -> Void) {
        var next = AyuGramPower.rule(rule)
        update(&next)
        next.enabled = true
        AyuGramPower.setRule(rule, next)
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
    }

    var levelItems: [ActionSheetItem] = [ActionSheetTextItem(title: i18n(meta.titleKey, locale) + "\n" + i18n("Ayu.PowerRule.When", locale))]
    for level in 1 ... 3 {
        let mark = config.enabled && config.level == level ? " ✓" : ""
        levelItems.append(ActionSheetButtonItem(title: i18n("Ayu.PowerLevel.\(level)", locale) + mark, action: { [weak sheet] in
            sheet?.dismissAnimated()
            apply { $0.level = level }
        }))
    }
    var groups: [ActionSheetItemGroup] = [ActionSheetItemGroup(items: levelItems)]

    if !rule.valueOptions.isEmpty {
        var valueItems: [ActionSheetItem] = [ActionSheetTextItem(title: i18n(rule == .frameRate ? "Ayu.PowerRule.FrameRateValue" : "Ayu.PowerRule.ResolutionValue", locale))]
        for value in rule.valueOptions {
            let mark = config.value == value ? " ✓" : ""
            valueItems.append(ActionSheetButtonItem(title: ayuPowerRuleValueText(rule, value: value) + mark, action: { [weak sheet] in
                sheet?.dismissAnimated()
                apply { $0.value = value }
            }))
        }
        groups.append(ActionSheetItemGroup(items: valueItems))
    }

    var extraItems: [ActionSheetItem] = []
    if config.enabled {
        extraItems.append(ActionSheetButtonItem(title: i18n("Ayu.PowerRule.Disable", locale), color: .destructive, action: { [weak sheet] in
            sheet?.dismissAnimated()
            var next = AyuGramPower.rule(rule)
            next.enabled = false
            AyuGramPower.setRule(rule, next)
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        }))
    }
    if config != AyuGramPowerRuleConfig.defaults(rule) {
        extraItems.append(ActionSheetButtonItem(title: i18n("Ayu.PowerRule.Reset", locale), action: { [weak sheet] in
            sheet?.dismissAnimated()
            AyuGramPower.setRule(rule, nil)
            NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        }))
    }
    if !extraItems.isEmpty {
        groups.append(ActionSheetItemGroup(items: extraItems))
    }
    groups.append(ActionSheetItemGroup(items: [
        ActionSheetButtonItem(title: data.strings.Common_Cancel, action: { [weak sheet] in
            sheet?.dismissAnimated()
        })
    ]))
    sheet.setItemGroups(groups)
    present(sheet)
}
