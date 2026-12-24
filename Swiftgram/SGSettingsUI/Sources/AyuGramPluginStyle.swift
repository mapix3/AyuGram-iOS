import Foundation
import UIKit
import ImageIO
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData

struct AyuGramPluginPalette {
    private(set) var text: UIColor
    private(set) var secondary: UIColor
    let placeholder: UIColor
    private(set) var accent: UIColor
    let onAccent: UIColor
    private(set) var destructive: UIColor
    private(set) var separator: UIColor
    let block: UIColor
    let grouped: UIColor
    let dialog: UIColor
    let field: UIColor
    let isDark: Bool

    init(theme: PresentationTheme) {
        self.text = theme.list.itemPrimaryTextColor
        self.secondary = theme.list.itemSecondaryTextColor
        self.placeholder = theme.list.itemPlaceholderTextColor
        self.accent = theme.list.itemAccentColor
        self.onAccent = theme.list.itemCheckColors.foregroundColor
        self.destructive = theme.list.itemDestructiveColor
        self.separator = theme.list.itemBlocksSeparatorColor
        self.block = theme.list.itemBlocksBackgroundColor
        self.grouped = theme.list.blocksBackgroundColor
        self.dialog = theme.actionSheet.opaqueItemBackgroundColor
        self.field = theme.list.itemPrimaryTextColor.withAlphaComponent(0.07)
        self.isDark = theme.overallDarkAppearance
    }

    func tinted(_ colors: AyuGramPluginRowColors) -> AyuGramPluginPalette {
        var result = self
        result.text = colors.text
        result.secondary = colors.secondary
        result.accent = colors.accent
        result.destructive = colors.destructive
        result.separator = colors.separator
        return result
    }

    static func color(_ value: Any?) -> UIColor? {
        guard let number = value as? NSNumber else {
            return nil
        }
        return UIColor(argb: UInt32(truncatingIfNeeded: number.int64Value))
    }
}

extension AyuGramPluginNode {
    func color(_ name: String) -> UIColor? {
        return AyuGramPluginPalette.color(self.props[name])
    }
}

struct AyuGramPluginTextStyle {
    static let click = NSAttributedString.Key("AyuGramPluginClick")
    static let emoji = NSAttributedString.Key("AyuGramPluginEmoji")

    var size: CGFloat
    var weight: UIFont.Weight
    var color: UIColor
    var gravity: Int

    static func weight(_ name: String) -> UIFont.Weight {
        switch name {
        case "bold":
            return .bold
        case "medium":
            return .semibold
        default:
            return .regular
        }
    }

    static func font(_ size: CGFloat, _ weight: UIFont.Weight, italic: Bool, family: String) -> UIFont {
        var font = UIFont.systemFont(ofSize: size, weight: weight)
        if family == "mono" {
            font = UIFont.monospacedSystemFont(ofSize: size, weight: weight)
        } else if family == "serif", let descriptor = font.fontDescriptor.withDesign(.serif) {
            font = UIFont(descriptor: descriptor, size: size)
        }
        if italic, let descriptor = font.fontDescriptor.withSymbolicTraits(font.fontDescriptor.symbolicTraits.union(.traitItalic)) {
            font = UIFont(descriptor: descriptor, size: size)
        }
        return font
    }

    static func alignment(_ gravity: Int) -> NSTextAlignment {
        switch AyuGramPluginGravity.horizontal(gravity) {
        case 1:
            return .center
        case 5:
            return .right
        case 3:
            return .left
        default:
            return .natural
        }
    }

    func resolved(_ node: AyuGramPluginNode) -> AyuGramPluginTextStyle {
        var style = self
        style.size = min(200.0, max(1.0, node.number("textSize") ?? self.size))
        style.color = node.color("textColor") ?? self.color
        if let gravity = node.integer("gravity"), gravity != 0 {
            style.gravity = gravity
        }
        if let font = node.props["font"] as? [String: Any] {
            style.weight = AyuGramPluginTextStyle.weight(font["weight"] as? String ?? "")
        }
        return style
    }

