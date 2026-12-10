import SGSimpleSettings
import UIKit

private let ayuMarkLeftWing: [CGPoint] = [CGPoint(x: 215.0, y: 81.0), CGPoint(x: 165.4, y: 312.0), CGPoint(x: 70.5, y: 312.0)]
private let ayuMarkLeftBlade: [CGPoint] = [CGPoint(x: 211.5, y: 188.0), CGPoint(x: 220.5, y: 182.0), CGPoint(x: 220.5, y: 364.0), CGPoint(x: 184.0, y: 322.0)]

enum AyuGramAppBadgeHooks {
    static var studioImage: (String) -> UIImage? = { _ in nil }
    static var recolor: (UIImage, String) -> UIImage? = { _, _ in nil }
}

private func ayuMarkMirror(_ points: [CGPoint]) -> [CGPoint] {
    return points.reversed().map { CGPoint(x: 460.0 - $0.x, y: $0.y) }
}

private func ayuRoundedPolygon(_ points: [CGPoint], radius: CGFloat) -> UIBezierPath {
    let path = CGMutablePath()
    guard points.count > 2 else {
        return UIBezierPath()
    }
    let last = points[points.count - 1]
    let first = points[0]
    path.move(to: CGPoint(x: (last.x + first.x) / 2.0, y: (last.y + first.y) / 2.0))
    for index in 0 ..< points.count {
        let corner = points[index]
        let next = points[(index + 1) % points.count]
        path.addArc(tangent1End: corner, tangent2End: next, radius: radius)
    }
    path.closeSubpath()
    return UIBezierPath(cgPath: path)
}

func ayuMarkPaths(in rect: CGRect) -> [UIBezierPath] {
    let scale = min(rect.width / 308.0, rect.height / 263.0)
    let transform = CGAffineTransform(translationX: rect.midX, y: rect.midY).scaledBy(x: scale, y: scale).translatedBy(x: -230.0, y: -228.5)
    let shapes: [([CGPoint], CGFloat)] = [
        (ayuMarkLeftWing, 9.0),
        (ayuMarkLeftBlade, 4.0),
        (ayuMarkMirror(ayuMarkLeftBlade), 4.0),
        (ayuMarkMirror(ayuMarkLeftWing), 9.0)
    ]
    return shapes.map { points, radius in
        let path = ayuRoundedPolygon(points, radius: radius)
        path.apply(transform)
        return path
    }
}

private func ayuMix(_ a: UIColor, _ b: UIColor) -> UIColor {
    var r1: CGFloat = 0.0
    var g1: CGFloat = 0.0
    var b1: CGFloat = 0.0
    var a1: CGFloat = 0.0
    var r2: CGFloat = 0.0
    var g2: CGFloat = 0.0
    var b2: CGFloat = 0.0
    var a2: CGFloat = 0.0
    a.getRed(&r1, green: &g1, blue: &b1, alpha: &a1)
    b.getRed(&r2, green: &g2, blue: &b2, alpha: &a2)
    return UIColor(red: (r1 + r2) / 2.0, green: (g1 + g2) / 2.0, blue: (b1 + b2) / 2.0, alpha: (a1 + a2) / 2.0)
}

func ayuPlane(_ rect: CGRect, foreground: UIColor, secondary: UIColor) {
    let paths = ayuMarkPaths(in: rect)
    let colors = [foreground, foreground, ayuMix(foreground, secondary), secondary]
    for (path, color) in zip(paths, colors) {
        color.setFill()
        path.fill()
    }
}

private let ayuIconBackground = UIColor(red: 43.0 / 255.0, green: 34.0 / 255.0, blue: 65.0 / 255.0, alpha: 1.0)
private let ayuIconRay = UIColor(red: 58.0 / 255.0, green: 49.0 / 255.0, blue: 80.0 / 255.0, alpha: 1.0)
private let ayuIconLilac = UIColor(red: 196.0 / 255.0, green: 174.0 / 255.0, blue: 1.0, alpha: 1.0)
private let ayuIconWhite = UIColor(white: 0.96, alpha: 1.0)

