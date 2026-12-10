import Foundation
import UIKit
import AsyncDisplayKit
import Display
import TelegramPresentationData
import SGSimpleSettings
import SGStrings
import AyuGramEffects

private func ayuPaletteHex(_ color: UIColor) -> String {
    var r: CGFloat = 0.0
    var g: CGFloat = 0.0
    var b: CGFloat = 0.0
    var a: CGFloat = 0.0
    _ = color.getRed(&r, green: &g, blue: &b, alpha: &a)
    let value = (Int(round(max(0.0, min(1.0, r)) * 255.0)) << 16) | (Int(round(max(0.0, min(1.0, g)) * 255.0)) << 8) | Int(round(max(0.0, min(1.0, b)) * 255.0))
    return String(format: "%06X", value)
}

private func ayuPaletteColor(_ hex: String) -> UIColor {
    return UIColor(rgb: UInt32(hex, radix: 16) ?? 0xFFFFFF)
}

private func ayuPaletteMix(_ a: UIColor, _ b: UIColor, _ t: CGFloat) -> UIColor {
    var r0: CGFloat = 0.0, g0: CGFloat = 0.0, b0: CGFloat = 0.0, a0: CGFloat = 0.0
    var r1: CGFloat = 0.0, g1: CGFloat = 0.0, b1: CGFloat = 0.0, a1: CGFloat = 0.0
    _ = a.getRed(&r0, green: &g0, blue: &b0, alpha: &a0)
    _ = b.getRed(&r1, green: &g1, blue: &b1, alpha: &a1)
    return UIColor(red: r0 + (r1 - r0) * t, green: g0 + (g1 - g0) * t, blue: b0 + (b1 - b0) * t, alpha: 1.0)
}

private final class AyuRingPreviewView: UIView {
    private let gradient = CAGradientLayer()
    private let ringMask = CAShapeLayer()

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        self.gradient.type = .conic
        self.gradient.startPoint = CGPoint(x: 0.5, y: 0.5)
        self.gradient.endPoint = CGPoint(x: 0.5, y: 0.0)
        self.ringMask.fillColor = nil
        self.ringMask.strokeColor = UIColor.black.cgColor
        self.gradient.mask = self.ringMask
        self.layer.addSublayer(self.gradient)
        let spin = CABasicAnimation(keyPath: "transform.rotation.z")
        spin.fromValue = 0.0 as NSNumber
        spin.toValue = (Double.pi * 2.0) as NSNumber
        spin.duration = 4.0
        spin.repeatCount = .infinity
        spin.isRemovedOnCompletion = false
        self.gradient.add(spin, forKey: "spin")
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let bounds = self.bounds
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.gradient.bounds = bounds
        self.gradient.position = CGPoint(x: bounds.midX, y: bounds.midY)
        self.ringMask.frame = bounds
        let width = max(3.0, bounds.width * 0.09)
        self.ringMask.lineWidth = width
        self.ringMask.path = UIBezierPath(ovalIn: bounds.insetBy(dx: width / 2.0, dy: width / 2.0)).cgPath
        CATransaction.commit()
    }

    func update(colors: [UIColor], locations: [NSNumber]?, opacity: Double) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.gradient.colors = colors.map { $0.cgColor }
        self.gradient.locations = locations
        self.gradient.opacity = Float(opacity)
        CATransaction.commit()
    }
}

private final class AyuRingPaletteView: UIView, UIGestureRecognizerDelegate {
    private static let hues: [UIColor] = (0 ..< 12).map { UIColor(hue: CGFloat($0) / 12.0, saturation: 0.82, brightness: 1.0, alpha: 1.0) }
    private static let neutrals: [String] = ["FFFFFF", "D1D1D6", "8E8E93", "48484A", "000000", "F3DFB6", "8B5A2B"]
    private static let maxStops = 6

