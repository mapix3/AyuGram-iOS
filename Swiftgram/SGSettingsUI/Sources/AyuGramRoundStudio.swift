import Foundation
import UIKit
import AVFoundation
import Photos
import PhotosUI
import CoreImage
import AccountContext
import TelegramPresentationData
import SGStrings

enum AyuRoundRing: Int, Codable, CaseIterable {
    case none
    case solid
    case gradient
    case neon
}

enum AyuRoundBackground: Int, Codable, CaseIterable {
    case black
    case white
    case blur
    case color
}

enum AyuRoundOverlayKind: Int, Codable {
    case image
    case text
    case arcText
    case logo
}

struct AyuRoundOverlay: Codable, Equatable {
    var id: String
    var kind: AyuRoundOverlayKind
    var imageFile: String?
    var text: String?
    var color: UInt32
    var centerX: CGFloat
    var centerY: CGFloat
    var scale: CGFloat
    var rotation: CGFloat
    var arcAngle: CGFloat
    var arcInner: Bool
    var fromPreset: Bool

    init(kind: AyuRoundOverlayKind, imageFile: String? = nil, text: String? = nil, color: UInt32 = 0xffffffff, centerX: CGFloat = 0.5, centerY: CGFloat = 0.5, scale: CGFloat = 0.3, rotation: CGFloat = 0.0, arcAngle: CGFloat = 0.0, arcInner: Bool = false, fromPreset: Bool = false) {
        self.id = UUID().uuidString
        self.kind = kind
        self.imageFile = imageFile
        self.text = text
        self.color = color
        self.centerX = centerX
        self.centerY = centerY
        self.scale = scale
        self.rotation = rotation
        self.arcAngle = arcAngle
        self.arcInner = arcInner
        self.fromPreset = fromPreset
    }
}

struct AyuRoundDesign: Codable, Equatable {
    var ring: AyuRoundRing = .none
    var ringColor: UInt32 = 0xff4578ff
    var ringWidth: CGFloat = 0.035
    var rotate: Bool = true
    var background: AyuRoundBackground = .blur
    var backgroundColor: UInt32 = 0x14141aff
    var padding: CGFloat = 0.0
    var overlays: [AyuRoundOverlay] = []
    var preset: String = "telegram"
}

private extension UIColor {
    convenience init(ayuRGBA value: UInt32) {
        self.init(red: CGFloat((value >> 24) & 0xff) / 255.0, green: CGFloat((value >> 16) & 0xff) / 255.0, blue: CGFloat((value >> 8) & 0xff) / 255.0, alpha: CGFloat(value & 0xff) / 255.0)
    }

    var ayuRGBA: UInt32 {
        var red: CGFloat = 0.0
        var green: CGFloat = 0.0
        var blue: CGFloat = 0.0
        var alpha: CGFloat = 0.0
        self.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
        func component(_ value: CGFloat) -> UInt32 {
            return UInt32(max(0.0, min(255.0, (value * 255.0).rounded())))
        }
        return (component(red) << 24) | (component(green) << 16) | (component(blue) << 8) | component(alpha)
    }

    var ayuRoundDarkened: UIColor {
        var hue: CGFloat = 0.0
        var saturation: CGFloat = 0.0
        var brightness: CGFloat = 0.0
        var alpha: CGFloat = 0.0
        self.getHue(&hue, saturation: &saturation, brightness: &brightness, alpha: &alpha)
        return UIColor(hue: hue, saturation: min(1.0, saturation * 0.8), brightness: brightness * 0.35, alpha: 1.0)
    }
}

private let ayuRoundPalette: [UInt32] = [
    0xff4578ff,
    0x338cffff,
    0x33d98cff,
    0xffc733ff,
    0xa659ffff,
    0xffffffff,
    0x000000ff
]

final class AyuRoundDesignStore {
    static let shared = AyuRoundDesignStore()

    let directory: URL
    private let fileURL: URL
    private(set) var design: AyuRoundDesign

    private init() {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first ?? URL(fileURLWithPath: NSTemporaryDirectory())
        self.directory = base.appendingPathComponent("AyuRoundDesign", isDirectory: true)
        try? FileManager.default.createDirectory(at: self.directory, withIntermediateDirectories: true)
        self.fileURL = self.directory.appendingPathComponent("design.json")
        if let data = try? Data(contentsOf: self.fileURL), let design = try? JSONDecoder().decode(AyuRoundDesign.self, from: data) {
            self.design = design
        } else {
            self.design = ayuRoundPreset("telegram").apply(AyuRoundDesign())
        }
    }

    func update(_ design: AyuRoundDesign) {
        let previousFiles = Set(self.design.overlays.compactMap { $0.imageFile })
        self.design = design
        if let data = try? JSONEncoder().encode(design) {
            try? data.write(to: self.fileURL, options: .atomic)
        }
        let currentFiles = Set(design.overlays.compactMap { $0.imageFile })
        for file in previousFiles.subtracting(currentFiles) {
            try? FileManager.default.removeItem(at: self.directory.appendingPathComponent(file))
        }
    }

    func storeImage(_ image: UIImage) -> String? {
        let maxSide: CGFloat = 1080.0
        let size = image.size
        let factor = min(1.0, maxSide / max(1.0, max(size.width, size.height)))
        let target = CGSize(width: max(1.0, floor(size.width * factor)), height: max(1.0, floor(size.height * factor)))
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.0
        let rendered = UIGraphicsImageRenderer(size: target, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: target))
        }
        guard let data = rendered.pngData() else {
            return nil
        }
        let name = "img-\(UUID().uuidString).png"
        do {
            try data.write(to: self.directory.appendingPathComponent(name), options: .atomic)
            return name
        } catch {
            return nil
        }
    }

    func image(named name: String) -> UIImage? {
        return UIImage(contentsOfFile: self.directory.appendingPathComponent(name).path)
    }
}

struct AyuRoundPreset {
    let id: String
    let titleKey: String
    let apply: (AyuRoundDesign) -> AyuRoundDesign
}

private func ayuRoundPresetBase(_ design: AyuRoundDesign, id: String) -> AyuRoundDesign {
    var result = design
    result.overlays = design.overlays.filter { !$0.fromPreset }
    result.preset = id
    return result
}

let ayuRoundPresets: [AyuRoundPreset] = [
    AyuRoundPreset(id: "none", titleKey: "Ayu.RoundDesign.PresetNone", apply: { design in
        var result = ayuRoundPresetBase(design, id: "none")
        result.ring = .none
        result.background = .black
        result.padding = 0.0
        return result
    }),
    AyuRoundPreset(id: "telegram", titleKey: "Ayu.RoundDesign.PresetTelegram", apply: { design in
        var result = ayuRoundPresetBase(design, id: "telegram")
        result.ring = .none
        result.background = .blur
        result.padding = 0.0
        result.overlays.insert(AyuRoundOverlay(kind: .logo, color: 0xffffffe6, centerX: 0.082, centerY: 0.918, scale: 0.2, fromPreset: true), at: 0)
        result.overlays.insert(AyuRoundOverlay(kind: .arcText, text: "TELEGRAM", color: 0xffffffe6, scale: 0.042, arcAngle: 135.0, arcInner: true, fromPreset: true), at: 0)
        return result
    }),
    AyuRoundPreset(id: "neon", titleKey: "Ayu.RoundDesign.PresetNeon", apply: { design in
        var result = ayuRoundPresetBase(design, id: "neon")
        result.ring = .neon
        result.ringColor = 0xff3db4ff
        result.ringWidth = 0.025
        result.background = .black
        result.padding = 0.1
        return result
    }),
    AyuRoundPreset(id: "rainbow", titleKey: "Ayu.RoundDesign.PresetRainbow", apply: { design in
        var result = ayuRoundPresetBase(design, id: "rainbow")
        result.ring = .gradient
        result.ringColor = 0x9cff59ff
        result.ringWidth = 0.04
        result.rotate = true
        result.background = .blur
        result.padding = 0.1
        return result
    }),
    AyuRoundPreset(id: "polaroid", titleKey: "Ayu.RoundDesign.PresetPolaroid", apply: { design in
        var result = ayuRoundPresetBase(design, id: "polaroid")
        result.ring = .solid
        result.ringColor = 0xe6e6e6ff
        result.ringWidth = 0.012
        result.background = .white
        result.padding = 0.12
        result.overlays.insert(AyuRoundOverlay(kind: .arcText, text: "AYUGRAM", color: 0x1c1c1eff, scale: 0.04, arcAngle: 180.0, arcInner: true, fromPreset: true), at: 0)
        return result
    }),
    AyuRoundPreset(id: "minimal", titleKey: "Ayu.RoundDesign.PresetMinimal", apply: { design in
        var result = ayuRoundPresetBase(design, id: "minimal")
        result.ring = .solid
        result.ringColor = 0xffffffff
        result.ringWidth = 0.01
        result.background = .black
        result.padding = 0.06
        return result
    })
]