    func font(_ node: AyuGramPluginNode) -> UIFont {
        let value = node.props["font"] as? [String: Any] ?? [:]
        return AyuGramPluginTextStyle.font(self.size, self.weight, italic: (value["italic"] as? NSNumber)?.boolValue ?? false, family: value["family"] as? String ?? "")
    }

    func attributed(_ node: AyuGramPluginNode, palette: AyuGramPluginPalette) -> NSAttributedString {
        let isCaps = node.flag("caps")
        let text = node.text("text") ?? ""
        return self.attributed(isCaps ? text.uppercased() : text, spans: isCaps ? [] : node.props["spans"] as? [[String: Any]] ?? [], node: node, palette: palette)
    }

    func attributed(_ text: String, spans: [[String: Any]], node: AyuGramPluginNode?, palette: AyuGramPluginPalette) -> NSAttributedString {
        let font = node?.props["font"] as? [String: Any] ?? [:]
        let isItalic = (font["italic"] as? NSNumber)?.boolValue ?? false
        let family = font["family"] as? String ?? ""
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = AyuGramPluginTextStyle.alignment(self.gravity)
        let marks = node?.integer("marks") ?? 0
        let weight = marks & 32 != 0 ? .bold : self.weight
        let base = AyuGramPluginTextStyle.font(self.size, weight, italic: isItalic, family: family)
        let scale = max(0.1, min(10.0, node?.number("lineScale") ?? 1.0))
        paragraph.lineSpacing = max(0.0, min(400.0, (node?.number("lineSpacing") ?? 0.0) + base.lineHeight * max(0.0, scale - 1.0)))
        if scale < 1.0 {
            paragraph.lineHeightMultiple = scale
        }
        var attributes: [NSAttributedString.Key: Any] = [.font: base, .foregroundColor: self.color, .paragraphStyle: paragraph]
        if let spacing = node?.number("letterSpacing"), spacing != 0.0 {
            attributes[.kern] = max(-1.0, min(4.0, spacing)) * self.size
        }
        if marks & 8 != 0 {
            attributes[.underlineStyle] = NSUnderlineStyle.single.rawValue
        }
        if marks & 16 != 0 {
            attributes[.strikethroughStyle] = NSUnderlineStyle.single.rawValue
        }
        let result = NSMutableAttributedString(string: text, attributes: attributes)
        guard !spans.isEmpty else {
            return result
        }
        struct Run {
            var isBold = false
            var isItalic = false
            var isMono = false
            var size: CGFloat = 0.0
        }
        let length = result.length
        var bounds = Set<Int>([0, length])
        var ranges: [(Range<Int>, [String: Any])] = []
        for span in spans.prefix(2000) {
            let start = max(0, min(length, (span["start"] as? NSNumber)?.intValue ?? 0))
            let end = max(start, min(length, (span["end"] as? NSNumber)?.intValue ?? 0))
            guard end > start else {
                continue
            }
            ranges.append((start ..< end, span))
            bounds.insert(start)
            bounds.insert(end)
            let range = NSRange(location: start, length: end - start)
            let flag: (String) -> Bool = { (span[$0] as? NSNumber)?.boolValue ?? false }
            if let shift = span["shift"] as? NSNumber {
                result.addAttribute(.baselineOffset, value: max(-4.0, min(4.0, CGFloat(shift.doubleValue))) * base.ascender, range: range)
            }
            if let identifier = span["click"] as? NSNumber {
                result.addAttribute(AyuGramPluginTextStyle.click, value: identifier, range: range)
                result.addAttribute(.foregroundColor, value: node?.color("linkColor") ?? palette.accent, range: range)
            }
            if let color = AyuGramPluginPalette.color(span["color"]) {
                result.addAttribute(.foregroundColor, value: color, range: range)
            }
            if let color = AyuGramPluginPalette.color(span["background"]) {
                result.addAttribute(.backgroundColor, value: color, range: range)
            }
            if flag("underline") {
                result.addAttribute(.underlineStyle, value: NSUnderlineStyle.single.rawValue, range: range)
            }
            if flag("strike") {
                result.addAttribute(.strikethroughStyle, value: NSUnderlineStyle.single.rawValue, range: range)
            }
        }
        let styled = ranges.filter { $0.1["bold"] != nil || $0.1["italic"] != nil || $0.1["mono"] != nil || $0.1["scale"] != nil || $0.1["size"] != nil }
        defer {
            for (range, span) in ranges.prefix(300) {
                if let image = span["image"] as? [String: Any] {
                    self.insert(image, span, range, into: result)
                }
            }
        }
        guard !styled.isEmpty else {
            return result
        }
        let points = bounds.sorted()
        for (start, end) in zip(points, points.dropFirst()) {
            var run = Run(isBold: false, isItalic: isItalic, isMono: family == "mono", size: self.size)
            var isTouched = false
            for (range, span) in styled where range.lowerBound <= start && range.upperBound >= end {
                isTouched = true
                let flag: (String) -> Bool = { (span[$0] as? NSNumber)?.boolValue ?? false }
                run.isBold = run.isBold || flag("bold")
                run.isItalic = run.isItalic || flag("italic")
                run.isMono = run.isMono || flag("mono")
                if let scale = span["scale"] as? NSNumber {
                    run.size *= CGFloat(scale.doubleValue)
                }
                if let size = span["size"] as? NSNumber {
                    run.size = CGFloat(size.doubleValue)
                }
            }
            if isTouched {
                result.addAttribute(.font, value: AyuGramPluginTextStyle.font(max(1.0, min(200.0, run.size)), run.isBold ? .bold : weight, italic: run.isItalic, family: run.isMono ? "mono" : family), range: NSRange(location: start, length: end - start))
            }
        }
        return result
    }

