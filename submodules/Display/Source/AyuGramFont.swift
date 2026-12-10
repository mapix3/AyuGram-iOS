import UIKit
import CoreText
import SGSimpleSettings

public enum AyuGramFontOverride {
    private static let state: (family: String, tweak: AyuGramFontTweak) = {
        let settings = AyuGramPersonalization.shared.settings
        let tweak = settings.tweak(for: settings.fontFamily)
        if settings.fontFamily == "custom" {
            guard let url = AyuGramPersonalization.shared.customFontURL, !settings.customFontFamily.isEmpty else {
                return ("", tweak)
            }
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
            return (settings.customFontFamily, tweak)
        }
        if let bundled = AyuGramBundledFonts.font(id: settings.fontFamily), !AyuGramBundledFonts.register(bundled) {
            return ("", tweak)
        }
        return (settings.fontFamily, tweak)
    }()

    public static var isActive: Bool {
        return !self.state.family.isEmpty || !self.state.tweak.isDefault
    }

    public static func font(size: CGFloat, weight: UIFont.Weight, italic: Bool = false) -> UIFont? {
        let state = self.state
        if state.family.isEmpty && state.tweak.isDefault {
            return nil
        }
        return self.make(family: state.family, size: size, weight: weight, italic: italic, tweak: state.tweak)
    }

    private static let weightLadder: [UIFont.Weight] = [.ultraLight, .thin, .light, .regular, .medium, .semibold, .bold, .heavy, .black]

    private static func ladderIndex(_ weight: UIFont.Weight) -> Int {
        var best = 3
        var distance = CGFloat.greatestFiniteMagnitude
        for (index, item) in self.weightLadder.enumerated() {
            let current = abs(item.rawValue - weight.rawValue)
            if current < distance {
                distance = current
                best = index
            }
        }
        return best
    }

    public static func shifted(_ weight: UIFont.Weight, by shift: Int) -> UIFont.Weight {
        if shift == 0 {
            return weight
        }
        let index = max(0, min(self.weightLadder.count - 1, self.ladderIndex(weight) + shift))
        return self.weightLadder[index]
    }

    public static func cssWeight(_ weight: UIFont.Weight) -> CGFloat {
        return CGFloat(self.ladderIndex(weight) + 1) * 100.0
    }

    public static func make(family: String, size: CGFloat, weight: UIFont.Weight, italic: Bool = false, tweak: AyuGramFontTweak? = nil) -> UIFont {
        let tweak = tweak ?? AyuGramFontTweak()
        let finalSize = max(1.0, (size * CGFloat(tweak.sizeScale)).rounded(.toNearestOrEven))
        let finalWeight = self.shifted(weight, by: tweak.weightShift)
        let wantsItalic = italic || tweak.italic
        var traits: [UIFontDescriptor.TraitKey: Any] = [.weight: finalWeight]
        if tweak.width != 0 {
            traits[.width] = tweak.width > 0 ? 0.2 : -0.2
        }
        let system = UIFont.systemFont(ofSize: finalSize, weight: finalWeight).fontDescriptor.addingAttributes([.traits: traits])
        var descriptor: UIFontDescriptor
        var slanted = false
        switch family {
        case "":
            descriptor = system
        case "rounded":
            descriptor = system.withDesign(.rounded) ?? system
        case "serif":
            descriptor = system.withDesign(.serif) ?? system
        case "mono":
            descriptor = system.withDesign(.monospaced) ?? system
        default:
            if let bundled = AyuGramBundledFonts.font(id: family) {
                AyuGramBundledFonts.register(bundled)
                var attributes: [UIFontDescriptor.AttributeName: Any] = [.family: bundled.family]
                if bundled.isVariable {
                    let value = max(bundled.minWeight, min(bundled.maxWeight, self.cssWeight(finalWeight)))
                    attributes[UIFontDescriptor.AttributeName(rawValue: kCTFontVariationAttribute as String)] = [0x77676874: value]
                }
                descriptor = UIFontDescriptor(fontAttributes: attributes)
                slanted = wantsItalic
            } else {
                descriptor = UIFontDescriptor(fontAttributes: [.family: family, .traits: [UIFontDescriptor.TraitKey.weight: finalWeight]])
                if wantsItalic && !UIFont.fontNames(forFamilyName: family).contains(where: { $0.range(of: "Italic", options: .caseInsensitive) != nil || $0.range(of: "Oblique", options: .caseInsensitive) != nil }) {
                    slanted = true
                }
            }
        }
        if wantsItalic && !slanted {
            if let updated = descriptor.withSymbolicTraits(descriptor.symbolicTraits.union(.traitItalic)) {
                descriptor = updated
            } else {
                slanted = true
            }
        }
        if slanted {
            descriptor = descriptor.withMatrix(CGAffineTransform(a: 1.0, b: 0.0, c: 0.2, d: 1.0, tx: 0.0, ty: 0.0))
        }
        return UIFont(descriptor: descriptor, size: finalSize)
    }
}