func ayuRoundPreset(_ id: String) -> AyuRoundPreset {
    return ayuRoundPresets.first(where: { $0.id == id }) ?? ayuRoundPresets[0]
}

private func ayuRoundGradientColors(_ base: UIColor) -> [CGColor] {
    var hue: CGFloat = 0.0
    var saturation: CGFloat = 0.0
    var brightness: CGFloat = 0.0
    var alpha: CGFloat = 0.0
    base.getHue(&hue, saturation: &saturation, brightness: &brightness, alpha: &alpha)
    let saturationValue = max(0.55, saturation)
    let brightnessValue = max(0.75, brightness)
    let first = UIColor(hue: hue, saturation: saturationValue, brightness: brightnessValue, alpha: 1.0)
    let second = UIColor(hue: (hue + 0.16).truncatingRemainder(dividingBy: 1.0), saturation: saturationValue, brightness: brightnessValue, alpha: 1.0)
    let third = UIColor(hue: (hue + 0.33).truncatingRemainder(dividingBy: 1.0), saturation: saturationValue, brightness: brightnessValue, alpha: 1.0)
    return [first.cgColor, second.cgColor, third.cgColor, first.cgColor]
}

private struct AyuRoundGeometry {
    let size: CGFloat
    let circleRect: CGRect
    let ringWidth: CGFloat

    init(design: AyuRoundDesign, size: CGFloat) {
        self.size = size
        self.ringWidth = design.ring == .none ? 0.0 : max(1.0, floor(size * design.ringWidth))
        let side = floor(size * (1.0 - design.padding * 2.0))
        self.circleRect = CGRect(x: floor((size - side) / 2.0), y: floor((size - side) / 2.0), width: side, height: side)
    }

    var center: CGPoint {
        return CGPoint(x: self.size * 0.5, y: self.size * 0.5)
    }

    var outerRadius: CGFloat {
        return self.circleRect.width * 0.5 + self.ringWidth
    }
}

enum AyuRoundOverlayHit {
    case rect(center: CGPoint, size: CGSize, rotation: CGFloat)
    case arc(radius: CGFloat, centerAngle: CGFloat, halfSpan: CGFloat, thickness: CGFloat)
}

private func ayuRoundArcFont(size: CGFloat) -> UIFont {
    return UIFont.systemFont(ofSize: max(4.0, size), weight: .heavy)
}

private func ayuRoundArcMetrics(text: String, fontSize: CGFloat) -> [(String, CGFloat)] {
    let font = ayuRoundArcFont(size: fontSize)
    let kern = fontSize * 0.16
    return text.map { character -> (String, CGFloat) in
        let string = String(character)
        let width = (string as NSString).size(withAttributes: [.font: font]).width + kern
        return (string, width)
    }
}

private func ayuRoundArcRadius(geometry: AyuRoundGeometry, fontSize: CGFloat, inner: Bool) -> CGFloat {
    let gap = max(2.0, geometry.size * 0.012)
    return geometry.outerRadius + gap + (inner ? fontSize * 0.78 : 0.0)
}

private func ayuRoundRenderArcText(overlay: AyuRoundOverlay, geometry: AyuRoundGeometry) -> (UIImage, CGFloat, CGFloat) {
    let fontSize = max(4.0, overlay.scale * geometry.size)
    let text = overlay.text ?? ""
    let metrics = ayuRoundArcMetrics(text: text, fontSize: fontSize)
    let total = metrics.reduce(0.0) { $0 + $1.1 }
    let radius = ayuRoundArcRadius(geometry: geometry, fontSize: fontSize, inner: overlay.arcInner)
    let halfSpan = total / max(1.0, radius) * 0.5
    let font = ayuRoundArcFont(size: fontSize)
    let color = UIColor(ayuRGBA: overlay.color)
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1.0
    let side = geometry.size
    let image = UIGraphicsImageRenderer(size: CGSize(width: side, height: side), format: format).image { context in
        let cg = context.cgContext
        let center = CGPoint(x: side * 0.5, y: side * 0.5)
        var offset: CGFloat = 0.0
        for (glyph, width) in metrics {
            let along = (offset + width * 0.5) / max(1.0, radius)
            let phi: CGFloat
            let rotation: CGFloat
            if overlay.arcInner {
                phi = CGFloat.pi * 0.5 + halfSpan - along
                rotation = phi - CGFloat.pi * 0.5
            } else {
                phi = -CGFloat.pi * 0.5 - halfSpan + along
                rotation = phi + CGFloat.pi * 0.5
            }
            cg.saveGState()
            cg.translateBy(x: center.x + radius * cos(phi), y: center.y + radius * sin(phi))
            cg.rotate(by: rotation)
            let glyphWidth = width - fontSize * 0.16
            (glyph as NSString).draw(at: CGPoint(x: -glyphWidth * 0.5, y: -font.ascender), withAttributes: [.font: font, .foregroundColor: color])
            cg.restoreGState()
            offset += width
        }
    }
    return (image, radius, halfSpan)
}

private func ayuRoundRenderText(_ text: String, color: UIColor, fontSize: CGFloat) -> UIImage {
    let font = UIFont.systemFont(ofSize: max(4.0, fontSize), weight: .bold)
    let attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color]
    let string = text.isEmpty ? " " : text
    let bounds = (string as NSString).boundingRect(with: CGSize(width: 10000.0, height: 10000.0), options: [.usesLineFragmentOrigin], attributes: attributes, context: nil)
    let size = CGSize(width: ceil(bounds.width) + 2.0, height: ceil(bounds.height) + 2.0)
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1.0
    return UIGraphicsImageRenderer(size: size, format: format).image { _ in
        let shadow = NSShadow()
        shadow.shadowColor = UIColor.black.withAlphaComponent(0.35)
        shadow.shadowBlurRadius = fontSize * 0.08
        shadow.shadowOffset = .zero
        var drawAttributes = attributes
        drawAttributes[.shadow] = shadow
        (string as NSString).draw(with: CGRect(x: 1.0, y: 1.0, width: size.width, height: size.height), options: [.usesLineFragmentOrigin], attributes: drawAttributes, context: nil)
    }
}

struct AyuRoundBuiltLayers {
    let root: CALayer
    let blurLayer: CALayer?
    let hits: [(String, AyuRoundOverlayHit)]
}