public func ayuDrawAppIcon(_ rect: CGRect, cornerRadius: CGFloat) {
    guard let context = UIGraphicsGetCurrentContext() else {
        return
    }
    context.saveGState()
    UIBezierPath(roundedRect: rect, cornerRadius: cornerRadius).addClip()
    ayuIconBackground.setFill()
    context.fill(rect)
    let center = CGPoint(x: rect.midX, y: rect.minY + rect.height * 0.5)
    let reach = rect.width * 1.5
    ayuIconRay.setFill()
    let rays: [(CGFloat, CGFloat)] = [(-2.55, -2.25), (-1.95, -1.78), (-1.32, -1.12), (-0.62, -0.4), (0.62, 0.86), (1.38, 1.52), (1.78, 1.98), (2.35, 2.62)]
    for (from, to) in rays {
        let path = UIBezierPath()
        path.move(to: center)
        path.addLine(to: CGPoint(x: center.x + cos(from) * reach, y: center.y + sin(from) * reach))
        path.addLine(to: CGPoint(x: center.x + cos(to) * reach, y: center.y + sin(to) * reach))
        path.close()
        path.fill()
    }
    context.restoreGState()
    let inset = rect.width * 0.17
    ayuPlane(rect.insetBy(dx: inset, dy: inset), foreground: ayuIconWhite, secondary: ayuIconLilac)
}

private var ayuOwnerBadgeCache: UIImage?

public func ayuGramOwnerBadgeImage() -> UIImage {
    if let cached = ayuOwnerBadgeCache {
        return cached
    }
    let image = UIGraphicsImageRenderer(size: CGSize(width: 22, height: 22)).image { _ in
        let paths = ayuMarkPaths(in: CGRect(x: 1.0, y: 2.0, width: 20.0, height: 18.0))
        let colors = [UIColor(red: 0.49, green: 0.36, blue: 0.98, alpha: 1.0), UIColor(red: 0.49, green: 0.36, blue: 0.98, alpha: 1.0), UIColor(red: 0.62, green: 0.50, blue: 1.0, alpha: 1.0), UIColor(red: 0.72, green: 0.62, blue: 1.0, alpha: 1.0)]
        for (path, color) in zip(paths, colors) {
            color.setFill()
            path.fill()
        }
    }
    ayuOwnerBadgeCache = image
    return image
}

public func ayuGramChannelBadgeImage() -> UIImage {
    return ayuSealBadgeImage(fill: UIColor(red: 0.90, green: 0.18, blue: 0.20, alpha: 1), secondary: UIColor(red: 1, green: 0.78, blue: 0.78, alpha: 1))
}

private func ayuSealBadgeImage(fill: UIColor, secondary: UIColor) -> UIImage {
    return UIGraphicsImageRenderer(size: CGSize(width: 22, height: 22)).image { _ in
        let seal = UIBezierPath()
        for index in 0 ..< 32 {
            let angle = CGFloat(index) * .pi / 16 - .pi / 2
            let radius: CGFloat = index % 2 == 0 ? 10.8 : 9.6
            let point = CGPoint(x: 11 + cos(angle) * radius, y: 11 + sin(angle) * radius)
            if index == 0 { seal.move(to: point) } else { seal.addLine(to: point) }
        }
        seal.close()
        fill.setFill()
        seal.fill()
        ayuPlane(CGRect(x: 4.5, y: 4.2, width: 13, height: 13), foreground: .white, secondary: secondary)
    }
}

private func ayuBadgeColor(_ red: CGFloat, _ green: CGFloat, _ blue: CGFloat, _ alpha: CGFloat = 1) -> UIColor {
    return UIColor(red: red, green: green, blue: blue, alpha: alpha)
}

private struct AyuBadgeStyle {
    var colors: [UIColor]
    var foreground: UIColor
    var secondary: UIColor
    var text: UIColor
    var watermark: CGFloat
    var dots: [UIColor]
    var dotRadius: ClosedRange<CGFloat>
    var dotCount: Int
    var glow: UIColor?
}

