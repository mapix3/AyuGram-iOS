import Foundation
import UIKit
import SGSimpleSettings

public struct AyuBadgeLayerBox {
    public var id: String
    public var center: CGPoint
    public var size: CGSize
    public var rotation: CGFloat
    public var scale: CGFloat
}

public func ayuBadgeColor(hex: String) -> UIColor {
    let clean = hex.trimmingCharacters(in: CharacterSet(charactersIn: "# "))
    let value = UInt64(clean, radix: 16) ?? 0
    if clean.count == 8 {
        return UIColor(red: CGFloat((value >> 24) & 0xff) / 255.0, green: CGFloat((value >> 16) & 0xff) / 255.0, blue: CGFloat((value >> 8) & 0xff) / 255.0, alpha: CGFloat(value & 0xff) / 255.0)
    }
    return UIColor(red: CGFloat((value >> 16) & 0xff) / 255.0, green: CGFloat((value >> 8) & 0xff) / 255.0, blue: CGFloat(value & 0xff) / 255.0, alpha: 1.0)
}

public func ayuBadgeHex(_ color: UIColor) -> String {
    var r: CGFloat = 0.0
    var g: CGFloat = 0.0
    var b: CGFloat = 0.0
    var a: CGFloat = 0.0
    color.getRed(&r, green: &g, blue: &b, alpha: &a)
    func byte(_ v: CGFloat) -> Int {
        return max(0, min(255, Int((v * 255.0).rounded())))
    }
    if a < 0.995 {
        return String(format: "%02X%02X%02X%02X", byte(r), byte(g), byte(b), byte(a))
    }
    return String(format: "%02X%02X%02X", byte(r), byte(g), byte(b))
}

public enum AyuBadgeRenderer {
    public static let fontFamilies: [String] = ["", "rounded", "serif", "mono", "Avenir Next", "Futura", "Gill Sans", "Didot", "American Typewriter", "Chalkboard SE", "Marker Felt", "Noteworthy", "Snell Roundhand", "Copperplate", "Zapfino"] + AyuGramBundledFonts.all.map { $0.id } + ["custom"]

    private static let pictureCache = NSCache<NSString, UIImage>()
    private static var windowCache: (key: String, image: UIImage)?

    public static func font(_ layer: AyuBadgeLayer) -> UIFont {
        let weights: [UIFont.Weight] = [.regular, .medium, .semibold, .bold, .heavy]
        let weight = weights[max(0, min(weights.count - 1, layer.weight))]
        let size = CGFloat(max(4.0, min(40.0, layer.size)))
        var descriptor: UIFontDescriptor
        switch layer.font {
        case "":
            descriptor = UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor
        case "rounded":
            descriptor = UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor.withDesign(.rounded) ?? UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor
        case "serif":
            descriptor = UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor.withDesign(.serif) ?? UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor
        case "mono":
            descriptor = UIFont.monospacedSystemFont(ofSize: size, weight: weight).fontDescriptor
        default:
            if AyuGramBundledFonts.font(id: layer.font) != nil {
                return AyuGramFontOverride.make(family: layer.font, size: size, weight: weight, italic: layer.italic)
            }
            var family = layer.font
            if family == "custom" {
                family = AyuGramPersonalization.shared.settings.customFontFamily
            }
            if family.isEmpty || UIFont.fontNames(forFamilyName: family).isEmpty {
                descriptor = UIFont.systemFont(ofSize: size, weight: weight).fontDescriptor
            } else {
                descriptor = UIFontDescriptor(fontAttributes: [.family: family, .traits: [UIFontDescriptor.TraitKey.weight: weight]])
            }
        }
        if layer.italic, let italic = descriptor.withSymbolicTraits(descriptor.symbolicTraits.union(.traitItalic)) {
            descriptor = italic
        }
        return UIFont(descriptor: descriptor, size: size)
    }

    private static func text(_ layer: AyuBadgeLayer) -> String {
        let value = layer.text.replacingOccurrences(of: "\n", with: " ")
        return String(value.prefix(40))
    }

    private static func attributed(_ layer: AyuBadgeLayer, color: UIColor) -> NSAttributedString {
        return NSAttributedString(string: self.text(layer), attributes: [.font: self.font(layer), .foregroundColor: color, .kern: CGFloat(layer.tracking)])
    }