func ayuRoundBuildLayers(design: AyuRoundDesign, size: CGFloat, blurImage: CGImage?, contentLayer: CALayer, beginTime: CFTimeInterval, selectedId: String?) -> AyuRoundBuiltLayers {
    let geometry = AyuRoundGeometry(design: design, size: size)
    let root = CALayer()
    root.frame = CGRect(x: 0.0, y: 0.0, width: size, height: size)
    root.masksToBounds = true
    var blurLayer: CALayer?

    switch design.background {
    case .black:
        root.backgroundColor = UIColor.black.cgColor
    case .white:
        root.backgroundColor = UIColor.white.cgColor
    case .color:
        root.backgroundColor = UIColor(ayuRGBA: design.backgroundColor).cgColor
    case .blur:
        root.backgroundColor = UIColor.black.cgColor
        let layer = CALayer()
        layer.frame = root.bounds
        layer.contents = blurImage
        layer.contentsGravity = .resizeAspectFill
        layer.magnificationFilter = .linear
        root.addSublayer(layer)
        let dim = CALayer()
        dim.frame = root.bounds
        dim.backgroundColor = UIColor(white: 0.0, alpha: 0.18).cgColor
        root.addSublayer(dim)
        blurLayer = layer
    }

    contentLayer.frame = geometry.circleRect
    let mask = CAShapeLayer()
    mask.path = UIBezierPath(ovalIn: CGRect(origin: .zero, size: geometry.circleRect.size)).cgPath
    contentLayer.mask = mask
    root.addSublayer(contentLayer)

    if design.ring != .none {
        let ringWidth = geometry.ringWidth
        let ringRect = geometry.circleRect.insetBy(dx: -ringWidth * 0.5, dy: -ringWidth * 0.5)
        let ringPath = UIBezierPath(ovalIn: ringRect).cgPath
        let ringColor = UIColor(ayuRGBA: design.ringColor)
        switch design.ring {
        case .none:
            break
        case .solid, .neon:
            let ring = CAShapeLayer()
            ring.frame = root.bounds
            ring.path = ringPath
            ring.fillColor = UIColor.clear.cgColor
            ring.strokeColor = ringColor.cgColor
            ring.lineWidth = ringWidth
            if design.ring == .neon {
                ring.shadowColor = ringColor.cgColor
                ring.shadowOpacity = 1.0
                ring.shadowRadius = max(6.0, ringWidth * 1.6)
                ring.shadowOffset = .zero
                root.addSublayer(ring)
                let core = CAShapeLayer()
                core.frame = root.bounds
                core.path = ringPath
                core.fillColor = UIColor.clear.cgColor
                core.strokeColor = UIColor.white.withAlphaComponent(0.85).cgColor
                core.lineWidth = max(1.0, ringWidth * 0.3)
                root.addSublayer(core)
            } else {
                root.addSublayer(ring)
            }
        case .gradient:
            let gradient = CAGradientLayer()
            gradient.type = .conic
            gradient.frame = root.bounds
            gradient.startPoint = CGPoint(x: 0.5, y: 0.5)
            gradient.endPoint = CGPoint(x: 0.5, y: 0.0)
            gradient.colors = ayuRoundGradientColors(ringColor)
            let ringMask = CAShapeLayer()
            ringMask.frame = root.bounds
            ringMask.path = ringPath
            ringMask.fillColor = UIColor.clear.cgColor
            ringMask.strokeColor = UIColor.black.cgColor
            ringMask.lineWidth = ringWidth
            let container = CALayer()
            container.frame = root.bounds
            container.addSublayer(gradient)
            container.mask = ringMask
            if design.rotate {
                let rotation = CABasicAnimation(keyPath: "transform.rotation.z")
                rotation.fromValue = 0.0
                rotation.toValue = Double.pi * 2.0
                rotation.duration = 4.0
                rotation.repeatCount = .infinity
                rotation.beginTime = beginTime
                rotation.isRemovedOnCompletion = false
                gradient.add(rotation, forKey: "rotation")
            }
            root.addSublayer(container)
        }
    }

    var hits: [(String, AyuRoundOverlayHit)] = []
    for overlay in design.overlays {
        let color = UIColor(ayuRGBA: overlay.color)
        switch overlay.kind {
        case .arcText:
            let (image, radius, halfSpan) = ayuRoundRenderArcText(overlay: overlay, geometry: geometry)
            let layer = CALayer()
            layer.frame = root.bounds
            layer.contents = image.cgImage
            let base: CGFloat = overlay.arcInner ? 180.0 : 0.0
            layer.setAffineTransform(CGAffineTransform(rotationAngle: (overlay.arcAngle - base) * CGFloat.pi / 180.0))
            root.addSublayer(layer)
            let fontSize = max(4.0, overlay.scale * size)
            hits.append((overlay.id, .arc(radius: overlay.arcInner ? radius - fontSize * 0.4 : radius + fontSize * 0.4, centerAngle: overlay.arcAngle, halfSpan: halfSpan, thickness: fontSize)))
        case .logo:
            let side = overlay.scale * size
            let layer = AyuRoundPlaneLogo.makeLayer(side: side, color: color, beginTime: beginTime)
            layer.position = CGPoint(x: overlay.centerX * size, y: overlay.centerY * size)
            layer.setAffineTransform(CGAffineTransform(rotationAngle: overlay.rotation))
            root.addSublayer(layer)
            hits.append((overlay.id, .rect(center: layer.position, size: CGSize(width: side * 0.6, height: side * 0.6), rotation: overlay.rotation)))
        case .text, .image:
            var image: UIImage?
            var layerSize = CGSize()
            switch overlay.kind {
            case .text:
                let rendered = ayuRoundRenderText(overlay.text ?? "", color: color, fontSize: overlay.scale * size)
                image = rendered
                layerSize = rendered.size
            default:
                if let file = overlay.imageFile, let loaded = AyuRoundDesignStore.shared.image(named: file) {
                    image = loaded
                    let width = overlay.scale * size
                    layerSize = CGSize(width: width, height: width * loaded.size.height / max(1.0, loaded.size.width))
                }
            }
            guard let image else {
                continue
            }
            let layer = CALayer()
            layer.bounds = CGRect(origin: .zero, size: layerSize)
            layer.position = CGPoint(x: overlay.centerX * size, y: overlay.centerY * size)
            layer.contents = image.cgImage
            layer.contentsGravity = .resizeAspect
            layer.setAffineTransform(CGAffineTransform(rotationAngle: overlay.rotation))
            root.addSublayer(layer)
            hits.append((overlay.id, .rect(center: layer.position, size: layerSize, rotation: overlay.rotation)))
        }
    }

    if let selectedId, let hit = hits.first(where: { $0.0 == selectedId })?.1 {
        let outline = CAShapeLayer()
        outline.frame = root.bounds
        outline.fillColor = UIColor.clear.cgColor
        outline.strokeColor = UIColor.white.cgColor
        outline.lineWidth = 1.5
        outline.lineDashPattern = [5, 4]
        outline.shadowColor = UIColor.black.cgColor
        outline.shadowOpacity = 0.6
        outline.shadowRadius = 2.0
        outline.shadowOffset = .zero
        switch hit {
        case let .rect(center, size, rotation):
            let rect = CGRect(x: -size.width * 0.5 - 4.0, y: -size.height * 0.5 - 4.0, width: size.width + 8.0, height: size.height + 8.0)
            var transform = CGAffineTransform(translationX: center.x, y: center.y).rotated(by: rotation)
            outline.path = UIBezierPath(roundedRect: rect, cornerRadius: 6.0).cgPath.copy(using: &transform)
        case let .arc(radius, centerAngle, halfSpan, thickness):
            let start = (centerAngle - 90.0) * CGFloat.pi / 180.0 - halfSpan - 0.04
            let end = (centerAngle - 90.0) * CGFloat.pi / 180.0 + halfSpan + 0.04
            let path = UIBezierPath()
            path.addArc(withCenter: geometry.center, radius: radius + thickness * 0.7, startAngle: start, endAngle: end, clockwise: true)
            path.addArc(withCenter: geometry.center, radius: max(1.0, radius - thickness * 0.7), startAngle: end, endAngle: start, clockwise: false)
            path.close()
            outline.path = path.cgPath
        }
        root.addSublayer(outline)
    }

    return AyuRoundBuiltLayers(root: root, blurLayer: blurLayer, hits: hits)
}

private func ayuRoundHitTest(_ point: CGPoint, hits: [(String, AyuRoundOverlayHit)], size: CGFloat) -> String? {
    let center = CGPoint(x: size * 0.5, y: size * 0.5)
    for (id, hit) in hits.reversed() {
        switch hit {
        case let .rect(rectCenter, rectSize, rotation):
            let dx = point.x - rectCenter.x
            let dy = point.y - rectCenter.y
            let localX = dx * cos(-rotation) - dy * sin(-rotation)
            let localY = dx * sin(-rotation) + dy * cos(-rotation)
            let slop: CGFloat = 12.0
            if abs(localX) <= rectSize.width * 0.5 + slop && abs(localY) <= rectSize.height * 0.5 + slop {
                return id
            }
        case let .arc(radius, centerAngle, halfSpan, thickness):
            let dx = point.x - center.x
            let dy = point.y - center.y
            let distance = sqrt(dx * dx + dy * dy)
            guard abs(distance - radius) <= thickness * 1.2 + 10.0 else {
                continue
            }
            let angle = atan2(dy, dx) + CGFloat.pi * 0.5
            let target = centerAngle * CGFloat.pi / 180.0
            var diff = (angle - target).truncatingRemainder(dividingBy: CGFloat.pi * 2.0)
            if diff > CGFloat.pi {
                diff -= CGFloat.pi * 2.0
            } else if diff < -CGFloat.pi {
                diff += CGFloat.pi * 2.0
            }
            if abs(diff) <= halfSpan + 0.12 {
                return id
            }
        }
    }
    return nil
}

private func ayuRoundBlurredCGImage(_ image: CIImage, context: CIContext, side: CGFloat) -> CGImage? {
    let extent = image.extent
    guard extent.width > 0.0, extent.height > 0.0 else {
        return nil
    }
    let factor = side / min(extent.width, extent.height)
    let scaled = image.transformed(by: CGAffineTransform(scaleX: factor, y: factor))
    guard let filter = CIFilter(name: "CIGaussianBlur") else {
        return nil
    }
    filter.setValue(scaled.clampedToExtent(), forKey: kCIInputImageKey)
    filter.setValue(side * 0.06, forKey: kCIInputRadiusKey)
    guard let output = filter.outputImage?.cropped(to: scaled.extent) else {
        return nil
    }
    return context.createCGImage(output, from: scaled.extent)
}