private func ayuBadgeStyle(_ name: String) -> AyuBadgeStyle {
    switch name {
    case "SkyAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.25, 0.42, 0.97), ayuBadgeColor(0.36, 0.62, 1.0)], foreground: .white, secondary: ayuBadgeColor(0.80, 0.88, 1), text: .white, watermark: 0.12, dots: [], dotRadius: 0 ... 0, dotCount: 0, glow: ayuBadgeColor(1, 1, 1, 0.22))
    case "NightAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.04, 0.05, 0.18), ayuBadgeColor(0.10, 0.12, 0.32)], foreground: ayuBadgeColor(0.64, 0.52, 1), secondary: ayuBadgeColor(1, 0.56, 0.82), text: .white, watermark: 0, dots: [ayuBadgeColor(1, 1, 1, 0.75), ayuBadgeColor(1, 0.60, 0.85, 0.8), ayuBadgeColor(0.65, 0.60, 1, 0.8)], dotRadius: 0.3 ... 0.7, dotCount: 34, glow: nil)
    case "TitaniumAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.03, 0.03, 0.04), ayuBadgeColor(0.20, 0.20, 0.22), ayuBadgeColor(0.07, 0.07, 0.08)], foreground: ayuBadgeColor(0.62, 0.62, 0.64), secondary: ayuBadgeColor(0.42, 0.42, 0.45), text: ayuBadgeColor(0.86, 0.86, 0.88), watermark: 0, dots: [], dotRadius: 0 ... 0, dotCount: 0, glow: ayuBadgeColor(1, 1, 1, 0.08))
    case "ProAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.44, 0.24, 0.98), ayuBadgeColor(0.70, 0.30, 0.62), ayuBadgeColor(0.96, 0.42, 0.20)], foreground: .white, secondary: ayuBadgeColor(1, 0.86, 0.76), text: .white, watermark: 0.12, dots: [], dotRadius: 0 ... 0, dotCount: 0, glow: nil)
    case "DayAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(1, 0.91, 0.95), ayuBadgeColor(0.89, 0.88, 1)], foreground: ayuBadgeColor(0.60, 0.40, 0.98), secondary: ayuBadgeColor(1, 0.45, 0.62), text: ayuBadgeColor(0.45, 0.30, 0.92), watermark: 0, dots: [], dotRadius: 0 ... 0, dotCount: 0, glow: ayuBadgeColor(1, 1, 1, 0.5))
    case "DuckyAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.02, 0.02, 0.02), ayuBadgeColor(0.08, 0.05, 0.03)], foreground: ayuBadgeColor(1, 0.85, 0.22), secondary: ayuBadgeColor(1, 0.60, 0.10), text: .white, watermark: 0, dots: [ayuBadgeColor(0.62, 0.32, 0.10, 0.85), ayuBadgeColor(0.45, 0.22, 0.08, 0.85)], dotRadius: 0.5 ... 1.1, dotCount: 26, glow: nil)
    case "SparklingAppBadge":
        return AyuBadgeStyle(colors: [ayuBadgeColor(0.08, 0.08, 0.40), ayuBadgeColor(0.20, 0.18, 0.72), ayuBadgeColor(0.08, 0.08, 0.40)], foreground: ayuBadgeColor(0.56, 0.58, 1), secondary: ayuBadgeColor(0.82, 0.82, 1), text: .white, watermark: 0, dots: [ayuBadgeColor(1, 1, 1, 0.85), ayuBadgeColor(0.75, 0.80, 1, 0.8)], dotRadius: 0.3 ... 0.8, dotCount: 30, glow: ayuBadgeColor(0.55, 0.55, 1, 0.35))
    default:
        let color: UIColor
        switch AyuGramIconSettings.selectedName ?? UIApplication.shared.alternateIconName {
        case "AyuRed": color = ayuBadgeColor(0.91, 0.15, 0.17)
        case "AyuPurple": color = ayuBadgeColor(0.50, 0.25, 0.96)
        case "AyuWhite": color = ayuBadgeColor(0.62, 0.42, 0.86)
        case "AyuMono": color = ayuBadgeColor(0.05, 0.05, 0.06)
        case "AyuSunset": color = ayuBadgeColor(0.94, 0.36, 0.47)
        case "AyuNeon": color = ayuBadgeColor(0.04, 0.03, 0.09)
        case "AyuGlass": color = ayuBadgeColor(0.62, 0.42, 1.00)
        case "AyuGold": color = ayuBadgeColor(0.55, 0.40, 0.14)
        case "AyuWinter": color = ayuBadgeColor(0.16, 0.30, 0.58)
        case "AyuOcean": color = ayuBadgeColor(0.13, 0.55, 0.84)
        case "AyuSakura": color = ayuBadgeColor(0.93, 0.55, 0.70)
        case "AyuTerminal": color = ayuBadgeColor(0.02, 0.30, 0.14)
        case "AyuFire": color = ayuBadgeColor(0.92, 0.30, 0.12)
        case "AyuHolo": color = ayuBadgeColor(0.70, 0.60, 0.95)
        case "AyuCarbon": color = ayuBadgeColor(0.14, 0.14, 0.16)
        case "AyuGhost": color = ayuBadgeColor(0.14, 0.11, 0.22)
        case "AyuBlueprint": color = ayuBadgeColor(0.08, 0.27, 0.63)
        case "AyuPixel": color = ayuBadgeColor(0.24, 0.12, 0.47)
        case "AyuArrowWhitePurple": color = ayuBadgeColor(0.62, 0.42, 1.00)
        case "AyuArrowWhiteRed": color = ayuBadgeColor(0.90, 0.20, 0.22)
        case "AyuArrowSunset": color = ayuBadgeColor(0.94, 0.36, 0.47)
        case "AyuArrowAurora": color = ayuBadgeColor(0.18, 0.20, 0.45)
        case "AyuArrowNeon": color = ayuBadgeColor(0.04, 0.03, 0.09)
        case "AyuArrowChrome": color = ayuBadgeColor(0.20, 0.22, 0.27)
        case "AyuArrowGlass": color = ayuBadgeColor(0.62, 0.42, 1.00)
        case "AyuArrowHolo": color = ayuBadgeColor(0.70, 0.60, 0.95)
        case "AyuArrowWinter": color = ayuBadgeColor(0.16, 0.30, 0.58)
        case "AyuArrowCarbon": color = ayuBadgeColor(0.14, 0.14, 0.16)
        case "AyuArrowTerminal": color = ayuBadgeColor(0.02, 0.30, 0.14)
        case "AyuArrowPixel": color = ayuBadgeColor(0.27, 0.14, 0.55)
        case "AyuArrowOrange": color = ayuBadgeColor(0.96, 0.45, 0.13)
        case "AyuArrowAmber": color = ayuBadgeColor(0.97, 0.68, 0.13)
        case "AyuArrowLime": color = ayuBadgeColor(0.45, 0.76, 0.18)
        case "AyuArrowEmerald": color = ayuBadgeColor(0.10, 0.68, 0.42)
        case "AyuArrowTeal": color = ayuBadgeColor(0.08, 0.66, 0.67)
        case "AyuArrowSky": color = ayuBadgeColor(0.22, 0.64, 0.98)
        case "AyuArrowBlue": color = ayuBadgeColor(0.20, 0.40, 0.95)
        case "AyuArrowIndigo": color = ayuBadgeColor(0.33, 0.27, 0.90)
        case "AyuArrowMagenta": color = ayuBadgeColor(0.82, 0.25, 0.80)
        case "AyuArrowPink": color = ayuBadgeColor(0.98, 0.40, 0.66)
        case "AyuArrowCrimson": color = ayuBadgeColor(0.73, 0.08, 0.24)
        case "AyuArrowGraphite": color = ayuBadgeColor(0.20, 0.21, 0.24)
        case "AyuArrowBlack": color = ayuBadgeColor(0.03, 0.03, 0.04)
        default: color = ayuBadgeColor(0.19, 0.15, 0.28)
        }
        return AyuBadgeStyle(colors: [color, color], foreground: .white, secondary: ayuBadgeColor(0.83, 0.73, 1), text: .white, watermark: 0.2, dots: [], dotRadius: 0 ... 0, dotCount: 0, glow: nil)
    }
}