    private func insert(_ value: [String: Any], _ span: [String: Any], _ range: Range<Int>, into text: NSMutableAttributedString) {
        let current = text.attributes(at: range.lowerBound, effectiveRange: nil)
        let font = current[.font] as? UIFont ?? UIFont.systemFont(ofSize: self.size)
        let color = current[.foregroundColor] as? UIColor ?? self.color
        let side = (span["side"] as? [Any] ?? []).compactMap { ($0 as? NSNumber).map { CGFloat($0.doubleValue) } }
        let picture = AyuGramPluginPictures.instant(value, size: side.count == 2 ? max(4.0, side[1] * 0.8) : font.pointSize)
        guard picture != nil || side.count == 2 else {
            return
        }
        var size = picture?.image.size ?? CGSize()
        if side.count == 2 {
            size = CGSize(width: max(0.0, min(2000.0, side[0])), height: max(0.0, min(2000.0, side[1])))
        }
        let attachment = NSTextAttachment()
        attachment.image = picture?.colored(color, fitting: side.count == 2 ? size : nil)
        let y: CGFloat
        switch (span["align"] as? NSNumber)?.intValue ?? 0 {
        case 1:
            y = 0.0
        case 2:
            y = (font.ascender + font.descender - size.height) / 2.0
        default:
            y = font.descender
        }
        attachment.bounds = CGRect(x: 0.0, y: y - ((span["down"] as? NSNumber).map { CGFloat($0.doubleValue) } ?? 0.0), width: size.width, height: size.height)
        text.addAttribute(.attachment, value: attachment, range: NSRange(location: range.lowerBound, length: 1))
        text.mutableString.replaceCharacters(in: NSRange(location: range.lowerBound, length: 1), with: "\u{fffc}")
        if let id = (value["media"] as? [String: Any])?.number("emoji") {
            text.addAttribute(AyuGramPluginTextStyle.emoji, value: NSNumber(value: id), range: NSRange(location: range.lowerBound, length: 1))
        }
        if range.count > 1 {
            text.mutableString.replaceCharacters(in: NSRange(location: range.lowerBound + 1, length: range.count - 1), with: String(repeating: "\u{200b}", count: range.count - 1))
        }
    }
}

