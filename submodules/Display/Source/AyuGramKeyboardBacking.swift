import Foundation
import UIKit

private final class AyuGramKeyboardBackingView: UIView {
}

enum AyuGramKeyboardBacking {
    static func update(keyboardView: UIView?) {
        guard AyuLegacyUI.isEnabled, let keyboardView else {
            return
        }
        guard #available(iOS 26.0, *) else {
            return
        }
        let backing: AyuGramKeyboardBackingView
        if let existing = keyboardView.subviews.first(where: { $0 is AyuGramKeyboardBackingView }) as? AyuGramKeyboardBackingView {
            backing = existing
        } else {
            backing = AyuGramKeyboardBackingView()
            backing.isUserInteractionEnabled = false
            backing.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            keyboardView.insertSubview(backing, at: 0)
        }
        if keyboardView.subviews.first !== backing {
            keyboardView.sendSubviewToBack(backing)
        }
        let bounds = keyboardView.bounds
        backing.frame = CGRect(x: bounds.minX - 2.0, y: bounds.minY, width: bounds.width + 4.0, height: bounds.height + 200.0)
        backing.backgroundColor = isDark(keyboardView: keyboardView) ? UIColor(red: 0.106, green: 0.106, blue: 0.114, alpha: 1.0) : UIColor(red: 0.82, green: 0.831, blue: 0.851, alpha: 1.0)
    }

    private static func isDark(keyboardView: UIView) -> Bool {
        if let traits = UIResponder.currentFirst() as? UITextInputTraits, let appearance = traits.keyboardAppearance {
            switch appearance {
            case .dark:
                return true
            case .light:
                return false
            default:
                break
            }
        }
        return keyboardView.traitCollection.userInterfaceStyle == .dark
    }
}