public let ayuGramAppBadgeStyles: [(name: String, title: String)] = [
    ("Components/AppBadge", "Default"),
    ("SkyAppBadge", "Sky"),
    ("NightAppBadge", "Night"),
    ("TitaniumAppBadge", "Titanium"),
    ("ProAppBadge", "Pro"),
    ("DayAppBadge", "Day"),
    ("DuckyAppBadge", "Ducky"),
    ("SparklingAppBadge", "Sparkling")
]

public let swiftgramAppBadgePrefix = "SG:"

public var ayuGramBundleImageLoader: ((String) -> UIImage?)?

public let swiftgramAppBadgeStyles: [(name: String, title: String)] = [
    ("SG:Components/AppBadge", "Default"),
    ("SG:SkyAppBadge", "Sky"),
    ("SG:NightAppBadge", "Night"),
    ("SG:TitaniumAppBadge", "Titanium"),
    ("SG:ProAppBadge", "Pro"),
    ("SG:DayAppBadge", "Day"),
    ("SG:DuckyAppBadge", "Ducky"),
    ("SG:SparklingAppBadge", "Sparkling")
]

public func ayuGramAppBadgeImage(style: String, scale: CGFloat) -> UIImage {
    if style.hasPrefix(swiftgramAppBadgePrefix), let image = ayuGramBundleImageLoader?(String(style.dropFirst(swiftgramAppBadgePrefix.count))) {
        return image
    }
    let style = ayuBadgeStyle(style)
    let base = CGSize(width: 108, height: 23)
    let format = UIGraphicsImageRendererFormat.preferred()
    if scale > 0 {
        format.scale = scale
    }
    return UIGraphicsImageRenderer(size: base, format: format).image { renderer in
        let context = renderer.cgContext
        let capsule = UIBezierPath(roundedRect: CGRect(origin: .zero, size: base), cornerRadius: base.height / 2)
        context.saveGState()
        capsule.addClip()
        let cgColors = style.colors.map { $0.cgColor } as CFArray
        if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: cgColors, locations: nil) {
            context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 0), end: CGPoint(x: base.width, y: base.height), options: [])
        }
        if let glow = style.glow, let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [glow.cgColor, glow.withAlphaComponent(0).cgColor] as CFArray, locations: nil) {
            context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 0), end: CGPoint(x: 0, y: base.height * 0.6), options: [])
        }
        var seed: UInt32 = 0x41595547
        func next() -> CGFloat {
            seed = seed &* 1664525 &+ 1013904223
            return CGFloat(seed >> 8) / CGFloat(1 << 24)
        }
        for index in 0 ..< style.dotCount {
            let radius = style.dotRadius.lowerBound + (style.dotRadius.upperBound - style.dotRadius.lowerBound) * next()
            let point = CGPoint(x: next() * base.width, y: next() * base.height)
            style.dots[index % style.dots.count].setFill()
            UIBezierPath(ovalIn: CGRect(x: point.x - radius, y: point.y - radius, width: radius * 2, height: radius * 2)).fill()
        }
        if style.watermark > 0 {
            ayuPlane(CGRect(x: -3, y: -10, width: 116, height: 45), foreground: UIColor.black.withAlphaComponent(style.watermark), secondary: UIColor.black.withAlphaComponent(style.watermark * 0.65))
        }
        context.restoreGState()
        ayuPlane(CGRect(x: 7, y: 3, width: 17, height: 17), foreground: style.foreground, secondary: style.secondary)
        let attributes: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 13, weight: .semibold), .foregroundColor: style.text]
        let text = "AYUGRAM" as NSString
        let textSize = text.size(withAttributes: attributes)
        text.draw(at: CGPoint(x: 28, y: (base.height - textSize.height) / 2), withAttributes: attributes)
    }
}