    private static func picture(_ document: AyuBadgeDocument, _ layer: AyuBadgeLayer) -> UIImage? {
        guard let url = AyuBadgeStore.shared.assetURL(badge: document.id, file: layer.file) else {
            return nil
        }
        let key = url.path as NSString
        if let cached = self.pictureCache.object(forKey: key) {
            return cached
        }
        guard let image = UIImage(contentsOfFile: url.path) else {
            return nil
        }
        self.pictureCache.setObject(image, forKey: key)
        return image
    }

    private static func symbolImage(_ layer: AyuBadgeLayer) -> UIImage? {
        let weights: [UIImage.SymbolWeight] = [.regular, .medium, .semibold, .bold, .heavy]
        let configuration = UIImage.SymbolConfiguration(pointSize: CGFloat(max(4.0, min(40.0, layer.size))), weight: weights[max(0, min(weights.count - 1, layer.weight))])
        return UIImage(systemName: layer.symbol.isEmpty ? "sparkles" : layer.symbol, withConfiguration: configuration)
    }

    public static func contentSize(_ document: AyuBadgeDocument, _ layer: AyuBadgeLayer) -> CGSize {
        switch layer.kind {
        case .text:
            let string = self.attributed(layer, color: .white)
            if string.length == 0 {
                return CGSize(width: 6.0, height: CGFloat(layer.size))
            }
            let bounds = string.boundingRect(with: CGSize(width: 2000.0, height: 400.0), options: [.usesLineFragmentOrigin], context: nil)
            return CGSize(width: max(2.0, ceil(bounds.width)), height: max(2.0, ceil(bounds.height)))
        case .symbol:
            let size = self.symbolImage(layer)?.size ?? CGSize(width: layer.size, height: layer.size)
            return CGSize(width: ceil(size.width), height: ceil(size.height))
        case .logo:
            let side = CGFloat(layer.size) * 1.35
            return CGSize(width: side, height: side)
        case .image:
            let side = CGFloat(max(8.0, document.height - 5.0))
            guard !layer.fill, let image = self.picture(document, layer), image.size.width > 0.0, image.size.height > 0.0 else {
                return CGSize(width: side, height: side)
            }
            let ratio = min(side / image.size.width, side / image.size.height)
            return CGSize(width: max(2.0, image.size.width * ratio), height: max(2.0, image.size.height * ratio))
        }
    }

    public static func boxes(_ document: AyuBadgeDocument) -> [AyuBadgeLayerBox] {
        return document.layers.map { layer in
            AyuBadgeLayerBox(id: layer.id, center: CGPoint(x: CGFloat(document.width / 2.0 + layer.x), y: CGFloat(document.height / 2.0 + layer.y)), size: self.contentSize(document, layer), rotation: CGFloat(layer.rotation) * .pi / 180.0, scale: CGFloat(layer.scale))
        }
    }

    public static func hitTest(_ document: AyuBadgeDocument, point: CGPoint, tolerance: CGFloat) -> String? {
        let boxes = self.boxes(document)
        for (index, box) in boxes.enumerated().reversed() where !document.layers[index].hidden {
            let dx = point.x - box.center.x
            let dy = point.y - box.center.y
            let cosA = cos(-box.rotation)
            let sinA = sin(-box.rotation)
            let lx = (dx * cosA - dy * sinA) / max(0.05, box.scale)
            let ly = (dx * sinA + dy * cosA) / max(0.05, box.scale)
            let halfW = max(box.size.width / 2.0, 4.0) + tolerance / max(0.05, box.scale)
            let halfH = max(box.size.height / 2.0, 4.0) + tolerance / max(0.05, box.scale)
            if abs(lx) <= halfW && abs(ly) <= halfH {
                return box.id
            }
        }
        return nil
    }