    private let theme: PresentationTheme
    private let locale: String
    private let accent: UIColor
    private let commit: (AyuGramEffectsSettings.RingColor, [String], [Double], Double) -> Void
    var dismiss: (() -> Void)?

    private var style: AyuGramEffectsSettings.RingColor
    private var colors: [String]
    private var stops: [Double]
    private var opacity: Double
    private var selected = 0

    private let dim = UIView()
    private let card = UIVisualEffectView(effect: UIBlurEffect(style: .systemThickMaterial))
    private let titleLabel = UILabel()
    private let presetsScroll = UIScrollView()
    private var presetViews: [(AyuGramEffectsSettings.RingColor, UIButton, CAGradientLayer)] = []
    private let wheel = UIView()
    private var swatches: [(UIButton, String)] = []
    private let swatchMarker = CAShapeLayer()
    private let preview = AyuRingPreviewView()
    private let opacityTrack = UIView()
    private let opacityFill = CAGradientLayer()
    private let opacityChecker = CALayer()
    private let opacityThumb = UIView()
    private let bar = UIView()
    private let barGradient = CAGradientLayer()
    private var pins: [UIView] = []
    private let addButton = UIButton(type: .system)
    private var cardLayoutWidth: CGFloat = 0.0
    private var removingPin: Int?
    private var pendingCommit = false