func ayuGramAppBadgeImage() -> UIImage {
    let personal = AyuGramPersonalization.shared.settings
    if personal.appBadgeEnabled {
        if !personal.appBadgeStudio.isEmpty, let image = AyuGramAppBadgeHooks.studioImage(personal.appBadgeStudio) {
            return image
        }
        return ayuGramCustomAppBadgeImage(personal, scale: 0)
    }
    return ayuGramAppBadgeImage(style: UserDefaults.standard.string(forKey: "customAppBadge") ?? "", scale: 0)
}

public func ayuGramCustomAppBadgeImage(_ settings: AyuGramPersonalizationSettings, scale: CGFloat) -> UIImage {
    let text = String(settings.appBadgeText.prefix(18)) as NSString
    let textColor: UIColor = settings.appBadgeDarkText ? UIColor(white: 0.08, alpha: 1.0) : .white
    let attributes: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 13, weight: .semibold), .foregroundColor: textColor]
    let textSize = text.length == 0 ? CGSize() : text.size(withAttributes: attributes)
    var picture: UIImage?
    if settings.appBadgeShowsIcon, let url = AyuGramPersonalization.shared.appBadgeImageURL {
        picture = UIImage(contentsOfFile: url.path)
    }
    let hasIcon = settings.appBadgeShowsIcon
    let iconWidth: CGFloat = hasIcon ? 17.0 : 0.0
    var width: CGFloat = 8.0 + iconWidth + 8.0
    if text.length > 0 {
        width = (hasIcon ? 7.0 + iconWidth + 4.0 : 10.0) + ceil(textSize.width) + 10.0
    }
    let base = CGSize(width: max(31.0, width), height: 23)
    let format = UIGraphicsImageRendererFormat.preferred()
    if scale > 0 {
        format.scale = scale
    }
    return UIGraphicsImageRenderer(size: base, format: format).image { renderer in
        let context = renderer.cgContext
        let capsule = UIBezierPath(roundedRect: CGRect(origin: .zero, size: base), cornerRadius: base.height / 2)
        context.saveGState()
        capsule.addClip()
        let colors = [ayuHexColor(settings.appBadgeTop).cgColor, ayuHexColor(settings.appBadgeBottom).cgColor] as CFArray
        if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: nil) {
            context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: 0), end: CGPoint(x: base.width, y: base.height), options: [])
        }
        context.restoreGState()
        if hasIcon {
            let iconRect = CGRect(x: text.length > 0 ? 7.0 : (base.width - 17.0) / 2.0, y: 3, width: 17, height: 17)
            if let picture {
                context.saveGState()
                UIBezierPath(ovalIn: iconRect).addClip()
                let side = min(picture.size.width, picture.size.height)
                let ratio = 17.0 / max(1.0, side)
                let drawSize = CGSize(width: picture.size.width * ratio, height: picture.size.height * ratio)
                picture.draw(in: CGRect(x: iconRect.midX - drawSize.width / 2.0, y: iconRect.midY - drawSize.height / 2.0, width: drawSize.width, height: drawSize.height))
                context.restoreGState()
            } else {
                ayuPlane(iconRect, foreground: textColor, secondary: textColor.withAlphaComponent(0.7))
            }
        }
        if text.length > 0 {
            text.draw(at: CGPoint(x: hasIcon ? 28.0 : 10.0, y: (base.height - textSize.height) / 2), withAttributes: attributes)
        }
    }
}