final class AyuGramPluginBackdrop: UIView {
    private let gradient = CAGradientLayer()
    private let mask0 = CAShapeLayer()
    private let shape = CAShapeLayer()
    private(set) var value: [String: Any]?

    init() {
        super.init(frame: CGRect())
        self.isUserInteractionEnabled = false
        self.gradient.mask = self.mask0
        self.layer.addSublayer(self.gradient)
        self.layer.addSublayer(self.shape)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private static let directions: [String: (CGPoint, CGPoint)] = [
        "TOP_BOTTOM": (CGPoint(x: 0.5, y: 0.0), CGPoint(x: 0.5, y: 1.0)),
        "TR_BL": (CGPoint(x: 1.0, y: 0.0), CGPoint(x: 0.0, y: 1.0)),
        "RIGHT_LEFT": (CGPoint(x: 1.0, y: 0.5), CGPoint(x: 0.0, y: 0.5)),
        "BR_TL": (CGPoint(x: 1.0, y: 1.0), CGPoint(x: 0.0, y: 0.0)),
        "BOTTOM_TOP": (CGPoint(x: 0.5, y: 1.0), CGPoint(x: 0.5, y: 0.0)),
        "BL_TR": (CGPoint(x: 0.0, y: 1.0), CGPoint(x: 1.0, y: 0.0)),
        "LEFT_RIGHT": (CGPoint(x: 0.0, y: 0.5), CGPoint(x: 1.0, y: 0.5)),
        "TL_BR": (CGPoint(x: 0.0, y: 0.0), CGPoint(x: 1.0, y: 1.0))
    ]

    private func number(_ name: String) -> CGFloat {
        return (self.value?[name] as? NSNumber).map { CGFloat($0.doubleValue) } ?? 0.0
    }

    func apply(_ value: [String: Any]) {
        self.value = value
        let colors = (value["colors"] as? [Any] ?? []).compactMap { AyuGramPluginPalette.color($0)?.cgColor }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.gradient.isHidden = colors.count < 2
        self.gradient.colors = colors
        let direction = AyuGramPluginBackdrop.directions[value["direction"] as? String ?? ""] ?? (CGPoint(x: 0.5, y: 0.0), CGPoint(x: 0.5, y: 1.0))
        self.gradient.startPoint = direction.0
        self.gradient.endPoint = direction.1
        self.shape.fillColor = colors.count < 2 ? AyuGramPluginPalette.color(value["color"])?.cgColor : UIColor.clear.cgColor
        if let stroke = value["stroke"] as? [Any], stroke.count == 2, let width = stroke[0] as? NSNumber {
            self.shape.lineWidth = CGFloat(width.doubleValue)
            self.shape.strokeColor = AyuGramPluginPalette.color(stroke[1])?.cgColor
        } else {
            self.shape.lineWidth = 0.0
            self.shape.strokeColor = nil
        }
        CATransaction.commit()
        self.setNeedsLayout()
    }

    func path(in bounds: CGRect) -> UIBezierPath {
        if (self.value?["oval"] as? NSNumber)?.boolValue == true {
            return UIBezierPath(ovalIn: bounds)
        }
        let limit = min(bounds.width, bounds.height) / 2.0
        if let radii = self.value?["radii"] as? [Any], radii.count == 8 {
            let corner: (Int) -> CGFloat = { max(0.0, min(limit, (radii[$0 * 2] as? NSNumber).map { CGFloat($0.doubleValue) } ?? 0.0)) }
            let (topLeft, topRight, bottomRight, bottomLeft) = (corner(0), corner(1), corner(2), corner(3))
            let path = UIBezierPath()
            path.move(to: CGPoint(x: bounds.minX + topLeft, y: bounds.minY))
            path.addLine(to: CGPoint(x: bounds.maxX - topRight, y: bounds.minY))
            path.addArc(withCenter: CGPoint(x: bounds.maxX - topRight, y: bounds.minY + topRight), radius: topRight, startAngle: -.pi / 2.0, endAngle: 0.0, clockwise: true)
            path.addLine(to: CGPoint(x: bounds.maxX, y: bounds.maxY - bottomRight))
            path.addArc(withCenter: CGPoint(x: bounds.maxX - bottomRight, y: bounds.maxY - bottomRight), radius: bottomRight, startAngle: 0.0, endAngle: .pi / 2.0, clockwise: true)
            path.addLine(to: CGPoint(x: bounds.minX + bottomLeft, y: bounds.maxY))
            path.addArc(withCenter: CGPoint(x: bounds.minX + bottomLeft, y: bounds.maxY - bottomLeft), radius: bottomLeft, startAngle: .pi / 2.0, endAngle: .pi, clockwise: true)
            path.addLine(to: CGPoint(x: bounds.minX, y: bounds.minY + topLeft))
            path.addArc(withCenter: CGPoint(x: bounds.minX + topLeft, y: bounds.minY + topLeft), radius: topLeft, startAngle: .pi, endAngle: .pi * 1.5, clockwise: true)
            path.close()
            return path
        }
        let radius = max(0.0, min(limit, self.number("radius")))
        return radius > 0.0 ? UIBezierPath(roundedRect: bounds, cornerRadius: radius) : UIBezierPath(rect: bounds)
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.gradient.frame = self.bounds
        self.mask0.frame = self.bounds
        self.shape.frame = self.bounds
        self.mask0.path = self.path(in: self.bounds).cgPath
        let inset = self.shape.lineWidth / 2.0
        self.shape.path = self.path(in: self.bounds.insetBy(dx: min(inset, self.bounds.width / 2.0), dy: min(inset, self.bounds.height / 2.0))).cgPath
        CATransaction.commit()
    }
}

struct AyuGramPluginPicture {
    let image: UIImage
    let isSymbol: Bool
    let sticker: AyuGramPluginSticker?
    var tint: UIColor?
    var fade: CGFloat = 1.0