    init(theme: PresentationTheme, locale: String, accent: UIColor, settings: AyuGramEffectsSettings, commit: @escaping (AyuGramEffectsSettings.RingColor, [String], [Double], Double) -> Void) {
        self.theme = theme
        self.locale = locale
        self.accent = accent
        self.commit = commit
        self.style = settings.avatarRingColor
        self.colors = settings.avatarRingCustomColors
        self.stops = settings.avatarRingCustomStops
        self.opacity = settings.avatarRingOpacity
        super.init(frame: .zero)

        self.dim.backgroundColor = UIColor(white: 0.0, alpha: 0.35)
        self.dim.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.dimTapped)))
        self.addSubview(self.dim)

        self.card.layer.cornerRadius = 28.0
        self.card.layer.cornerCurve = .continuous
        self.card.clipsToBounds = true
        self.card.contentView.backgroundColor = theme.list.itemBlocksBackgroundColor.withAlphaComponent(0.55)
        self.addSubview(self.card)
        let content = self.card.contentView

        self.titleLabel.text = i18n("Ayu.Effects.RingColor", locale)
        self.titleLabel.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
        self.titleLabel.textColor = theme.list.itemPrimaryTextColor
        content.addSubview(self.titleLabel)

        self.presetsScroll.showsHorizontalScrollIndicator = false
        self.presetsScroll.alwaysBounceHorizontal = true
        content.addSubview(self.presetsScroll)
        for preset in AyuGramEffectsSettings.RingColor.allCases {
            let button = UIButton(type: .custom)
            let gradient = CAGradientLayer()
            gradient.type = .conic
            gradient.startPoint = CGPoint(x: 0.5, y: 0.5)
            gradient.endPoint = CGPoint(x: 0.5, y: 0.0)
            gradient.cornerRadius = 15.0
            gradient.masksToBounds = true
            button.layer.addSublayer(gradient)
            button.layer.cornerRadius = 19.0
            button.layer.borderWidth = 0.0
            button.accessibilityLabel = i18n(AyuRingPaletteView.presetKey(preset), locale)
            button.addTarget(self, action: #selector(self.presetTapped(_:)), for: .touchUpInside)
            self.presetsScroll.addSubview(button)
            self.presetViews.append((preset, button, gradient))
        }

        content.addSubview(self.wheel)
        for (index, color) in AyuRingPaletteView.hues.enumerated() {
            self.addSwatch(hex: ayuPaletteHex(color), tag: index)
        }
        for (index, hex) in AyuRingPaletteView.neutrals.enumerated() {
            self.addSwatch(hex: hex, tag: 100 + index)
        }
        self.addSwatch(hex: ayuPaletteHex(accent), tag: 200)
        self.swatchMarker.fillColor = nil
        self.swatchMarker.strokeColor = theme.list.itemPrimaryTextColor.cgColor
        self.swatchMarker.lineWidth = 2.5
        self.wheel.layer.addSublayer(self.swatchMarker)
        self.wheel.addSubview(self.preview)

        self.opacityChecker.backgroundColor = UIColor(patternImage: AyuRingPaletteView.checker()).cgColor
        self.opacityTrack.layer.addSublayer(self.opacityChecker)
        self.opacityTrack.layer.addSublayer(self.opacityFill)
        self.opacityTrack.layer.cornerRadius = 14.0
        self.opacityTrack.clipsToBounds = true
        self.opacityTrack.layer.borderWidth = 1.0
        self.opacityTrack.layer.borderColor = theme.list.itemPlainSeparatorColor.cgColor
        content.addSubview(self.opacityTrack)
        self.opacityThumb.backgroundColor = .white
        self.opacityThumb.layer.cornerRadius = 12.0
        self.opacityThumb.layer.shadowColor = UIColor.black.cgColor
        self.opacityThumb.layer.shadowOpacity = 0.3
        self.opacityThumb.layer.shadowRadius = 3.0
        self.opacityThumb.layer.shadowOffset = CGSize(width: 0.0, height: 1.0)
        self.opacityThumb.isUserInteractionEnabled = false
        content.addSubview(self.opacityThumb)
        let opacityPan = UIPanGestureRecognizer(target: self, action: #selector(self.opacityPanned(_:)))
        let opacityTap = UITapGestureRecognizer(target: self, action: #selector(self.opacityPanned(_:)))
        self.opacityTrack.addGestureRecognizer(opacityPan)
        self.opacityTrack.addGestureRecognizer(opacityTap)

        self.barGradient.startPoint = CGPoint(x: 0.0, y: 0.5)
        self.barGradient.endPoint = CGPoint(x: 1.0, y: 0.5)
        self.bar.layer.addSublayer(self.barGradient)
        self.bar.layer.cornerRadius = 12.0
        self.bar.layer.borderWidth = 1.0
        self.bar.layer.borderColor = theme.list.itemPlainSeparatorColor.cgColor
        self.bar.clipsToBounds = false
        self.barGradient.cornerRadius = 12.0
        self.barGradient.masksToBounds = true
        content.addSubview(self.bar)
        let barPan = UIPanGestureRecognizer(target: self, action: #selector(self.barPanned(_:)))
        barPan.delegate = self
        let barTap = UITapGestureRecognizer(target: self, action: #selector(self.barTapped(_:)))
        content.addGestureRecognizer(barPan)
        content.addGestureRecognizer(barTap)
        barTap.delegate = self

        self.addButton.setImage(UIImage(systemName: "plus", withConfiguration: UIImage.SymbolConfiguration(pointSize: 16.0, weight: .bold)), for: .normal)
        self.addButton.tintColor = theme.list.itemAccentColor
        self.addButton.backgroundColor = theme.list.itemAccentColor.withAlphaComponent(0.15)
        self.addButton.layer.cornerRadius = 18.0
        self.addButton.addTarget(self, action: #selector(self.addTapped), for: .touchUpInside)
        content.addSubview(self.addButton)

        self.normalizeStops()
        self.rebuildPins()
        self.refresh()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private static func presetKey(_ value: AyuGramEffectsSettings.RingColor) -> String {
        switch value {
        case .accent: return "Ayu.Effects.RingColor.Accent"
        case .blue: return "Ayu.Effects.RingColor.Blue"
        case .teal: return "Ayu.Effects.RingColor.Teal"
        case .green: return "Ayu.Effects.RingColor.Green"
        case .gold: return "Ayu.Effects.RingColor.Gold"
        case .orange: return "Ayu.Effects.RingColor.Orange"
        case .red: return "Ayu.Effects.RingColor.Red"
        case .pink: return "Ayu.Effects.RingColor.Pink"
        case .purple: return "Ayu.Effects.RingColor.Purple"
        case .white: return "Ayu.Effects.RingColor.White"
        case .aurora: return "Ayu.Effects.RingColor.Aurora"
        case .sunset: return "Ayu.Effects.RingColor.Sunset"
        case .ocean: return "Ayu.Effects.RingColor.Ocean"
        case .neon: return "Ayu.Effects.RingColor.Neon"
        case .fire: return "Ayu.Effects.RingColor.Fire"
        case .rainbow: return "Ayu.Effects.RingColor.Rainbow"
        case .custom: return "Ayu.Effects.RingColor.Custom"
        }
    }

    private static func checker() -> UIImage {
        let size = CGSize(width: 12.0, height: 12.0)
        return UIGraphicsImageRenderer(size: size).image { context in
            UIColor(white: 0.92, alpha: 1.0).setFill()
            context.fill(CGRect(origin: .zero, size: size))
            UIColor(white: 0.72, alpha: 1.0).setFill()
            context.fill(CGRect(x: 0.0, y: 0.0, width: 6.0, height: 6.0))
            context.fill(CGRect(x: 6.0, y: 6.0, width: 6.0, height: 6.0))
        }
    }

    private func addSwatch(hex: String, tag: Int) {
        let button = UIButton(type: .custom)
        button.backgroundColor = ayuPaletteColor(hex)
        button.tag = tag
        button.layer.borderWidth = 1.0
        button.layer.borderColor = UIColor(white: 0.5, alpha: 0.35).cgColor
        button.addTarget(self, action: #selector(self.swatchTapped(_:)), for: .touchUpInside)
        self.wheel.addSubview(button)
        self.swatches.append((button, hex))
    }

    private func normalizeStops() {
        var count = min(self.colors.count, self.stops.count)
        if count < 2 {
            self.colors = ["FFFFFF", "000000"]
            self.stops = [0.0, 0.5]
            count = 2
        }
        self.colors = Array(self.colors.prefix(count))
        self.stops = Array(self.stops.prefix(count)).map { min(1.0, max(0.0, $0)) }
        self.selected = max(0, min(self.selected, count - 1))
    }

    private var sortedStops: [(Double, String)] {
        return zip(self.stops, self.colors).sorted { $0.0 < $1.0 }.map { ($0.0, $0.1) }
    }

    private func rebuildPins() {
        for pin in self.pins {
            pin.removeFromSuperview()
        }
        self.pins = []
        for _ in self.colors {
            let pin = UIView()
            pin.isUserInteractionEnabled = false
            let head = UIView()
            head.tag = 1
            head.layer.cornerRadius = 11.0
            head.layer.borderWidth = 2.5
            head.layer.borderColor = UIColor.white.cgColor
            head.layer.shadowColor = UIColor.black.cgColor
            head.layer.shadowOpacity = 0.3
            head.layer.shadowRadius = 2.0
            head.layer.shadowOffset = CGSize(width: 0.0, height: 1.0)
            let tip = CAShapeLayer()
            let path = UIBezierPath()
            path.move(to: CGPoint(x: 5.0, y: 19.0))
            path.addLine(to: CGPoint(x: 11.0, y: 29.0))
            path.addLine(to: CGPoint(x: 17.0, y: 19.0))
            path.close()
            tip.path = path.cgPath
            tip.fillColor = UIColor.white.cgColor
            pin.layer.addSublayer(tip)
            pin.addSubview(head)
            head.frame = CGRect(x: 0.0, y: 0.0, width: 22.0, height: 22.0)
            pin.frame = CGRect(x: 0.0, y: 0.0, width: 22.0, height: 30.0)
            self.card.contentView.addSubview(pin)
            self.pins.append(pin)
        }
    }

    func layout(size: CGSize, topInset: CGFloat) {
        self.frame = CGRect(origin: .zero, size: size)
        self.dim.frame = self.bounds
        let width = min(size.width - 24.0, 380.0)
        let padding: CGFloat = 16.0
        let column: CGFloat = 28.0
        let inner = width - padding * 2.0
        let wheelSide = inner - column - 14.0
        var y: CGFloat = 16.0
        self.titleLabel.frame = CGRect(x: padding, y: y, width: inner, height: 22.0)
        y += 30.0
        self.presetsScroll.frame = CGRect(x: 0.0, y: y, width: width, height: 40.0)
        var x: CGFloat = padding
        for (_, button, gradient) in self.presetViews {
            button.frame = CGRect(x: x, y: 1.0, width: 38.0, height: 38.0)
            gradient.frame = CGRect(x: 4.0, y: 4.0, width: 30.0, height: 30.0)
            x += 46.0
        }
        self.presetsScroll.contentSize = CGSize(width: x - 8.0 + padding, height: 40.0)
        y += 50.0

        self.wheel.frame = CGRect(x: padding, y: y, width: wheelSide, height: wheelSide)
        let center = CGPoint(x: wheelSide / 2.0, y: wheelSide / 2.0)
        let outerDot = max(11.0, wheelSide * 0.065)
        let outerRadius = wheelSide / 2.0 - outerDot - 3.0
        let innerDot = max(9.0, wheelSide * 0.052)
        let innerRadius = outerRadius - outerDot - innerDot - wheelSide * 0.035
        let innerCount = AyuRingPaletteView.neutrals.count + 1
        for (button, _) in self.swatches {
            let tag = button.tag
            let angle: CGFloat
            let radius: CGFloat
            let dot: CGFloat
            if tag < 100 {
                angle = CGFloat(tag) / 12.0 * .pi * 2.0 - .pi / 2.0
                radius = outerRadius
                dot = outerDot
            } else {
                let index = tag == 200 ? innerCount - 1 : tag - 100
                angle = CGFloat(index) / CGFloat(innerCount) * .pi * 2.0 - .pi / 2.0
                radius = innerRadius
                dot = innerDot
            }
            button.frame = CGRect(x: center.x + cos(angle) * radius - dot, y: center.y + sin(angle) * radius - dot, width: dot * 2.0, height: dot * 2.0)
            button.layer.cornerRadius = dot
        }
        let previewSide = max(30.0, (innerRadius - innerDot - wheelSide * 0.05) * 2.0)
        self.preview.frame = CGRect(x: center.x - previewSide / 2.0, y: center.y - previewSide / 2.0, width: previewSide, height: previewSide)

        self.opacityTrack.frame = CGRect(x: padding + wheelSide + 14.0, y: y, width: column, height: wheelSide)
        self.opacityChecker.frame = self.opacityTrack.bounds
        self.opacityFill.frame = self.opacityTrack.bounds
        y += wheelSide + 18.0

        let barWidth = inner - 36.0 - 12.0
        self.bar.frame = CGRect(x: padding, y: y + 32.0, width: barWidth, height: 24.0)
        self.barGradient.frame = self.bar.bounds
        self.addButton.frame = CGRect(x: padding + barWidth + 12.0, y: y + 26.0, width: 36.0, height: 36.0)
        y += 32.0 + 24.0 + 18.0

        let height = y
        self.cardLayoutWidth = width
        self.card.bounds = CGRect(x: 0.0, y: 0.0, width: width, height: height)
        self.card.center = CGPoint(x: size.width / 2.0, y: topInset + 12.0 + height / 2.0)
        self.refresh()
    }

    func animateIn() {
        self.dim.alpha = 0.0
        self.card.alpha = 0.0
        self.card.transform = CGAffineTransform(translationX: 0.0, y: -24.0).scaledBy(x: 0.94, y: 0.94)
        UIView.animate(withDuration: 0.22) {
            self.dim.alpha = 1.0
        }
        UIView.animate(withDuration: 0.45, delay: 0.0, usingSpringWithDamping: 0.82, initialSpringVelocity: 0.4, options: [.allowUserInteraction], animations: {
            self.card.alpha = 1.0
            self.card.transform = .identity
        })
    }

    func animateOut(completion: @escaping () -> Void) {
        UIView.animate(withDuration: 0.2, delay: 0.0, options: [.curveEaseIn], animations: {
            self.dim.alpha = 0.0
            self.card.alpha = 0.0
            self.card.transform = CGAffineTransform(translationX: 0.0, y: -18.0).scaledBy(x: 0.95, y: 0.95)
        }, completion: { _ in
            completion()
        })
    }

    private func currentGradient() -> (colors: [UIColor], locations: [NSNumber]?) {
        var settings = AyuGramEffectsSettings()
        settings.avatarRingColor = self.style
        settings.avatarRingCustomColors = self.colors
        settings.avatarRingCustomStops = self.stops
        return AyuGramAvatarRingNode.gradient(settings: settings, accent: self.accent)
    }

    private func refresh() {
        let gradient = self.currentGradient()
        self.preview.update(colors: gradient.colors, locations: gradient.locations, opacity: self.opacity)

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for (preset, button, layer) in self.presetViews {
            if preset == .custom {
                let custom = AyuGramAvatarRingNode.customGradient(colors: self.colors, stops: self.stops)
                layer.colors = custom.colors.map { $0.cgColor }
                layer.locations = custom.locations
            } else {
                layer.colors = AyuGramAvatarRingNode.colors(style: preset, accent: self.accent).map { $0.cgColor }
                layer.locations = nil
            }
            button.layer.borderWidth = preset == self.style ? 2.5 : 0.0
            button.layer.borderColor = self.theme.list.itemAccentColor.cgColor
        }

        let sorted = self.sortedStops
        self.barGradient.colors = sorted.map { ayuPaletteColor($0.1).cgColor }
        self.barGradient.locations = sorted.map { NSNumber(value: $0.0) }

        let fillColor = self.style == .custom ? ayuPaletteColor(self.colors[self.selected]) : (gradient.colors.first ?? .white)
        self.opacityFill.colors = [fillColor.cgColor, fillColor.withAlphaComponent(0.0).cgColor]
        self.opacityFill.startPoint = CGPoint(x: 0.5, y: 0.0)
        self.opacityFill.endPoint = CGPoint(x: 0.5, y: 1.0)
        CATransaction.commit()

        let track = self.opacityTrack.frame
        if track.height > 0.0 {
            let fraction = CGFloat((1.0 - self.opacity) / 0.9)
            let thumbY = track.minY + 14.0 + (track.height - 28.0) * max(0.0, min(1.0, fraction))
            self.opacityThumb.frame = CGRect(x: track.midX - 12.0, y: thumbY - 12.0, width: 24.0, height: 24.0)
        }

        let barFrame = self.bar.frame
        for (index, pin) in self.pins.enumerated() where index < self.stops.count {
            let x = barFrame.minX + 11.0 + (barFrame.width - 22.0) * CGFloat(self.stops[index])
            pin.center = CGPoint(x: x, y: barFrame.minY - 17.0)
            pin.alpha = self.removingPin == index ? 0.35 : 1.0
            if let head = pin.viewWithTag(1) {
                head.backgroundColor = ayuPaletteColor(self.colors[index])
                head.layer.borderColor = (index == self.selected && self.style == .custom ? self.theme.list.itemAccentColor : UIColor.white).cgColor
                head.transform = index == self.selected ? CGAffineTransform(scaleX: 1.15, y: 1.15) : .identity
            }
            if index == self.selected {
                self.card.contentView.bringSubviewToFront(pin)
            }
        }

        if self.style == .custom, let match = self.swatches.first(where: { $0.1 == self.colors[self.selected] })?.0 {
            self.swatchMarker.isHidden = false
            self.swatchMarker.path = UIBezierPath(ovalIn: match.frame.insetBy(dx: -4.0, dy: -4.0)).cgPath
        } else {
            self.swatchMarker.isHidden = true
        }
    }

    private func scheduleCommit() {
        if self.pendingCommit {
            return
        }
        self.pendingCommit = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) { [weak self] in
            guard let self else {
                return
            }
            self.pendingCommit = false
            self.commitNow()
        }
    }

    func commitNow() {
        self.commit(self.style, self.colors, self.stops, self.opacity)
    }

    @objc private func dimTapped() {
        self.dismiss?()
    }

    @objc private func presetTapped(_ sender: UIButton) {
        guard let preset = self.presetViews.first(where: { $0.1 === sender })?.0 else {
            return
        }
        UISelectionFeedbackGenerator().selectionChanged()
        self.style = preset
        self.refresh()
        self.scheduleCommit()
    }

    @objc private func swatchTapped(_ sender: UIButton) {
        guard let hex = self.swatches.first(where: { $0.0 === sender })?.1 else {
            return
        }
        UISelectionFeedbackGenerator().selectionChanged()
        self.style = .custom
        self.colors[self.selected] = hex
        self.refresh()
        self.scheduleCommit()
    }

    @objc private func opacityPanned(_ recognizer: UIGestureRecognizer) {
        let track = self.opacityTrack.bounds
        let point = recognizer.location(in: self.opacityTrack)
        let fraction = max(0.0, min(1.0, (point.y - 14.0) / max(1.0, track.height - 28.0)))
        let value = 1.0 - Double(fraction) * 0.9
        if abs(value - self.opacity) > 0.001 {
            self.opacity = (value * 100.0).rounded() / 100.0
            self.refresh()
            self.scheduleCommit()
        }
    }

    private func pinIndex(at point: CGPoint) -> Int? {
        var best: (Int, CGFloat)?
        for (index, pin) in self.pins.enumerated() {
            let distance = hypot(pin.center.x - point.x, pin.center.y - point.y)
            if distance < 30.0 && (best == nil || distance < best!.1) {
                best = (index, distance)
            }
        }
        return best?.0
    }

    private func barZone(_ point: CGPoint) -> Bool {
        let frame = self.bar.frame.insetBy(dx: -12.0, dy: 0.0)
        return point.x >= frame.minX && point.x <= frame.maxX && point.y >= frame.minY - 40.0 && point.y <= frame.maxY + 10.0
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        let point = gestureRecognizer.location(in: self.card.contentView)
        if gestureRecognizer is UIPanGestureRecognizer {
            return self.pinIndex(at: point) != nil
        }
        return self.barZone(point)
    }

    @objc private func barTapped(_ recognizer: UITapGestureRecognizer) {
        let point = recognizer.location(in: self.card.contentView)
        if let index = self.pinIndex(at: point) {
            self.selected = index
        } else {
            let fraction = Double(max(0.0, min(1.0, (point.x - self.bar.frame.minX - 11.0) / max(1.0, self.bar.frame.width - 22.0))))
            self.selected = self.stops.enumerated().min(by: { abs($0.element - fraction) < abs($1.element - fraction) })?.offset ?? self.selected
        }
        UISelectionFeedbackGenerator().selectionChanged()
        self.refresh()
    }

    @objc private func barPanned(_ recognizer: UIPanGestureRecognizer) {
        let point = recognizer.location(in: self.card.contentView)
        switch recognizer.state {
        case .began:
            if let index = self.pinIndex(at: point) {
                self.selected = index
                self.style = .custom
                UISelectionFeedbackGenerator().selectionChanged()
            }
        case .changed:
            let fraction = Double(max(0.0, min(1.0, (point.x - self.bar.frame.minX - 11.0) / max(1.0, self.bar.frame.width - 22.0))))
            self.stops[self.selected] = (fraction * 1000.0).rounded() / 1000.0
            let away = abs(point.y - self.bar.frame.midY) > 64.0
            let removing: Int? = away && self.stops.count > 2 ? self.selected : nil
            if removing != self.removingPin {
                self.removingPin = removing
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
            }
            self.refresh()
            self.scheduleCommit()
        case .ended, .cancelled, .failed:
            if let index = self.removingPin, self.stops.count > 2 {
                self.stops.remove(at: index)
                self.colors.remove(at: index)
                self.selected = max(0, min(self.selected, self.stops.count - 1))
                self.removingPin = nil
                self.rebuildPins()
            }
            self.removingPin = nil
            self.refresh()
            self.commitNow()
        default:
            break
        }
    }

    @objc private func addTapped() {
        guard self.stops.count < AyuRingPaletteView.maxStops else {
            UINotificationFeedbackGenerator().notificationOccurred(.warning)
            return
        }
        let sorted = self.sortedStops
        var bestStart = sorted.last!.0
        var bestGap = (1.0 - sorted.last!.0) + sorted.first!.0
        var from = sorted.last!.1
        var to = sorted.first!.1
        for index in 0 ..< sorted.count - 1 {
            let gap = sorted[index + 1].0 - sorted[index].0
            if gap > bestGap {
                bestGap = gap
                bestStart = sorted[index].0
                from = sorted[index].1
                to = sorted[index + 1].1
            }
        }
        var position = bestStart + bestGap / 2.0
        if position > 1.0 {
            position -= 1.0
        }
        let color = ayuPaletteHex(ayuPaletteMix(ayuPaletteColor(from), ayuPaletteColor(to), 0.5))
        self.stops.append((position * 1000.0).rounded() / 1000.0)
        self.colors.append(color)
        self.selected = self.stops.count - 1
        self.style = .custom
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        self.rebuildPins()
        self.refresh()
        self.scheduleCommit()
    }
}

final class AyuRingPaletteController: ViewController {
    private let theme: PresentationTheme
    private let locale: String
    private let accent: UIColor
    private var paletteView: AyuRingPaletteView?
    private var isDismissing = false

    init(presentationData: PresentationData) {
        self.theme = presentationData.theme
        self.locale = presentationData.strings.baseLanguageCode
        self.accent = presentationData.theme.list.itemAccentColor
        super.init(navigationBarPresentationData: nil)
        self.statusBar.statusBarStyle = .Ignore
    }

    required init(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func loadDisplayNode() {
        self.displayNode = ASDisplayNode()
        self.displayNodeDidLoad()
        let palette = AyuRingPaletteView(theme: self.theme, locale: self.locale, accent: self.accent, settings: AyuGramSettings.shared.effects, commit: { style, colors, stops, opacity in
            AyuGramSettings.shared.updateEffects { effects in
                effects.avatarRingColor = style
                effects.avatarRingCustomColors = colors
                effects.avatarRingCustomStops = stops
                effects.avatarRingOpacity = opacity
            }
        })
        palette.dismiss = { [weak self] in
            self?.dismissPalette()
        }
        self.displayNode.view.addSubview(palette)
        self.paletteView = palette
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        self.paletteView?.animateIn()
    }

    override func containerLayoutUpdated(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        super.containerLayoutUpdated(layout, transition: transition)
        let top = (layout.statusBarHeight ?? 20.0) + 44.0
        self.paletteView?.layout(size: layout.size, topInset: top)
    }

    private func dismissPalette() {
        if self.isDismissing {
            return
        }
        self.isDismissing = true
        self.paletteView?.commitNow()
        if let paletteView = self.paletteView {
            paletteView.animateOut { [weak self] in
                self?.dismiss()
            }
        } else {
            self.dismiss()
        }
    }
}