public func ayuGramSettingsIcon() -> UIImage {
    let image = UIGraphicsImageRenderer(size: CGSize(width: 29, height: 29)).image { _ in
        ayuDrawAppIcon(CGRect(x: 0, y: 0, width: 29, height: 29), cornerRadius: 7)
    }
    return AyuGramAppBadgeHooks.recolor(image, "ayugram") ?? image
}

public func ayuGramLargeIcon(size: CGFloat) -> UIImage {
    return UIGraphicsImageRenderer(size: CGSize(width: size, height: size)).image { _ in
        ayuDrawAppIcon(CGRect(x: 0, y: 0, width: size, height: size), cornerRadius: size * 0.24)
    }
}

public func ayuGramMemberBadgeImage() -> UIImage {
    return UIGraphicsImageRenderer(size: CGSize(width: 22, height: 22)).image { _ in
        let outline = UIBezierPath(roundedRect: CGRect(x: 2, y: 2, width: 18, height: 18), cornerRadius: 6)
        UIColor(red: 0.76, green: 0.65, blue: 1, alpha: 1).setStroke()
        outline.lineWidth = 1.2
        outline.stroke()
        ayuPlane(CGRect(x: 5, y: 4.5, width: 12, height: 13), foreground: .white, secondary: UIColor(red: 0.76, green: 0.65, blue: 1, alpha: 1))
    }
}

