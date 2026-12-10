import Foundation
import UIKit
import Display
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import SGStrings

private final class AyuAdaptiveColorPicker: UIColorPickerViewController, UIColorPickerViewControllerDelegate {
    var picked: ((UIColor) -> Void)?

    func colorPickerViewController(_ viewController: UIColorPickerViewController, didSelect color: UIColor, continuously: Bool) {
        if !continuously {
            self.picked?(color)
        }
    }

    func colorPickerViewControllerDidFinish(_ viewController: UIColorPickerViewController) {
        self.picked?(viewController.selectedColor)
        self.picked = nil
    }
}

func ayuGramAdaptiveIconColorTitle(locale: String) -> String {
    guard let custom = AyuGramAdaptiveIcons.customColor else {
        return i18n("Ayu.AdaptiveIcons.ThemeColor", locale)
    }
    var red: CGFloat = 0.0
    var green: CGFloat = 0.0
    var blue: CGFloat = 0.0
    var alpha: CGFloat = 0.0
    custom.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
    return String(format: "#%02X%02X%02X", Int((red * 255.0).rounded()), Int((green * 255.0).rounded()), Int((blue * 255.0).rounded()))
}

func ayuGramPresentAdaptiveIconColor(context: AccountContext, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let sheet = ActionSheetController(presentationData: data)
    let openPicker: () -> Void = {
        let picker = AyuAdaptiveColorPicker()
        picker.delegate = picker
        picker.supportsAlpha = false
        picker.title = i18n("Ayu.AdaptiveIcons.Color", locale)
        picker.selectedColor = AyuGramAdaptiveIcons.customColor ?? AyuGramAdaptiveIcons.accentColor
        if data.theme.overallDarkAppearance {
            picker.overrideUserInterfaceStyle = .dark
        }
        picker.picked = { color in
            AyuGramAdaptiveIcons.customColor = color
        }
        context.sharedContext.mainWindow?.presentNative(picker)
    }
    sheet.setItemGroups([
        ActionSheetItemGroup(items: [
            ActionSheetTextItem(title: i18n("Ayu.AdaptiveIcons.ColorInfo", locale)),
            ActionSheetButtonItem(title: i18n("Ayu.AdaptiveIcons.ThemeColor", locale) + (AyuGramAdaptiveIcons.customColor == nil ? " ✓" : ""), action: { [weak sheet] in
                sheet?.dismissAnimated()
                AyuGramAdaptiveIcons.customColor = nil
            }),
            ActionSheetButtonItem(title: i18n("Ayu.AdaptiveIcons.CustomColor", locale) + (AyuGramAdaptiveIcons.customColor != nil ? " ✓" : ""), action: { [weak sheet] in
                sheet?.dismissAnimated()
                openPicker()
            })
        ]),
        ActionSheetItemGroup(items: [
            ActionSheetButtonItem(title: data.strings.Common_Cancel, action: { [weak sheet] in
                sheet?.dismissAnimated()
            })
        ])
    ])
    present(sheet)
}
