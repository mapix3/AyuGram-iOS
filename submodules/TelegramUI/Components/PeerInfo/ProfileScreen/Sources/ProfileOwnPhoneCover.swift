import Foundation
import UIKit
import TelegramPresentationData
import TextFormat
import SettingsUI
import SGStrings

extension ProfileInfoCardView.Row {
    enum PhoneCover: Equatable {
        case covered
        case revealed
    }

    func coveringPhone(_ cover: PhoneCover, strings: PresentationStrings) -> ProfileInfoCardView.Row {
        var result = self
        let value = NSMutableAttributedString(attributedString: self.value)
        value.addAttribute(NSAttributedString.Key(rawValue: TelegramTextAttributes.Spoiler), value: true as NSNumber, range: NSRange(location: 0, length: value.length))
        result.value = value
        result.phoneCover = cover
        result.iconTint = .icon
        switch cover {
        case .covered:
            result.icon = OwnPhoneCoverIcon.show.flatMap { .image($0) }
            result.iconAccessibilityLabel = i18n("Ayu.HidePhoneRecording.Show", strings.baseLanguageCode)
            let coveredText = i18n("Ayu.HidePhoneRecording.Covered", strings.baseLanguageCode)
            result.accessibilityLabel = self.label.isEmpty ? coveredText : "\(self.label), \(coveredText)"
            result.hasTap = true
            result.hasMenu = false
        case .revealed:
            result.icon = OwnPhoneCoverIcon.hide.flatMap { .image($0) }
            result.iconAccessibilityLabel = i18n("Ayu.HidePhoneRecording.Hide", strings.baseLanguageCode)
        }
        return result
    }
}