    init(image: UIImage, isSymbol: Bool, sticker: AyuGramPluginSticker? = nil, source: [String: Any] = [:]) {
        self.image = image
        self.isSymbol = isSymbol
        self.sticker = sticker
        self.tint = AyuGramPluginPalette.color(source["tint"])
        self.fade = max(0.0, min(1.0, (source["fade"] as? NSNumber).map { CGFloat($0.doubleValue) } ?? 1.0))
    }

    var size: CGSize {
        return self.sticker?.size ?? self.image.size
    }

    static func clear(_ view: UIImageView) {
        view.image = nil
        for child in view.subviews where child is AyuGramPluginStickerView {
            child.removeFromSuperview()
        }
    }

    func show(in view: UIImageView, tint: UIColor?, fallback: UIColor) {
        let tint = tint ?? self.tint
        if let sticker = self.sticker {
            let color = tint ?? fallback
            let shown = view.subviews.compactMap { $0 as? AyuGramPluginStickerView }.first
            if let shown, shown.sticker.id == sticker.id {
                shown.color = color
            } else {
                AyuGramPluginPicture.clear(view)
                let fresh = AyuGramPluginStickerView(sticker: sticker, color: color)
                fresh.frame = view.bounds
                fresh.autoresizingMask = [.flexibleWidth, .flexibleHeight]
                view.addSubview(fresh)
            }
            view.alpha = self.fade
            return
        }
        AyuGramPluginPicture.clear(view)
        view.image = self.image.withRenderingMode(self.isSymbol || tint != nil ? .alwaysTemplate : .alwaysOriginal)
        view.tintColor = tint ?? fallback
        view.alpha = self.fade
    }