private func ayuRoundBlurredFrame(asset: AVAsset) -> CGImage? {
    let generator = AVAssetImageGenerator(asset: asset)
    generator.appliesPreferredTrackTransform = true
    generator.maximumSize = CGSize(width: 480.0, height: 480.0)
    guard let cgImage = try? generator.copyCGImage(at: CMTime(seconds: 0.2, preferredTimescale: 600), actualTime: nil) else {
        return nil
    }
    return ayuRoundBlurredCGImage(CIImage(cgImage: cgImage), context: CIContext(options: nil), side: 120.0)
}

private final class AyuRoundCameraFeed: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    private let session = AVCaptureSession()
    private let queue = DispatchQueue(label: "org.ayugram.round-design-camera", qos: .userInitiated)
    private let ciContext = CIContext(options: [.cacheIntermediates: false])
    private var configured = false
    private var frameIndex = 0
    var onFrame: ((CGImage, CGImage?) -> Void)?

    func start() {
        self.queue.async {
            if !self.configured {
                self.configured = true
                self.session.beginConfiguration()
                self.session.sessionPreset = .vga640x480
                if let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .front), let input = try? AVCaptureDeviceInput(device: device), self.session.canAddInput(input) {
                    self.session.addInput(input)
                }
                let output = AVCaptureVideoDataOutput()
                output.alwaysDiscardsLateVideoFrames = true
                output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: NSNumber(value: kCVPixelFormatType_32BGRA)]
                output.setSampleBufferDelegate(self, queue: self.queue)
                if self.session.canAddOutput(output) {
                    self.session.addOutput(output)
                }
                if let connection = output.connection(with: .video) {
                    if connection.isVideoOrientationSupported {
                        connection.videoOrientation = .portrait
                    }
                    if connection.isVideoMirroringSupported {
                        connection.isVideoMirrored = true
                    }
                }
                self.session.commitConfiguration()
            }
            if !self.session.isRunning {
                self.session.startRunning()
            }
        }
    }

    func stop() {
        self.queue.async {
            if self.session.isRunning {
                self.session.stopRunning()
            }
        }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else {
            return
        }
        let image = CIImage(cvPixelBuffer: pixelBuffer)
        let extent = image.extent
        let side = min(extent.width, extent.height)
        let square = image.cropped(to: CGRect(x: extent.midX - side * 0.5, y: extent.midY - side * 0.5, width: side, height: side))
        guard let sharp = self.ciContext.createCGImage(square, from: square.extent) else {
            return
        }
        self.frameIndex += 1
        let blur = self.frameIndex % 2 == 0 ? ayuRoundBlurredCGImage(image, context: self.ciContext, side: 64.0) : nil
        DispatchQueue.main.async {
            self.onFrame?(sharp, blur)
        }
    }
}

private final class AyuRoundPreviewView: UIView {
    let contentLayer = CALayer()
    var playerLayer: AVPlayerLayer?
    private var built: AyuRoundBuiltLayers?
    private var builtSide: CGFloat = 0.0
    var blurImage: CGImage?

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.clipsToBounds = true
        self.layer.cornerRadius = 22.0
        self.layer.cornerCurve = .continuous
        self.contentLayer.contentsGravity = .resizeAspectFill
        self.contentLayer.backgroundColor = UIColor(white: 0.12, alpha: 1.0).cgColor
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    var side: CGFloat {
        return self.builtSide
    }

    var hits: [(String, AyuRoundOverlayHit)] {
        return self.built?.hits ?? []
    }

    func apply(design: AyuRoundDesign, selectedId: String?) {
        let side = min(self.bounds.width, self.bounds.height)
        guard side > 0.0 else {
            return
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.built?.root.removeFromSuperlayer()
        self.contentLayer.removeFromSuperlayer()
        let content: CALayer = self.playerLayer ?? self.contentLayer
        content.removeFromSuperlayer()
        let built = ayuRoundBuildLayers(design: design, size: side, blurImage: self.blurImage, contentLayer: content, beginTime: CACurrentMediaTime(), selectedId: selectedId)
        built.root.frame = CGRect(x: floor((self.bounds.width - side) / 2.0), y: floor((self.bounds.height - side) / 2.0), width: side, height: side)
        self.layer.insertSublayer(built.root, at: 0)
        self.built = built
        self.builtSide = side
        CATransaction.commit()
    }

    func updateLiveFrame(sharp: CGImage, blur: CGImage?) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.contentLayer.contents = sharp
        if let blur {
            self.blurImage = blur
            self.built?.blurLayer?.contents = blur
        }
        CATransaction.commit()
    }

    func convertToDesign(_ point: CGPoint) -> CGPoint {
        let side = self.builtSide
        return CGPoint(x: point.x - floor((self.bounds.width - side) / 2.0), y: point.y - floor((self.bounds.height - side) / 2.0))
    }
}

private class AyuRoundPaddedButton: UIButton {
    var padding = UIEdgeInsets()

    override var intrinsicContentSize: CGSize {
        let size = self.titleLabel?.intrinsicContentSize ?? .zero
        return CGSize(width: size.width + self.padding.left + self.padding.right, height: size.height + self.padding.top + self.padding.bottom)
    }
}

private final class AyuRoundChip: AyuRoundPaddedButton {
    var isChosen = false {
        didSet {
            self.updateLook()
        }
    }
    private let accent: UIColor
    private let base: UIColor
    private let text: UIColor

    init(title: String, accent: UIColor, base: UIColor, text: UIColor) {
        self.accent = accent
        self.base = base
        self.text = text
        super.init(frame: .zero)
        self.setTitle(title, for: .normal)
        self.titleLabel?.font = UIFont.systemFont(ofSize: 15.0, weight: .semibold)
        self.padding = UIEdgeInsets(top: 9.0, left: 14.0, bottom: 9.0, right: 14.0)
        self.layer.cornerRadius = 17.0
        self.layer.cornerCurve = .continuous
        self.updateLook()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func updateLook() {
        self.backgroundColor = self.isChosen ? self.accent : self.base
        self.setTitleColor(self.isChosen ? .white : self.text, for: .normal)
    }
}

enum AyuRoundDesignMode {
    case settings
    case video(URL)
}

final class AyuRoundDesignViewController: UIViewController, UIGestureRecognizerDelegate, PHPickerViewControllerDelegate {
    private let mode: AyuRoundDesignMode
    private let locale: String
    private let theme: PresentationTheme
    private var design: AyuRoundDesign
    private var selectedId: String?

    private let scrollView = UIScrollView()
    private let preview = AyuRoundPreviewView()
    private let previewButton = AyuRoundPaddedButton(type: .custom)
    private var camera: AyuRoundCameraFeed?
    private var player: AVQueuePlayer?
    private var looper: AVPlayerLooper?
    private var asset: AVAsset?
    private var exportSession: AVAssetExportSession?

    private let selectionBar = UIStackView()
    private let selectionColors = UIStackView()
    private var presetChips: [(String, AyuRoundChip)] = []
    private var ringChips: [AyuRoundChip] = []
    private var backgroundChips: [AyuRoundChip] = []
    private let ringPalette = UIStackView()
    private let ringWell = UIColorWell()
    private let backgroundPalette = UIStackView()
    private let backgroundWell = UIColorWell()
    private let widthSlider = UISlider()
    private let paddingSlider = UISlider()
    private let rotateSwitch = UISwitch()
    private let rotateRow = UIStackView()
    private let saveButton = UIButton(type: .system)
    private let spinner = UIActivityIndicatorView(style: .medium)

    private var gestureStartCenter = CGPoint()
    private var gestureStartScale: CGFloat = 1.0
    private var gestureStartRotation: CGFloat = 0.0
    private var saveWork: DispatchWorkItem?