private func ayuHexColor(_ hex: String) -> UIColor {
    var value: UInt64 = 0
    Scanner(string: hex.trimmingCharacters(in: CharacterSet(charactersIn: "# "))).scanHexInt64(&value)
    return UIColor(red: CGFloat((value >> 16) & 0xff) / 255.0, green: CGFloat((value >> 8) & 0xff) / 255.0, blue: CGFloat(value & 0xff) / 255.0, alpha: 1.0)
}

private var ayuCustomBadgeCache: [String: UIImage] = [:]
private let ayuCustomBadgeLock = NSLock()

public func ayuGramCustomBadgeImage(_ badge: AyuGramCustomBadge, size: CGFloat = 22.0) -> UIImage {
    let key = "\(badge.symbol)|\(badge.emoji)|\(badge.shape)|\(badge.top)|\(badge.bottom)|\(badge.darkGlyph)|\(size)"
    ayuCustomBadgeLock.lock()
    let cached = ayuCustomBadgeCache[key]
    ayuCustomBadgeLock.unlock()
    if let cached {
        return cached
    }
    let scale = size / 22.0
    let top = ayuHexColor(badge.top)
    let bottom = ayuHexColor(badge.bottom)
    let image = UIGraphicsImageRenderer(size: CGSize(width: size, height: size)).image { context in
        let rect = CGRect(x: 1.5 * scale, y: 1.5 * scale, width: 19.0 * scale, height: 19.0 * scale)
        var path: UIBezierPath?
        switch badge.shape {
        case 1:
            path = UIBezierPath(ovalIn: rect)
        case 2:
            let seal = UIBezierPath()
            for index in 0 ..< 32 {
                let angle = CGFloat(index) * .pi / 16.0 - .pi / 2.0
                let radius = (index % 2 == 0 ? 10.8 : 9.6) * scale
                let point = CGPoint(x: size / 2.0 + cos(angle) * radius, y: size / 2.0 + sin(angle) * radius)
                if index == 0 { seal.move(to: point) } else { seal.addLine(to: point) }
            }
            seal.close()
            path = seal
        case 3:
            path = nil
        default:
            path = UIBezierPath(roundedRect: rect, cornerRadius: 6.0 * scale)
        }
        if let path {
            context.cgContext.saveGState()
            path.addClip()
            let colors = [top.cgColor, bottom.cgColor] as CFArray
            if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [0.0, 1.0]) {
                context.cgContext.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: 0.0, y: size), options: [])
            }
            context.cgContext.restoreGState()
        }
        let glyphColor: UIColor = path == nil ? top : (badge.darkGlyph ? UIColor(white: 0.08, alpha: 1.0) : .white)
        let emoji = badge.emoji.trimmingCharacters(in: .whitespacesAndNewlines)
        if !emoji.isEmpty {
            let font = UIFont.systemFont(ofSize: (path == nil ? 17.0 : 12.5) * scale)
            let text = NSAttributedString(string: String(emoji.prefix(2)), attributes: [.font: font])
            let bounds = text.boundingRect(with: CGSize(width: size * 2.0, height: size * 2.0), options: [.usesLineFragmentOrigin], context: nil)
            text.draw(at: CGPoint(x: (size - bounds.width) / 2.0, y: (size - bounds.height) / 2.0))
        } else if !badge.symbol.isEmpty {
            let pointSize = (path == nil ? 16.0 : 11.0) * scale
            if let symbol = UIImage(systemName: badge.symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: pointSize, weight: .bold))?.withTintColor(glyphColor, renderingMode: .alwaysOriginal) {
                let symbolSize = symbol.size
                symbol.draw(in: CGRect(x: (size - symbolSize.width) / 2.0, y: (size - symbolSize.height) / 2.0, width: symbolSize.width, height: symbolSize.height))
            }
        }
    }
    ayuCustomBadgeLock.lock()
    if ayuCustomBadgeCache.count > 400 {
        ayuCustomBadgeCache.removeAll()
    }
    ayuCustomBadgeCache[key] = image
    ayuCustomBadgeLock.unlock()
    return image
}