    func colored(_ color: UIColor, fitting size: CGSize?, isResized: Bool = false) -> UIImage {
        let tint = self.tint ?? (self.isSymbol ? color : nil)
        let image = tint.map { self.image.withTintColor($0, renderingMode: .alwaysOriginal) } ?? self.image
        guard self.fade < 1.0 || self.isSymbol || isResized, image.size.width > 0.0, image.size.height > 0.0 else {
            return image
        }
        let target = size ?? image.size
        guard target.width > 0.0, target.height > 0.0 else {
            return image
        }
        let scale = min(target.width / image.size.width, target.height / image.size.height)
        let fitted = CGSize(width: image.size.width * scale, height: image.size.height * scale)
        return UIGraphicsImageRenderer(size: target).image(actions: { _ in
            image.draw(in: CGRect(x: (target.width - fitted.width) / 2.0, y: (target.height - fitted.height) / 2.0, width: fitted.width, height: fitted.height), blendMode: .normal, alpha: self.fade)
        })
    }
}

enum AyuGramPluginPictures {
    private static let cache: NSCache<NSString, UIImage> = {
        let cache = NSCache<NSString, UIImage>()
        cache.countLimit = 120
        return cache
    }()
    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 20.0
        configuration.timeoutIntervalForResource = 60.0
        return URLSession(configuration: configuration)
    }()
    private static let limit = 16 * 1024 * 1024

    static func symbol(_ name: String, size: CGFloat, weight: UIImage.SymbolWeight = .regular) -> UIImage? {
        let configuration = UIImage.SymbolConfiguration(pointSize: size, weight: weight)
        return UIImage(systemName: AyuGramPluginIcons.symbol(for: name), withConfiguration: configuration) ?? UIImage(systemName: "puzzlepiece.extension", withConfiguration: configuration)
    }