    init(mode: AyuRoundDesignMode, locale: String, theme: PresentationTheme) {
        self.mode = mode
        self.locale = locale
        self.theme = theme
        self.design = AyuRoundDesignStore.shared.design
        super.init(nibName: nil, bundle: nil)
        self.modalPresentationStyle = .pageSheet
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func s(_ key: String) -> String {
        return i18n(key, self.locale)
    }

    private func header(_ key: String) -> UILabel {
        let label = UILabel()
        label.text = self.s(key)
        label.font = UIFont.systemFont(ofSize: 13.0, weight: .semibold)
        label.textColor = self.theme.list.itemSecondaryTextColor
        return label
    }

    private func chip(_ title: String) -> AyuRoundChip {
        return AyuRoundChip(title: title, accent: self.theme.list.itemAccentColor, base: self.theme.list.itemBlocksBackgroundColor, text: self.theme.list.itemPrimaryTextColor)
    }

    private func chipRow(_ chips: [UIView], scrollable: Bool) -> UIView {
        let stack = UIStackView(arrangedSubviews: chips)
        stack.axis = .horizontal
        stack.spacing = 8.0
        if !scrollable {
            stack.distribution = .fillEqually
            return stack
        }
        let scroll = UIScrollView()
        scroll.showsHorizontalScrollIndicator = false
        scroll.alwaysBounceHorizontal = true
        stack.translatesAutoresizingMaskIntoConstraints = false
        scroll.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: scroll.contentLayoutGuide.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: scroll.contentLayoutGuide.trailingAnchor),
            stack.topAnchor.constraint(equalTo: scroll.contentLayoutGuide.topAnchor),
            stack.bottomAnchor.constraint(equalTo: scroll.contentLayoutGuide.bottomAnchor),
            stack.heightAnchor.constraint(equalTo: scroll.frameLayoutGuide.heightAnchor),
            scroll.heightAnchor.constraint(equalToConstant: 36.0)
        ])
        return scroll
    }

    private func paletteRow(_ stack: UIStackView, well: UIColorWell, action: Selector, wellAction: Selector) {
        stack.axis = .horizontal
        stack.spacing = 10.0
        stack.alignment = .center
        for (index, value) in ayuRoundPalette.enumerated() {
            let button = UIButton(type: .custom)
            button.backgroundColor = UIColor(ayuRGBA: value)
            button.layer.cornerRadius = 15.0
            button.layer.borderWidth = 1.0
            button.layer.borderColor = self.theme.list.itemPlainSeparatorColor.cgColor
            button.tag = index
            button.widthAnchor.constraint(equalToConstant: 30.0).isActive = true
            button.heightAnchor.constraint(equalToConstant: 30.0).isActive = true
            button.addTarget(self, action: action, for: .touchUpInside)
            stack.addArrangedSubview(button)
        }
        well.supportsAlpha = false
        well.addTarget(self, action: wellAction, for: .valueChanged)
        stack.addArrangedSubview(well)
    }

    private func addButton(_ key: String, symbol: String, action: Selector) -> UIButton {
        let button = UIButton(type: .system)
        let config = UIImage.SymbolConfiguration(pointSize: 18.0, weight: .semibold)
        button.setImage(UIImage(systemName: symbol, withConfiguration: config), for: .normal)
        button.setTitle(self.s(key), for: .normal)
        button.titleLabel?.font = UIFont.systemFont(ofSize: 12.0, weight: .semibold)
        button.titleLabel?.numberOfLines = 2
        button.titleLabel?.textAlignment = .center
        button.tintColor = self.theme.list.itemAccentColor
        button.setTitleColor(self.theme.list.itemPrimaryTextColor, for: .normal)
        button.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        button.layer.cornerRadius = 14.0
        button.layer.cornerCurve = .continuous
        button.heightAnchor.constraint(equalToConstant: 72.0).isActive = true
        button.addTarget(self, action: action, for: .touchUpInside)
        return button
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        self.view.backgroundColor = self.theme.list.blocksBackgroundColor
        self.overrideUserInterfaceStyle = self.theme.overallDarkAppearance ? .dark : .light

        let title = UILabel()
        title.text = self.s("Ayu.RoundDesign.Title")
        title.font = UIFont.systemFont(ofSize: 20.0, weight: .bold)
        title.textColor = self.theme.list.itemPrimaryTextColor
        title.textAlignment = .center

        let closeButton = UIButton(type: .system)
        closeButton.setImage(UIImage(systemName: "xmark.circle.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 24.0)), for: .normal)
        closeButton.tintColor = self.theme.list.itemSecondaryTextColor
        closeButton.addTarget(self, action: #selector(self.closePressed), for: .touchUpInside)

        self.preview.translatesAutoresizingMaskIntoConstraints = false
        self.preview.heightAnchor.constraint(equalTo: self.preview.widthAnchor).isActive = true
        self.preview.backgroundColor = self.theme.list.itemBlocksBackgroundColor

        self.previewButton.setTitle(self.s("Ayu.RoundDesign.ShowPreview"), for: .normal)
        self.previewButton.titleLabel?.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
        self.previewButton.setTitleColor(.white, for: .normal)
        self.previewButton.backgroundColor = UIColor(white: 0.25, alpha: 0.85)
        self.previewButton.padding = UIEdgeInsets(top: 12.0, left: 20.0, bottom: 12.0, right: 20.0)
        self.previewButton.layer.cornerRadius = 22.0
        self.previewButton.layer.cornerCurve = .continuous
        self.previewButton.addTarget(self, action: #selector(self.showPreviewPressed), for: .touchUpInside)
        self.previewButton.translatesAutoresizingMaskIntoConstraints = false
        self.preview.addSubview(self.previewButton)
        NSLayoutConstraint.activate([
            self.previewButton.centerXAnchor.constraint(equalTo: self.preview.centerXAnchor),
            self.previewButton.centerYAnchor.constraint(equalTo: self.preview.centerYAnchor)
        ])

        let tap = UITapGestureRecognizer(target: self, action: #selector(self.previewTapped(_:)))
        let pan = UIPanGestureRecognizer(target: self, action: #selector(self.previewPanned(_:)))
        pan.maximumNumberOfTouches = 1
        let pinch = UIPinchGestureRecognizer(target: self, action: #selector(self.previewPinched(_:)))
        let rotation = UIRotationGestureRecognizer(target: self, action: #selector(self.previewRotated(_:)))
        for recognizer in [tap, pan, pinch, rotation] as [UIGestureRecognizer] {
            recognizer.delegate = self
            self.preview.addGestureRecognizer(recognizer)
        }

        self.selectionBar.axis = .horizontal
        self.selectionBar.spacing = 10.0
        self.selectionBar.alignment = .center
        self.selectionColors.axis = .horizontal
        self.selectionColors.spacing = 8.0
        for (index, value) in ayuRoundPalette.enumerated() {
            let button = UIButton(type: .custom)
            button.backgroundColor = UIColor(ayuRGBA: value)
            button.layer.cornerRadius = 13.0
            button.layer.borderWidth = 1.0
            button.layer.borderColor = self.theme.list.itemPlainSeparatorColor.cgColor
            button.tag = index
            button.widthAnchor.constraint(equalToConstant: 26.0).isActive = true
            button.heightAnchor.constraint(equalToConstant: 26.0).isActive = true
            button.addTarget(self, action: #selector(self.selectionColorPressed(_:)), for: .touchUpInside)
            self.selectionColors.addArrangedSubview(button)
        }
        let editButton = UIButton(type: .system)
        editButton.setImage(UIImage(systemName: "pencil"), for: .normal)
        editButton.addTarget(self, action: #selector(self.editSelectedPressed), for: .touchUpInside)
        let frontButton = UIButton(type: .system)
        frontButton.setImage(UIImage(systemName: "square.3.layers.3d.top.filled"), for: .normal)
        frontButton.addTarget(self, action: #selector(self.frontSelectedPressed), for: .touchUpInside)
        let deleteButton = UIButton(type: .system)
        deleteButton.setImage(UIImage(systemName: "trash"), for: .normal)
        deleteButton.tintColor = .systemRed
        deleteButton.addTarget(self, action: #selector(self.deleteSelectedPressed), for: .touchUpInside)
        let spacer = UIView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        for view in [self.selectionColors, spacer, editButton, frontButton, deleteButton] as [UIView] {
            self.selectionBar.addArrangedSubview(view)
        }
        for button in [editButton, frontButton, deleteButton] {
            button.widthAnchor.constraint(equalToConstant: 34.0).isActive = true
        }
        self.selectionBar.isHidden = true

        for preset in ayuRoundPresets {
            let chip = self.chip(self.s(preset.titleKey))
            chip.addTarget(self, action: #selector(self.presetPressed(_:)), for: .touchUpInside)
            self.presetChips.append((preset.id, chip))
        }

        let addRow = UIStackView(arrangedSubviews: [
            self.addButton("Ayu.RoundDesign.AddPhoto", symbol: "photo.on.rectangle", action: #selector(self.addPhotoPressed)),
            self.addButton("Ayu.RoundDesign.AddText", symbol: "textformat", action: #selector(self.addTextPressed)),
            self.addButton("Ayu.RoundDesign.AddArcText", symbol: "circle.dashed", action: #selector(self.addArcTextPressed)),
            self.addButton("Ayu.RoundDesign.AddLogo", symbol: "paperplane.fill", action: #selector(self.addLogoPressed))
        ])
        addRow.axis = .horizontal
        addRow.spacing = 8.0
        addRow.distribution = .fillEqually

        for (index, key) in ["Ayu.RoundStudio.RingNone", "Ayu.RoundStudio.RingSolid", "Ayu.RoundStudio.RingGradient", "Ayu.RoundStudio.RingNeon"].enumerated() {
            let chip = self.chip(self.s(key))
            chip.tag = index
            chip.titleLabel?.adjustsFontSizeToFitWidth = true
            chip.addTarget(self, action: #selector(self.ringPressed(_:)), for: .touchUpInside)
            self.ringChips.append(chip)
        }
        for (index, key) in ["Ayu.RoundStudio.BgBlack", "Ayu.RoundStudio.BgWhite", "Ayu.RoundStudio.BgBlur", "Ayu.RoundStudio.BgColor"].enumerated() {
            let chip = self.chip(self.s(key))
            chip.tag = index
            chip.titleLabel?.adjustsFontSizeToFitWidth = true
            chip.addTarget(self, action: #selector(self.backgroundPressed(_:)), for: .touchUpInside)
            self.backgroundChips.append(chip)
        }
        self.paletteRow(self.ringPalette, well: self.ringWell, action: #selector(self.ringPalettePressed(_:)), wellAction: #selector(self.ringWellChanged))
        self.paletteRow(self.backgroundPalette, well: self.backgroundWell, action: #selector(self.backgroundPalettePressed(_:)), wellAction: #selector(self.backgroundWellChanged))

        self.widthSlider.minimumValue = 0.005
        self.widthSlider.maximumValue = 0.08
        self.widthSlider.addTarget(self, action: #selector(self.slidersChanged), for: .valueChanged)
        self.paddingSlider.minimumValue = 0.0
        self.paddingSlider.maximumValue = 0.3
        self.paddingSlider.addTarget(self, action: #selector(self.slidersChanged), for: .valueChanged)
        self.rotateSwitch.onTintColor = self.theme.list.itemAccentColor
        self.rotateSwitch.addTarget(self, action: #selector(self.slidersChanged), for: .valueChanged)
        let rotateLabel = UILabel()
        rotateLabel.text = self.s("Ayu.RoundStudio.Rotate")
        rotateLabel.font = UIFont.systemFont(ofSize: 16.0)
        rotateLabel.textColor = self.theme.list.itemPrimaryTextColor
        self.rotateRow.addArrangedSubview(rotateLabel)
        self.rotateRow.addArrangedSubview(self.rotateSwitch)
        self.rotateRow.axis = .horizontal
        self.rotateRow.distribution = .equalSpacing

        let hint = UILabel()
        hint.text = self.s("Ayu.RoundDesign.Hint")
        hint.font = UIFont.systemFont(ofSize: 13.0)
        hint.numberOfLines = 0
        hint.textColor = self.theme.list.itemSecondaryTextColor

        var arranged: [UIView] = [
            self.preview,
            self.selectionBar,
            hint,
            self.header("Ayu.RoundDesign.Presets"), self.chipRow(self.presetChips.map { $0.1 }, scrollable: true),
            self.header("Ayu.RoundDesign.Add"), addRow,
            self.header("Ayu.RoundStudio.Ring"), self.chipRow(self.ringChips, scrollable: false),
            self.ringPalette,
            self.header("Ayu.RoundStudio.Width"), self.widthSlider,
            self.rotateRow,
            self.header("Ayu.RoundStudio.Background"), self.chipRow(self.backgroundChips, scrollable: false),
            self.backgroundPalette,
            self.header("Ayu.RoundStudio.Padding"), self.paddingSlider
        ]
        if case .video = self.mode {
            self.saveButton.setTitle(self.s("Ayu.RoundStudio.Save"), for: .normal)
            self.saveButton.titleLabel?.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
            self.saveButton.backgroundColor = self.theme.list.itemAccentColor
            self.saveButton.setTitleColor(.white, for: .normal)
            self.saveButton.layer.cornerRadius = 14.0
            self.saveButton.layer.cornerCurve = .continuous
            self.saveButton.heightAnchor.constraint(equalToConstant: 52.0).isActive = true
            self.saveButton.addTarget(self, action: #selector(self.savePressed), for: .touchUpInside)
            self.spinner.color = .white
            self.spinner.hidesWhenStopped = true
            self.saveButton.addSubview(self.spinner)
            arranged.append(self.saveButton)
        }

        let stack = UIStackView(arrangedSubviews: arranged)
        stack.axis = .vertical
        stack.spacing = 10.0
        stack.setCustomSpacing(14.0, after: self.preview)
        stack.setCustomSpacing(18.0, after: hint)
        stack.translatesAutoresizingMaskIntoConstraints = false

        title.translatesAutoresizingMaskIntoConstraints = false
        closeButton.translatesAutoresizingMaskIntoConstraints = false
        self.scrollView.translatesAutoresizingMaskIntoConstraints = false
        self.scrollView.delaysContentTouches = false
        self.view.addSubview(title)
        self.view.addSubview(closeButton)
        self.view.addSubview(self.scrollView)
        self.scrollView.addSubview(stack)

        NSLayoutConstraint.activate([
            title.topAnchor.constraint(equalTo: self.view.safeAreaLayoutGuide.topAnchor, constant: 14.0),
            title.centerXAnchor.constraint(equalTo: self.view.centerXAnchor),
            closeButton.centerYAnchor.constraint(equalTo: title.centerYAnchor),
            closeButton.trailingAnchor.constraint(equalTo: self.view.trailingAnchor, constant: -16.0),
            self.scrollView.topAnchor.constraint(equalTo: title.bottomAnchor, constant: 12.0),
            self.scrollView.leadingAnchor.constraint(equalTo: self.view.leadingAnchor),
            self.scrollView.trailingAnchor.constraint(equalTo: self.view.trailingAnchor),
            self.scrollView.bottomAnchor.constraint(equalTo: self.view.bottomAnchor),
            stack.topAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.topAnchor),
            stack.bottomAnchor.constraint(equalTo: self.scrollView.contentLayoutGuide.bottomAnchor, constant: -32.0),
            stack.leadingAnchor.constraint(equalTo: self.scrollView.frameLayoutGuide.leadingAnchor, constant: 20.0),
            stack.trailingAnchor.constraint(equalTo: self.scrollView.frameLayoutGuide.trailingAnchor, constant: -20.0)
        ])

        if case let .video(url) = self.mode {
            self.previewButton.isHidden = true
            let asset = AVURLAsset(url: url)
            self.asset = asset
            let item = AVPlayerItem(asset: asset)
            let player = AVQueuePlayer()
            self.looper = AVPlayerLooper(player: player, templateItem: item)
            self.player = player
            let playerLayer = AVPlayerLayer(player: player)
            playerLayer.videoGravity = .resizeAspectFill
            self.preview.playerLayer = playerLayer
            player.play()
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                let image = ayuRoundBlurredFrame(asset: asset)
                DispatchQueue.main.async {
                    guard let self else {
                        return
                    }
                    self.preview.blurImage = image
                    self.refresh()
                }
            }
        }
        self.syncControls()
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        self.spinner.center = CGPoint(x: self.saveButton.bounds.midX, y: self.saveButton.bounds.midY)
        if abs(self.preview.side - min(self.preview.bounds.width, self.preview.bounds.height)) > 0.5 {
            self.refresh()
        }
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        self.player?.pause()
        self.camera?.stop()
        self.saveWork?.perform()
    }

    private func refresh() {
        self.preview.apply(design: self.design, selectedId: self.selectedId)
        self.selectionBar.isHidden = self.selectedId == nil
    }

    private func syncControls() {
        for (id, chip) in self.presetChips {
            chip.isChosen = id == self.design.preset
        }
        for chip in self.ringChips {
            chip.isChosen = chip.tag == self.design.ring.rawValue
        }
        for chip in self.backgroundChips {
            chip.isChosen = chip.tag == self.design.background.rawValue
        }
        self.ringWell.selectedColor = UIColor(ayuRGBA: self.design.ringColor)
        self.backgroundWell.selectedColor = UIColor(ayuRGBA: self.design.backgroundColor)
        self.widthSlider.value = Float(self.design.ringWidth)
        self.paddingSlider.value = Float(self.design.padding)
        self.rotateSwitch.isOn = self.design.rotate
        self.ringPalette.isHidden = self.design.ring == .none
        self.widthSlider.isEnabled = self.design.ring != .none
        self.rotateRow.isHidden = self.design.ring != .gradient
        self.backgroundPalette.isHidden = self.design.background != .color
        self.refresh()
    }

    private func commit(markCustom: Bool = true) {
        if markCustom && self.design.preset != "none" {
            let reference = ayuRoundPreset(self.design.preset).apply(self.design)
            if reference.ring != self.design.ring || reference.ringColor != self.design.ringColor || abs(reference.ringWidth - self.design.ringWidth) > 0.0001 || reference.background != self.design.background || abs(reference.padding - self.design.padding) > 0.0001 {
                self.design.preset = "custom"
            }
        }
        self.syncControls()
        self.saveWork?.cancel()
        let design = self.design
        let work = DispatchWorkItem {
            AyuRoundDesignStore.shared.update(design)
        }
        self.saveWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: work)
    }

    private func updateSelected(_ body: (inout AyuRoundOverlay) -> Void) {
        guard let selectedId = self.selectedId, let index = self.design.overlays.firstIndex(where: { $0.id == selectedId }) else {
            return
        }
        body(&self.design.overlays[index])
        self.design.overlays[index].fromPreset = false
    }

    private var selectedOverlay: AyuRoundOverlay? {
        guard let selectedId = self.selectedId else {
            return nil
        }
        return self.design.overlays.first(where: { $0.id == selectedId })
    }

    @objc private func closePressed() {
        self.exportSession?.cancelExport()
        self.dismiss(animated: true)
    }

    @objc private func showPreviewPressed() {
        AVCaptureDevice.requestAccess(for: .video) { [weak self] granted in
            DispatchQueue.main.async {
                guard let self else {
                    return
                }
                guard granted else {
                    self.showMessage("Ayu.RoundDesign.NoCamera")
                    return
                }
                self.previewButton.isHidden = true
                let camera = AyuRoundCameraFeed()
                camera.onFrame = { [weak self] sharp, blur in
                    self?.preview.updateLiveFrame(sharp: sharp, blur: blur)
                }
                self.camera = camera
                camera.start()
            }
        }
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        return gestureRecognizer.view === otherGestureRecognizer.view
    }

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer is UITapGestureRecognizer {
            return true
        }
        if gestureRecognizer is UIPanGestureRecognizer {
            let point = self.preview.convertToDesign(gestureRecognizer.location(in: self.preview))
            if let hit = ayuRoundHitTest(point, hits: self.preview.hits, size: self.preview.side) {
                if hit != self.selectedId {
                    self.selectedId = hit
                    self.refresh()
                }
                return true
            }
            return false
        }
        return self.selectedId != nil
    }

    @objc private func previewTapped(_ recognizer: UITapGestureRecognizer) {
        let point = self.preview.convertToDesign(recognizer.location(in: self.preview))
        if self.previewButton.isHidden == false && self.previewButton.frame.contains(recognizer.location(in: self.preview)) {
            return
        }
        self.selectedId = ayuRoundHitTest(point, hits: self.preview.hits, size: self.preview.side)
        self.refresh()
    }

    @objc private func previewPanned(_ recognizer: UIPanGestureRecognizer) {
        guard let overlay = self.selectedOverlay else {
            return
        }
        let side = max(1.0, self.preview.side)
        switch recognizer.state {
        case .began:
            self.gestureStartCenter = CGPoint(x: overlay.centerX, y: overlay.centerY)
        case .changed:
            if overlay.kind == .arcText {
                let point = self.preview.convertToDesign(recognizer.location(in: self.preview))
                let angle = atan2(point.y - side * 0.5, point.x - side * 0.5) * 180.0 / CGFloat.pi + 90.0
                self.updateSelected { $0.arcAngle = angle }
            } else {
                let translation = recognizer.translation(in: self.preview)
                let start = self.gestureStartCenter
                self.updateSelected {
                    $0.centerX = max(-0.2, min(1.2, start.x + translation.x / side))
                    $0.centerY = max(-0.2, min(1.2, start.y + translation.y / side))
                }
            }
            self.refresh()
        case .ended, .cancelled:
            self.commit()
        default:
            break
        }
    }

    @objc private func previewPinched(_ recognizer: UIPinchGestureRecognizer) {
        guard let overlay = self.selectedOverlay else {
            return
        }
        switch recognizer.state {
        case .began:
            self.gestureStartScale = overlay.scale
        case .changed:
            let start = self.gestureStartScale
            let limit: (CGFloat, CGFloat) = overlay.kind == .arcText || overlay.kind == .text ? (0.015, 0.2) : (0.03, 1.5)
            self.updateSelected { $0.scale = max(limit.0, min(limit.1, start * recognizer.scale)) }
            self.refresh()
        case .ended, .cancelled:
            self.commit()
        default:
            break
        }
    }

    @objc private func previewRotated(_ recognizer: UIRotationGestureRecognizer) {
        guard let overlay = self.selectedOverlay, overlay.kind != .arcText else {
            return
        }
        switch recognizer.state {
        case .began:
            self.gestureStartRotation = overlay.rotation
        case .changed:
            let start = self.gestureStartRotation
            self.updateSelected { $0.rotation = start + recognizer.rotation }
            self.refresh()
        case .ended, .cancelled:
            self.commit()
        default:
            break
        }
    }

    @objc private func selectionColorPressed(_ sender: UIButton) {
        guard sender.tag < ayuRoundPalette.count else {
            return
        }
        let value = ayuRoundPalette[sender.tag]
        self.updateSelected { $0.color = value }
        self.commit()
    }

    @objc private func editSelectedPressed() {
        guard let overlay = self.selectedOverlay else {
            return
        }
        switch overlay.kind {
        case .text, .arcText:
            self.askText(initial: overlay.text ?? "") { [weak self] text in
                self?.updateSelected { $0.text = text }
                self?.commit()
            }
        case .image, .logo:
            self.updateSelected { $0.rotation = 0.0 }
            self.commit()
        }
    }

    @objc private func frontSelectedPressed() {
        guard let selectedId = self.selectedId, let index = self.design.overlays.firstIndex(where: { $0.id == selectedId }) else {
            return
        }
        let overlay = self.design.overlays.remove(at: index)
        self.design.overlays.append(overlay)
        self.commit()
    }

    @objc private func deleteSelectedPressed() {
        guard let selectedId = self.selectedId else {
            return
        }
        self.design.overlays.removeAll(where: { $0.id == selectedId })
        self.selectedId = nil
        self.commit()
    }

    @objc private func presetPressed(_ sender: AyuRoundChip) {
        guard let id = self.presetChips.first(where: { $0.1 === sender })?.0 else {
            return
        }
        self.design = ayuRoundPreset(id).apply(self.design)
        self.selectedId = nil
        self.commit(markCustom: false)
    }

    private func insertOverlay(_ overlay: AyuRoundOverlay) {
        self.design.overlays.append(overlay)
        self.selectedId = overlay.id
        self.commit()
    }

    @objc private func addPhotoPressed() {
        var configuration = PHPickerConfiguration()
        configuration.filter = .images
        configuration.selectionLimit = 0
        let picker = PHPickerViewController(configuration: configuration)
        picker.delegate = self
        self.present(picker, animated: true)
    }

    func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
        picker.dismiss(animated: true)
        for (index, result) in results.enumerated() {
            let provider = result.itemProvider
            guard provider.canLoadObject(ofClass: UIImage.self) else {
                continue
            }
            provider.loadObject(ofClass: UIImage.self) { [weak self] object, _ in
                guard let image = object as? UIImage, let file = AyuRoundDesignStore.shared.storeImage(image) else {
                    return
                }
                DispatchQueue.main.async {
                    let offset = CGFloat(index % 5) * 0.06
                    self?.insertOverlay(AyuRoundOverlay(kind: .image, imageFile: file, centerX: 0.5 + offset, centerY: 0.5 + offset, scale: 0.32))
                }
            }
        }
    }

    private func askText(initial: String, completion: @escaping (String) -> Void) {
        let alert = UIAlertController(title: self.s("Ayu.RoundDesign.TextTitle"), message: nil, preferredStyle: .alert)
        alert.addTextField { field in
            field.text = initial
            field.autocapitalizationType = .sentences
        }
        alert.addAction(UIAlertAction(title: self.s("Ayu.RoundDesign.Cancel"), style: .cancel))
        alert.addAction(UIAlertAction(title: "OK", style: .default, handler: { [weak alert] _ in
            let text = alert?.textFields?.first?.text?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            if !text.isEmpty {
                completion(text)
            }
        }))
        self.present(alert, animated: true)
    }

    @objc private func addTextPressed() {
        self.askText(initial: "") { [weak self] text in
            self?.insertOverlay(AyuRoundOverlay(kind: .text, text: text, centerX: 0.5, centerY: 0.88, scale: 0.06))
        }
    }

    @objc private func addArcTextPressed() {
        self.askText(initial: "") { [weak self] text in
            guard let self else {
                return
            }
            let taken = Set(self.design.overlays.filter { $0.kind == .arcText }.map { Int($0.arcAngle) })
            let angle: CGFloat = taken.contains(0) ? 180.0 : 0.0
            self.insertOverlay(AyuRoundOverlay(kind: .arcText, text: text, scale: 0.045, arcAngle: angle, arcInner: angle > 90.0 && angle < 270.0))
        }
    }

    @objc private func addLogoPressed() {
        self.insertOverlay(AyuRoundOverlay(kind: .logo, color: 0xffffffe6, centerX: 0.18, centerY: 0.82, scale: 0.24))
    }

    @objc private func ringPressed(_ sender: AyuRoundChip) {
        self.design.ring = AyuRoundRing(rawValue: sender.tag) ?? .none
        self.commit()
    }

    @objc private func backgroundPressed(_ sender: AyuRoundChip) {
        self.design.background = AyuRoundBackground(rawValue: sender.tag) ?? .blur
        if self.design.background == .color {
            self.design.backgroundColor = UIColor(ayuRGBA: self.design.ringColor).ayuRoundDarkened.ayuRGBA
        }
        self.commit()
    }

    @objc private func ringPalettePressed(_ sender: UIButton) {
        guard sender.tag < ayuRoundPalette.count else {
            return
        }
        self.design.ringColor = ayuRoundPalette[sender.tag]
        self.commit()
    }

    @objc private func ringWellChanged() {
        if let color = self.ringWell.selectedColor {
            self.design.ringColor = color.ayuRGBA
            self.commit()
        }
    }

    @objc private func backgroundPalettePressed(_ sender: UIButton) {
        guard sender.tag < ayuRoundPalette.count else {
            return
        }
        self.design.backgroundColor = ayuRoundPalette[sender.tag]
        self.commit()
    }

    @objc private func backgroundWellChanged() {
        if let color = self.backgroundWell.selectedColor {
            self.design.backgroundColor = color.ayuRGBA
            self.commit()
        }
    }

    @objc private func slidersChanged() {
        self.design.ringWidth = CGFloat(self.widthSlider.value)
        self.design.padding = CGFloat(self.paddingSlider.value)
        self.design.rotate = self.rotateSwitch.isOn
        self.commit()
    }

    private func setBusy(_ busy: Bool) {
        self.saveButton.isEnabled = !busy
        self.saveButton.setTitle(busy ? "" : self.s("Ayu.RoundStudio.Save"), for: .normal)
        if busy {
            self.spinner.startAnimating()
        } else {
            self.spinner.stopAnimating()
        }
    }

    private func showMessage(_ key: String) {
        let alert = UIAlertController(title: nil, message: self.s(key), preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default))
        self.present(alert, animated: true)
    }

    @objc private func savePressed() {
        guard let asset = self.asset else {
            return
        }
        self.saveWork?.perform()
        self.setBusy(true)
        let design = self.design
        let blurImage = self.preview.blurImage
        PHPhotoLibrary.requestAuthorization(for: .addOnly) { [weak self] status in
            DispatchQueue.main.async {
                guard let self else {
                    return
                }
                guard status == .authorized || status == .limited else {
                    self.setBusy(false)
                    self.showMessage("Ayu.RoundStudio.NoAccess")
                    return
                }
                self.export(asset: asset, design: design, blurImage: blurImage)
            }
        }
    }

    private func export(asset: AVAsset, design: AyuRoundDesign, blurImage: CGImage?) {
        guard let videoTrack = asset.tracks(withMediaType: .video).first else {
            self.setBusy(false)
            self.showMessage("Ayu.RoundStudio.Failed")
            return
        }
        let composition = AVMutableComposition()
        let range = CMTimeRange(start: .zero, duration: asset.duration)
        guard let compositionVideo = composition.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid), (try? compositionVideo.insertTimeRange(range, of: videoTrack, at: .zero)) != nil else {
            self.setBusy(false)
            self.showMessage("Ayu.RoundStudio.Failed")
            return
        }
        if let audioTrack = asset.tracks(withMediaType: .audio).first, let compositionAudio = composition.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) {
            let _ = try? compositionAudio.insertTimeRange(range, of: audioTrack, at: .zero)
        }

        let renderSide: CGFloat = 1080.0
        let natural = videoTrack.naturalSize.applying(videoTrack.preferredTransform)
        let naturalSize = CGSize(width: abs(natural.width), height: abs(natural.height))
        let scale = renderSide / max(1.0, min(naturalSize.width, naturalSize.height))

        let instruction = AVMutableVideoCompositionInstruction()
        instruction.timeRange = range
        let layerInstruction = AVMutableVideoCompositionLayerInstruction(assetTrack: compositionVideo)
        var transform = videoTrack.preferredTransform.concatenating(CGAffineTransform(scaleX: scale, y: scale))
        transform = transform.concatenating(CGAffineTransform(translationX: (renderSide - naturalSize.width * scale) / 2.0, y: (renderSide - naturalSize.height * scale) / 2.0))
        layerInstruction.setTransform(transform, at: .zero)
        instruction.layerInstructions = [layerInstruction]

        let videoComposition = AVMutableVideoComposition()
        videoComposition.renderSize = CGSize(width: renderSide, height: renderSide)
        let frameRate = videoTrack.nominalFrameRate > 0 ? videoTrack.nominalFrameRate : 30.0
        videoComposition.frameDuration = CMTime(value: 1, timescale: CMTimeScale(max(24.0, min(60.0, frameRate.rounded()))))
        videoComposition.instructions = [instruction]

        let videoLayer = CALayer()
        let built = ayuRoundBuildLayers(design: design, size: renderSide, blurImage: blurImage, contentLayer: videoLayer, beginTime: AVCoreAnimationBeginTimeAtZero, selectedId: nil)
        built.root.isGeometryFlipped = true
        videoComposition.animationTool = AVVideoCompositionCoreAnimationTool(postProcessingAsVideoLayer: videoLayer, in: built.root)

        let outputURL = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("ayu-round-\(UUID().uuidString).mp4")
        guard let session = AVAssetExportSession(asset: composition, presetName: AVAssetExportPresetHighestQuality) else {
            self.setBusy(false)
            self.showMessage("Ayu.RoundStudio.Failed")
            return
        }
        session.outputURL = outputURL
        session.outputFileType = .mp4
        session.videoComposition = videoComposition
        session.shouldOptimizeForNetworkUse = true
        self.exportSession = session
        session.exportAsynchronously { [weak self] in
            DispatchQueue.main.async {
                guard let self else {
                    return
                }
                self.exportSession = nil
                guard session.status == .completed else {
                    self.setBusy(false)
                    if session.status != .cancelled {
                        self.showMessage("Ayu.RoundStudio.Failed")
                    }
                    return
                }
                PHPhotoLibrary.shared().performChanges({
                    let _ = PHAssetChangeRequest.creationRequestForAssetFromVideo(atFileURL: outputURL)
                }, completionHandler: { success, _ in
                    DispatchQueue.main.async {
                        try? FileManager.default.removeItem(at: outputURL)
                        self.setBusy(false)
                        self.showMessage(success ? "Ayu.RoundStudio.Saved" : "Ayu.RoundStudio.Failed")
                    }
                })
            }
        }
    }
}

public func ayuGramPresentRoundStudio(context: AccountContext, videoPath: String) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let sourceURL = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("ayu-round-src-\(UUID().uuidString).mp4")
    let videoURL: URL
    if (try? FileManager.default.copyItem(at: URL(fileURLWithPath: videoPath), to: sourceURL)) != nil {
        videoURL = sourceURL
    } else {
        videoURL = URL(fileURLWithPath: videoPath)
    }
    let controller = AyuRoundDesignViewController(mode: .video(videoURL), locale: presentationData.strings.baseLanguageCode, theme: presentationData.theme)
    context.sharedContext.mainWindow?.presentNative(controller)
}

public func ayuGramPresentRoundDesign(context: AccountContext) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let controller = AyuRoundDesignViewController(mode: .settings, locale: presentationData.strings.baseLanguageCode, theme: presentationData.theme)
    context.sharedContext.mainWindow?.presentNative(controller)
}
