import Foundation
import UIKit
import Display

func ayuUIFont(_ size: CGFloat, _ weight: UIFont.Weight = .regular) -> UIFont {
    return AyuGramFontOverride.font(size: size, weight: weight) ?? UIFont.systemFont(ofSize: size, weight: weight)
}

func ayuStyleSegmented(_ control: UISegmentedControl, size: CGFloat = 13.0) {
    control.setTitleTextAttributes([.font: ayuUIFont(size, .medium)], for: .normal)
    control.setTitleTextAttributes([.font: ayuUIFont(size, .semibold)], for: .selected)
}

func ayuButtonFont(_ configuration: inout UIButton.Configuration, size: CGFloat, weight: UIFont.Weight = .semibold) {
    configuration.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { incoming in
        var outgoing = incoming
        outgoing.font = ayuUIFont(size, weight)
        return outgoing
    }
}