    private static func decode(_ data: Data) -> UIImage? {
        let options: [CFString: Any] = [kCGImageSourceShouldCache: false]
        guard data.count <= AyuGramPluginPictures.limit, let source = CGImageSourceCreateWithData(data as CFData, options as CFDictionary) else {
            return nil
        }
        let thumbnail: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceShouldCacheImmediately: true, kCGImageSourceThumbnailMaxPixelSize: 2048]
        guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, thumbnail as CFDictionary) else {
            return nil
        }
        return UIImage(cgImage: image, scale: 3.0, orientation: .up)
    }

    private static func decode(path: String) -> UIImage? {
        let url = URL(fileURLWithPath: path)
        guard let size = (try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize, size <= AyuGramPluginPictures.limit, let data = try? Data(contentsOf: url) else {
            return nil
        }
        return AyuGramPluginPictures.decode(data)
    }

    static func size(_ value: [String: Any]) -> CGSize? {
        guard let width = value["w"] as? NSNumber, let height = value["h"] as? NSNumber, width.doubleValue > 0.0, height.doubleValue > 0.0 else {
            return nil
        }
        return CGSize(width: min(10000.0, width.doubleValue), height: min(10000.0, height.doubleValue))
    }

    static func instant(_ value: [String: Any], size: CGFloat) -> AyuGramPluginPicture? {
        let image: UIImage?
        if let name = value["icon"] as? String {
            return name.isEmpty ? nil : AyuGramPluginPictures.symbol(name, size: size).map { AyuGramPluginPicture(image: $0, isSymbol: true, source: value) }
        } else if let shot = value["bitmap"] as? AyuGramPluginShot {
            image = shot.image()
        } else if let sketch = value["sketch"] as? AyuGramPluginSketch {
            image = AyuGramPluginPictures.size(value).flatMap { sketch.image($0) }
        } else if let text = value["data"] as? String, text.utf8.count <= 700_000 {
            image = Data(base64Encoded: text).flatMap { AyuGramPluginPictures.decode($0) }
        } else if let path = value["file"] as? String, AyuGramPythonHost.Configuration.shares(path) {
            image = AyuGramPluginPictures.decode(path: path)
        } else if let text = value["url"] as? String {
            image = AyuGramPluginPictures.cache.object(forKey: text as NSString)
        } else {
            image = nil
        }
        return image.map { AyuGramPluginPicture(image: $0, isSymbol: false, source: value) }
    }

    static func load(_ value: [String: Any], runtime: AyuGramPythonRuntime?, size: CGFloat, movesStickers: Bool = false, completion: @escaping (AyuGramPluginPicture?) -> Void) {
        let finish: (UIImage?) -> Void = { image in
            DispatchQueue.main.async {
                completion(image.map { AyuGramPluginPicture(image: $0, isSymbol: false, source: value) })
            }
        }
        if value["icon"] is String {
            completion(AyuGramPluginPictures.instant(value, size: size))
        } else if let shot = value["bitmap"] as? AyuGramPluginShot {
            if shot.width * shot.height <= 512 * 512 {
                completion(AyuGramPluginPictures.instant(value, size: size))
            } else {
                DispatchQueue.global(qos: .userInteractive).async {
                    finish(shot.image())
                }
            }
        } else if let sketch = value["sketch"] as? AyuGramPluginSketch {
            guard let area = AyuGramPluginPictures.size(value) else {
                completion(nil)
                return
            }
            DispatchQueue.global(qos: .userInteractive).async {
                finish(sketch.image(area))
            }
        } else if let text = value["data"] as? String {
            DispatchQueue.global(qos: .userInitiated).async {
                finish(Data(base64Encoded: text).flatMap { AyuGramPluginPictures.decode($0) })
            }
        } else if let path = value["file"] as? String {
            guard AyuGramPythonHost.Configuration.shares(path) else {
                runtime?.log("warn", "The image is outside of the plugin folders: " + path)
                completion(nil)
                return
            }
            DispatchQueue.global(qos: .userInitiated).async {
                finish(AyuGramPluginPictures.decode(path: path))
            }
        } else if let text = value["url"] as? String {
            if let image = AyuGramPluginPictures.cache.object(forKey: text as NSString) {
                completion(AyuGramPluginPicture(image: image, isSymbol: false, source: value))
                return
            }
            guard let runtime, runtime.has("network.client"), let url = URL(string: text), ["http", "https"].contains(url.scheme?.lowercased() ?? "") else {
                completion(nil)
                return
            }
            AyuGramPluginPictures.session.dataTask(with: url, completionHandler: { data, _, _ in
                let image = data.flatMap { AyuGramPluginPictures.decode($0) }
                if let image {
                    AyuGramPluginPictures.cache.setObject(image, forKey: text as NSString)
                }
                finish(image)
            }).resume()
        } else if let source = value["media"] as? [String: Any], let context = runtime?.manager?.context, let id = source.number("emoji") {
            completion(movesStickers ? AyuGramPluginPicture(image: UIImage(), isSymbol: false, sticker: AyuGramPluginSticker(context: context, id: id, file: nil), source: value) : nil)
        } else if let source = value["media"] as? [String: Any], let runtime, runtime.has("messages.read"), let context = runtime.manager?.context {
            let _ = (context.account.postbox.transaction { transaction -> AyuGramPluginDownload? in
                return AyuGramPluginDownload.find(context: context, transaction: transaction, source: source, isPreview: true)
            }
            |> deliverOnMainQueue).startStandalone(next: { download in
                if movesStickers, let file = download?.sticker {
                    completion(AyuGramPluginPicture(image: UIImage(), isSymbol: false, sticker: AyuGramPluginSticker(context: context, id: file.fileId.id, file: file), source: value))
                    return
                }
                guard let download else {
                    completion(nil)
                    return
                }
                let _ = (download.fetch(context: context)
                |> take(1)
                |> deliverOn(Queue.concurrentDefaultQueue())).startStandalone(next: { path in
                    finish(path.flatMap { AyuGramPluginPictures.decode(path: $0) })
                })
            })
        } else {
            completion(nil)
        }
    }
}