    private static func fillImage(size: CGSize, scale: CGFloat, color: UIColor, color2: UIColor?, draw: (CGContext) -> Void) -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = scale
        format.opaque = false
        return UIGraphicsImageRenderer(size: size, format: format).image { renderer in
            let context = renderer.cgContext
            draw(context)
            context.setBlendMode(.sourceIn)
            if let color2, let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [color.cgColor, color2.cgColor] as CFArray, locations: [0.0, 1.0]) {
                context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: size.width * 0.35, y: size.height), options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
            } else {
                context.setFillColor(color.cgColor)
                context.fill(CGRect(origin: .zero, size: size))
            }
        }
    }

    public static func layerImage(_ document: AyuBadgeDocument, _ layer: AyuBadgeLayer, scale: CGFloat) -> UIImage? {
        return self.contentImage(document, layer, scale: scale)?.0
    }

    private static func contentImage(_ document: AyuBadgeDocument, _ layer: AyuBadgeLayer, scale: CGFloat) -> (UIImage, CGFloat)? {
        let size = self.contentSize(document, layer)
        let color = ayuBadgeColor(hex: layer.color)
        let color2: UIColor? = layer.color2.isEmpty ? nil : ayuBadgeColor(hex: layer.color2)
        switch layer.kind {
        case .text:
            let string = self.attributed(layer, color: .white)
            guard string.length > 0 else {
                return nil
            }
            let stroke = CGFloat(max(0.0, min(6.0, layer.stroke)))
            let pad = ceil(stroke) + 1.0
            let full = CGSize(width: size.width + pad * 2.0, height: size.height + pad * 2.0)
            let fill = self.fillImage(size: full, scale: scale, color: color, color2: color2) { _ in
                string.draw(at: CGPoint(x: pad, y: pad))
            }
            let format = UIGraphicsImageRendererFormat()
            format.scale = scale
            format.opaque = false
            let image = UIGraphicsImageRenderer(size: full, format: format).image { _ in
                if stroke > 0.0 {
                    let fontSize = max(1.0, CGFloat(layer.size))
                    let outline = NSMutableAttributedString(attributedString: string)
                    outline.addAttributes([.strokeColor: ayuBadgeColor(hex: layer.strokeColor), .strokeWidth: stroke * 2.0 / fontSize * 100.0], range: NSRange(location: 0, length: outline.length))
                    outline.draw(at: CGPoint(x: pad, y: pad))
                }
                fill.draw(at: .zero)
            }
            return (image, pad)
        case .symbol:
            guard let symbol = self.symbolImage(layer) else {
                return nil
            }
            let image = self.fillImage(size: size, scale: scale, color: color, color2: color2) { _ in
                symbol.withTintColor(.white, renderingMode: .alwaysOriginal).draw(in: CGRect(origin: .zero, size: size))
            }
            return (image, 0.0)
        case .logo:
            let format = UIGraphicsImageRendererFormat()
            format.scale = scale
            format.opaque = false
            let image = UIGraphicsImageRenderer(size: size, format: format).image { _ in
                ayuPlane(CGRect(origin: .zero, size: size), foreground: color, secondary: color2 ?? color.withAlphaComponent(0.72))
            }
            return (image, 0.0)
        case .image:
            guard let picture = self.picture(document, layer) else {
                return nil
            }
            let format = UIGraphicsImageRendererFormat()
            format.scale = scale
            format.opaque = false
            let radius = CGFloat(max(0.0, min(0.5, layer.corner))) * min(size.width, size.height)
            let draw: (CGContext) -> Void = { context in
                context.saveGState()
                UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: radius).addClip()
                let ratio = layer.fill ? max(size.width / max(1.0, picture.size.width), size.height / max(1.0, picture.size.height)) : min(size.width / max(1.0, picture.size.width), size.height / max(1.0, picture.size.height))
                let drawSize = CGSize(width: picture.size.width * ratio, height: picture.size.height * ratio)
                picture.draw(in: CGRect(x: (size.width - drawSize.width) / 2.0, y: (size.height - drawSize.height) / 2.0, width: drawSize.width, height: drawSize.height))
                context.restoreGState()
            }
            if layer.tint.isEmpty {
                return (UIGraphicsImageRenderer(size: size, format: format).image { draw($0.cgContext) }, 0.0)
            }
            return (self.fillImage(size: size, scale: scale, color: ayuBadgeColor(hex: layer.tint), color2: nil, draw: draw), 0.0)
        }
    }

    private static func shape(_ document: AyuBadgeDocument) -> UIBezierPath {
        let rect = CGRect(x: 0.0, y: 0.0, width: CGFloat(document.width), height: CGFloat(document.height))
        let radius = CGFloat(max(0.0, min(1.0, document.corner))) * rect.height / 2.0
        return UIBezierPath(roundedRect: rect, cornerRadius: radius)
    }

    private static func gradientPoints(_ rect: CGRect, angle: CGFloat) -> (CGPoint, CGPoint) {
        let dx = cos(angle)
        let dy = sin(angle)
        let half = (abs(dx) * rect.width + abs(dy) * rect.height) / 2.0
        let center = CGPoint(x: rect.midX, y: rect.midY)
        return (CGPoint(x: center.x - dx * half, y: center.y - dy * half), CGPoint(x: center.x + dx * half, y: center.y + dy * half))
    }

    private static func drawBackground(_ document: AyuBadgeDocument, context: CGContext, phase: CGFloat?) {
        let rect = CGRect(x: 0.0, y: 0.0, width: CGFloat(document.width), height: CGFloat(document.height))
        let colors = document.colors.map { ayuBadgeColor(hex: $0) }
        let flow = document.effect == 4 ? (phase ?? 0.0) : 0.0
        switch document.background {
        case 1:
            var color = colors.first ?? .black
            if document.effect == 4, let phase {
                var h: CGFloat = 0.0
                var s: CGFloat = 0.0
                var b: CGFloat = 0.0
                var a: CGFloat = 0.0
                if color.getHue(&h, saturation: &s, brightness: &b, alpha: &a) {
                    color = UIColor(hue: (h + phase).truncatingRemainder(dividingBy: 1.0), saturation: s, brightness: b, alpha: a)
                }
            }
            context.setFillColor(color.cgColor)
            context.fill(rect)
        case 2:
            var list = colors.count >= 2 ? colors : [colors.first ?? .black, colors.first ?? .black]
            if document.effect == 4 {
                list = list + list.reversed().dropFirst()
            }
            guard let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: list.map { $0.cgColor } as CFArray, locations: nil) else {
                return
            }
            if document.effect == 4 {
                let span = rect.width * 2.0
                let offset = -span * flow
                context.drawLinearGradient(gradient, start: CGPoint(x: offset, y: 0.0), end: CGPoint(x: offset + span, y: rect.height * 0.4), options: [])
                context.drawLinearGradient(gradient, start: CGPoint(x: offset + span, y: 0.0), end: CGPoint(x: offset + span * 2.0, y: rect.height * 0.4), options: [.drawsAfterEndLocation])
            } else {
                let points = self.gradientPoints(rect, angle: CGFloat(document.angle) * .pi / 180.0)
                context.drawLinearGradient(gradient, start: points.0, end: points.1, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
            }
        case 3:
            let base = colors.last ?? .black
            context.setFillColor(base.cgColor)
            context.fill(rect)
            let blobs = Array(colors.prefix(max(1, colors.count - (colors.count > 1 ? 1 : 0))))
            for (index, color) in blobs.enumerated() {
                let t = CGFloat(index) / CGFloat(max(1, blobs.count))
                let angle = (t + flow) * .pi * 2.0
                let center = CGPoint(x: rect.width * (0.5 + 0.32 * cos(angle)), y: rect.height * (0.5 + 0.35 * sin(angle * 1.3)))
                let radius = rect.width * 0.42
                if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [color.withAlphaComponent(0.95).cgColor, color.withAlphaComponent(0.0).cgColor] as CFArray, locations: [0.0, 1.0]) {
                    context.drawRadialGradient(gradient, startCenter: center, startRadius: 0.0, endCenter: center, endRadius: radius, options: [])
                }
            }
        default:
            break
        }
    }

    private static func drawSparkles(_ document: AyuBadgeDocument, context: CGContext, phase: CGFloat?) {
        var count = document.sparkles
        if count == 0 && document.effect == 3 {
            count = 10
        }
        guard count > 0 else {
            return
        }
        let rect = CGRect(x: 0.0, y: 0.0, width: CGFloat(document.width), height: CGFloat(document.height))
        let color = ayuBadgeColor(hex: document.sparkleColor)
        var seed: UInt32 = 0x41595547
        func next() -> CGFloat {
            seed = seed &* 1664525 &+ 1013904223
            return CGFloat(seed >> 8) / CGFloat(1 << 24)
        }
        for _ in 0 ..< min(60, count) {
            let point = CGPoint(x: next() * rect.width, y: next() * rect.height)
            let radius = 0.35 + 0.65 * next()
            let offset = next()
            var alpha: CGFloat = 0.85
            if document.effect == 3, let phase {
                alpha = 0.15 + 0.85 * abs(sin((phase + offset) * .pi * 2.0))
            }
            context.setFillColor(color.withAlphaComponent(alpha * color.cgColor.alpha).cgColor)
            if radius > 0.72 {
                let r = radius * 1.8
                let path = UIBezierPath()
                path.move(to: CGPoint(x: point.x, y: point.y - r))
                path.addQuadCurve(to: CGPoint(x: point.x + r, y: point.y), controlPoint: point)
                path.addQuadCurve(to: CGPoint(x: point.x, y: point.y + r), controlPoint: point)
                path.addQuadCurve(to: CGPoint(x: point.x - r, y: point.y), controlPoint: point)
                path.addQuadCurve(to: CGPoint(x: point.x, y: point.y - r), controlPoint: point)
                path.close()
                context.addPath(path.cgPath)
                context.fillPath()
            } else {
                context.fillEllipse(in: CGRect(x: point.x - radius, y: point.y - radius, width: radius * 2.0, height: radius * 2.0))
            }
        }
    }

    private struct LayerMotion {
        var dx: CGFloat = 0.0
        var dy: CGFloat = 0.0
        var rotation: CGFloat = 0.0
        var scale: CGFloat = 1.0
        var alpha: CGFloat = 1.0
        var hue: CGFloat?
    }

    private static func shiftHue(_ color: UIColor, by amount: CGFloat) -> UIColor {
        var h: CGFloat = 0.0
        var s: CGFloat = 0.0
        var b: CGFloat = 0.0
        var a: CGFloat = 0.0
        guard color.getHue(&h, saturation: &s, brightness: &b, alpha: &a) else {
            return color
        }
        let saturation = s < 0.15 ? 0.75 : s
        let brightness = b < 0.25 ? 0.95 : b
        var hue = (h + amount).truncatingRemainder(dividingBy: 1.0)
        if hue < 0.0 {
            hue += 1.0
        }
        return UIColor(hue: hue, saturation: saturation, brightness: brightness, alpha: a)
    }

    private static func motion(_ document: AyuBadgeDocument, _ layer: AyuBadgeLayer, phase: CGFloat?) -> LayerMotion {
        var result = LayerMotion()
        guard layer.motion != 0, let phase else {
            return result
        }
        let amount = CGFloat(max(0.2, min(2.0, layer.motionAmount)))
        var p = (phase + CGFloat(layer.motionDelay)).truncatingRemainder(dividingBy: 1.0)
        if p < 0.0 {
            p += 1.0
        }
        let wave = sin(p * .pi * 2.0)
        let height = CGFloat(document.height)
        switch layer.motion {
        case 1:
            result.dy = wave * height * 0.08 * amount
        case 2:
            let bounce = abs(sin(p * .pi * 2.0))
            result.dy = -bounce * height * 0.16 * amount
            result.scale = 1.0 + (1.0 - bounce) * 0.04 * amount
        case 3:
            result.rotation = wave * 0.22 * amount
        case 4:
            result.rotation = p * .pi * 2.0
        case 5:
            result.scale = 1.0 + (0.5 + 0.5 * wave) * 0.14 * amount
        case 6:
            result.alpha = max(0.0, min(1.0, 0.55 + 0.45 * cos(p * .pi * 2.0) * min(1.0, amount)))
        case 7:
            let span = CGFloat(document.width) * 0.5 + CGFloat(layer.size) * 3.0
            result.dx = (1.0 - p * 2.0) * span * min(1.5, amount)
        case 8:
            result.hue = p
        case 9:
            let shake = sin(p * .pi * 12.0) * max(0.0, sin(p * .pi * 2.0))
            result.dx = shake * height * 0.06 * amount
            result.rotation = shake * 0.06 * amount
        default:
            break
        }
        return result
    }

    public static func draw(_ document: AyuBadgeDocument, context: CGContext, scale: CGFloat, phase: CGFloat?) {
        let rect = CGRect(x: 0.0, y: 0.0, width: CGFloat(document.width), height: CGFloat(document.height))
        let path = self.shape(document)
        let pulse: CGFloat = document.effect == 2 ? 0.5 + 0.5 * sin((phase ?? 0.25) * .pi * 2.0) : 1.0
        context.saveGState()
        context.addPath(path.cgPath)
        context.clip()
        self.drawBackground(document, context: context, phase: phase)
        self.drawSparkles(document, context: context, phase: phase)
        if document.gloss, let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [UIColor(white: 1.0, alpha: 0.34).cgColor, UIColor(white: 1.0, alpha: 0.0).cgColor] as CFArray, locations: [0.0, 1.0]) {
            context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: 0.0, y: rect.height * 0.58), options: [])
        }
        for sourceLayer in document.layers where !sourceLayer.hidden && sourceLayer.opacity > 0.0 {
            let motion = self.motion(document, sourceLayer, phase: phase)
            var layer = sourceLayer
            if let hue = motion.hue, layer.kind != .image {
                layer.color = ayuBadgeHex(self.shiftHue(ayuBadgeColor(hex: layer.color), by: hue))
                if !layer.color2.isEmpty {
                    layer.color2 = ayuBadgeHex(self.shiftHue(ayuBadgeColor(hex: layer.color2), by: hue))
                }
            }
            let layerScale = CGFloat(max(0.05, min(8.0, layer.scale)))
            guard let content = self.contentImage(document, layer, scale: scale * layerScale * max(1.0, motion.scale)) else {
                continue
            }
            let image = content.0
            let size = image.size
            context.saveGState()
            context.translateBy(x: CGFloat(document.width / 2.0 + layer.x) + motion.dx, y: CGFloat(document.height / 2.0 + layer.y) + motion.dy)
            context.rotate(by: CGFloat(layer.rotation) * .pi / 180.0 + motion.rotation)
            context.scaleBy(x: layerScale * motion.scale, y: layerScale * motion.scale)
            context.setAlpha(CGFloat(max(0.0, min(1.0, layer.opacity))) * motion.alpha)
            let deviceScale = scale * layerScale
            let shadow = CGFloat(max(0.0, min(10.0, layer.shadow)))
            var glow = CGFloat(max(0.0, min(12.0, layer.glow)))
            var glowColor = ayuBadgeColor(hex: layer.glowColor)
            if document.effect == 2 {
                if glow <= 0.0 {
                    glow = 3.0
                    glowColor = ayuBadgeColor(hex: layer.kind == .image ? "FFFFFF" : layer.color)
                }
                glow *= 0.35 + 0.95 * pulse
            }
            let target = CGRect(x: -size.width / 2.0, y: -size.height / 2.0, width: size.width, height: size.height)
            if shadow > 0.0 {
                context.setShadow(offset: .zero, blur: shadow * deviceScale, color: UIColor(white: 0.0, alpha: 0.75).cgColor)
                context.beginTransparencyLayer(auxiliaryInfo: nil)
                context.setShadow(offset: .zero, blur: 0.0, color: nil)
            }
            if glow > 0.0 {
                context.setShadow(offset: .zero, blur: glow * deviceScale, color: glowColor.cgColor)
                context.beginTransparencyLayer(auxiliaryInfo: nil)
                context.setShadow(offset: .zero, blur: 0.0, color: nil)
                image.draw(in: target)
                context.endTransparencyLayer()
                context.setShadow(offset: .zero, blur: glow * deviceScale * 0.5, color: glowColor.cgColor)
                image.draw(in: target)
            } else {
                image.draw(in: target)
            }
            if shadow > 0.0 {
                context.endTransparencyLayer()
            }
            context.restoreGState()
        }
        if document.effect == 1, let phase {
            let progress = min(1.0, phase / 0.62)
            let bandWidth = rect.width * 0.32
            let x = -bandWidth + (rect.width + bandWidth * 2.0) * progress
            context.saveGState()
            context.translateBy(x: x, y: rect.midY)
            context.rotate(by: 0.35)
            if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: [UIColor(white: 1.0, alpha: 0.0).cgColor, UIColor(white: 1.0, alpha: 0.55).cgColor, UIColor(white: 1.0, alpha: 0.0).cgColor] as CFArray, locations: [0.0, 0.5, 1.0]) {
                context.setBlendMode(.plusLighter)
                context.drawLinearGradient(gradient, start: CGPoint(x: -bandWidth / 2.0, y: 0.0), end: CGPoint(x: bandWidth / 2.0, y: 0.0), options: [])
            }
            context.restoreGState()
        }
        context.restoreGState()
        if document.border > 0.0 {
            let width = CGFloat(min(4.0, document.border))
            let inset = rect.insetBy(dx: width / 2.0, dy: width / 2.0)
            let radius = max(0.0, CGFloat(max(0.0, min(1.0, document.corner))) * rect.height / 2.0 - width / 2.0)
            var color = ayuBadgeColor(hex: document.borderColor)
            if document.effect == 2 {
                color = color.withAlphaComponent(color.cgColor.alpha * (0.45 + 0.55 * pulse))
            }
            context.setStrokeColor(color.cgColor)
            context.setLineWidth(width)
            context.addPath(UIBezierPath(roundedRect: inset, cornerRadius: radius).cgPath)
            context.strokePath()
        }
    }

    public static func image(_ document: AyuBadgeDocument, scale: CGFloat, phase: CGFloat? = nil) -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = scale > 0.0 ? scale : UIScreen.main.scale
        format.opaque = false
        let size = CGSize(width: CGFloat(document.width), height: CGFloat(document.height))
        let renderScale = format.scale
        return UIGraphicsImageRenderer(size: size, format: format).image { renderer in
            self.draw(document, context: renderer.cgContext, scale: renderScale, phase: phase)
        }
    }

    public static var animationAllowed: Bool {
        return AyuGramThermalBudget.allowsBadgeAnimation
    }

    public static func duration(_ document: AyuBadgeDocument) -> Double {
        return 2.2 / max(0.25, min(3.0, document.speed))
    }

    public static func windowImage(_ document: AyuBadgeDocument) -> UIImage {
        let animated = document.isAnimated && self.animationAllowed
        let key = "\(document.id)|\(document.updated)|\(animated)|\(UIScreen.main.scale)"
        if let cached = self.windowCache, cached.key == key {
            return cached.image
        }
        let image: UIImage
        if animated {
            let count = 30
            var frames: [UIImage] = []
            for index in 0 ..< count {
                frames.append(self.image(document, scale: 0.0, phase: CGFloat(index) / CGFloat(count)))
            }
            image = UIImage.animatedImage(with: frames, duration: self.duration(document)) ?? frames[0]
        } else {
            image = self.image(document, scale: 0.0, phase: document.effect == 0 || document.effect == 1 ? nil : 0.25)
        }
        self.windowCache = (key, image)
        return image
    }

    public static func presets() -> [AyuBadgeDocument] {
        func text(_ value: String, size: Double, weight: Int = 3, font: String = "", color: String = "FFFFFF", x: Double = 0.0) -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .text)
            layer.text = value
            layer.size = size
            layer.weight = weight
            layer.font = font
            layer.color = color
            layer.x = x
            return layer
        }
        func logo(x: Double, color: String = "FFFFFF", color2: String = "") -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .logo)
            layer.x = x
            layer.size = 12.5
            layer.color = color
            layer.color2 = color2
            return layer
        }
        func symbol(_ name: String, x: Double, color: String = "FFFFFF", size: Double = 10.0) -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .symbol)
            layer.symbol = name
            layer.x = x
            layer.color = color
            layer.size = size
            return layer
        }
        var result: [AyuBadgeDocument] = []

        var ayu = AyuBadgeDocument(name: "AyuGram")
        ayu.colors = ["30264A", "5B3FA8"]
        ayu.layers = [logo(x: -38.0, color2: "D4C2FF"), text("AYUGRAM", size: 12.5, weight: 2, x: 9.0)]
        result.append(ayu)

        var neon = AyuBadgeDocument(name: "Neon")
        neon.background = 1
        neon.colors = ["0B0B1A"]
        neon.border = 1.0
        neon.borderColor = "FF2BD6"
        neon.effect = 2
        var neonText = text("AYUGRAM", size: 12.0, weight: 4, font: "rounded", color: "7DF9FF")
        neonText.glow = 4.0
        neonText.glowColor = "00E5FF"
        neonText.tracking = 1.2
        neon.layers = [neonText]
        result.append(neon)

        var sunset = AyuBadgeDocument(name: "Sunset")
        sunset.colors = ["FF5F6D", "FFC371"]
        sunset.effect = 1
        sunset.gloss = true
        sunset.layers = [symbol("sun.max.fill", x: -40.0), text("AYUGRAM", size: 12.0, weight: 4, font: "rounded", x: 8.0)]
        result.append(sunset)

        var aurora = AyuBadgeDocument(name: "Aurora")
        aurora.background = 3
        aurora.colors = ["7F5AF0", "2CB67D", "101018"]
        aurora.effect = 4
        aurora.speed = 0.5
        aurora.gloss = true
        aurora.border = 0.6
        aurora.borderColor = "FFFFFF55"
        aurora.layers = [text("AYUGRAM", size: 12.0, weight: 2, x: 0.0)]
        result.append(aurora)

        var gold = AyuBadgeDocument(name: "Gold")
        gold.colors = ["2A1F05", "0E0A02"]
        gold.angle = 90.0
        gold.sparkles = 16
        gold.sparkleColor = "FFD970"
        gold.effect = 3
        gold.border = 0.8
        gold.borderColor = "C9971C"
        var goldText = text("AYUGRAM", size: 12.5, weight: 3, font: "serif", color: "FFE7A0")
        goldText.color2 = "C9971C"
        goldText.tracking = 1.0
        gold.layers = [goldText]
        result.append(gold)

        var winter = AyuBadgeDocument(name: "2027")
        winter.width = 116.0
        winter.colors = ["0B3D91", "1E88E5"]
        winter.sparkles = 22
        winter.effect = 3
        winter.gloss = true
        var winterText = text("HAPPY 2027", size: 11.0, weight: 4, font: "rounded")
        winterText.shadow = 2.0
        winter.layers = [symbol("snowflake", x: -47.0, color: "E3F2FD"), winterText, symbol("snowflake", x: 47.0, color: "E3F2FD")]
        result.append(winter)

        var rainbow = AyuBadgeDocument(name: "Rainbow")
        rainbow.colors = ["FF0080", "7928CA", "00C6FF"]
        rainbow.effect = 4
        rainbow.layers = [text("AYUGRAM", size: 12.5, weight: 4, font: "rounded")]
        result.append(rainbow)

        var minimal = AyuBadgeDocument(name: "Minimal")
        minimal.background = 0
        var minimalText = text("ayugram", size: 13.0, weight: 3, font: "mono")
        minimalText.stroke = 1.2
        minimal.layers = [minimalText]
        result.append(minimal)

        return result
    }

    public static func extraPresets() -> [AyuBadgeDocument] {
        func text(_ value: String, size: Double = 12.0, weight: Int = 3, font: String = "", color: String = "FFFFFF", x: Double = 0.0) -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .text)
            layer.text = value
            layer.size = size
            layer.weight = weight
            layer.font = font
            layer.color = color
            layer.x = x
            return layer
        }
        func symbol(_ name: String, x: Double, color: String = "FFFFFF", size: Double = 10.0) -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .symbol)
            layer.symbol = name
            layer.x = x
            layer.color = color
            layer.size = size
            return layer
        }
        func logo(x: Double, color: String = "FFFFFF", color2: String = "") -> AyuBadgeLayer {
            var layer = AyuBadgeLayer(kind: .logo)
            layer.x = x
            layer.size = 12.5
            layer.color = color
            layer.color2 = color2
            return layer
        }
        func make(_ name: String, colors: [String], background: Int = 2, angle: Double = 0.0, effect: Int = 0, speed: Double = 1.0, gloss: Bool = false, sparkles: Int = 0, sparkleColor: String = "FFFFFF", border: Double = 0.0, borderColor: String = "FFFFFF", corner: Double = 1.0, width: Double = 108.0, height: Double = 23.0, layers: [AyuBadgeLayer]) -> AyuBadgeDocument {
            var document = AyuBadgeDocument(name: name)
            document.colors = colors
            document.background = background
            document.angle = angle
            document.effect = effect
            document.speed = speed
            document.gloss = gloss
            document.sparkles = sparkles
            document.sparkleColor = sparkleColor
            document.border = border
            document.borderColor = borderColor
            document.corner = corner
            document.width = width
            document.height = height
            document.layers = layers
            return document
        }
        var result: [AyuBadgeDocument] = []

        var sigmaText = text("SIGMA", size: 13.0, weight: 4, font: "serif", x: 8.0)
        sigmaText.tracking = 2.5
        result.append(make("Sigma", colors: ["000000", "1C1C1E"], angle: 90.0, effect: 1, speed: 0.7, border: 0.6, borderColor: "FFFFFF55", layers: [text("Σ", size: 15.0, weight: 4, font: "serif", x: -36.0), sigmaText]))

        var matrixText = text("wake up, neo", size: 11.0, weight: 2, font: "mono", color: "00FF41")
        matrixText.glow = 3.0
        matrixText.glowColor = "00FF41"
        result.append(make("Matrix", colors: ["000000"], background: 1, effect: 2, speed: 0.8, layers: [matrixText]))

        var unboundedText = text("AYUGRAM", size: 11.0, weight: 4, font: "ayu:Unbounded", color: "000000")
        unboundedText.tracking = 0.5
        result.append(make("Bold", colors: ["FFFFFF"], background: 1, border: 1.2, borderColor: "000000", layers: [unboundedText]))

        return result
    }
}