public func ayuGramBadgeImage(kind: String?, peerId: Int64) -> UIImage {
    switch kind {
    case "member":
        return ayuGramMemberBadgeImage()
    case "supporter":
        if let badge = AyuGramClientBadges.shared.supporterBadge(peerId: peerId) {
            return ayuGramCustomBadgeImage(badge)
        }
        return ayuGramMemberBadgeImage()
    case "updates", "peek":
        return ayuGramChannelBadgeImage()
    default:
        return ayuGramOwnerBadgeImage()
    }
}

private weak var ayuBadgeToastView: UIView?

public func ayuGramShowBadgeToast(markdown: String, from view: UIView) {
    guard let window = view.window else {
        return
    }
    ayuBadgeToastView?.removeFromSuperview()
    let text = NSMutableAttributedString()
    let regular = UIFont.systemFont(ofSize: 14.0)
    let bold = UIFont.systemFont(ofSize: 14.0, weight: .semibold)
    for (index, part) in markdown.components(separatedBy: "**").enumerated() where !part.isEmpty {
        text.append(NSAttributedString(string: part, attributes: [.font: index % 2 == 1 ? bold : regular, .foregroundColor: UIColor.white]))
    }
    let container = UIView()
    container.backgroundColor = UIColor(white: 0.12, alpha: 0.96)
    container.layer.cornerRadius = 14.0
    container.layer.cornerCurve = .continuous
    container.layer.shadowColor = UIColor.black.cgColor
    container.layer.shadowOpacity = 0.25
    container.layer.shadowRadius = 12.0
    container.layer.shadowOffset = CGSize(width: 0.0, height: 4.0)
    container.isUserInteractionEnabled = false
    let icon = UIImageView(image: ayuGramOwnerBadgeImage())
    let label = UILabel()
    label.numberOfLines = 0
    label.attributedText = text
    container.addSubview(icon)
    container.addSubview(label)
    let width = min(window.bounds.width - 24.0, 420.0)
    let labelSize = label.sizeThatFits(CGSize(width: width - 56.0, height: 200.0))
    let height = max(48.0, ceil(labelSize.height) + 24.0)
    icon.frame = CGRect(x: 14.0, y: (height - 22.0) / 2.0, width: 22.0, height: 22.0)
    label.frame = CGRect(x: 46.0, y: (height - ceil(labelSize.height)) / 2.0, width: width - 56.0, height: ceil(labelSize.height))
    container.frame = CGRect(x: (window.bounds.width - width) / 2.0, y: window.bounds.height - window.safeAreaInsets.bottom - height - 70.0, width: width, height: height)
    window.addSubview(container)
    ayuBadgeToastView = container
    container.alpha = 0.0
    container.transform = CGAffineTransform(translationX: 0.0, y: 16.0)
    UIView.animate(withDuration: 0.35, delay: 0.0, usingSpringWithDamping: 0.8, initialSpringVelocity: 0.0, options: [], animations: {
        container.alpha = 1.0
        container.transform = .identity
    }, completion: { _ in
        UIView.animate(withDuration: 0.3, delay: 3.2, options: [], animations: {
            container.alpha = 0.0
        }, completion: { _ in
            container.removeFromSuperview()
        })
    })
}
