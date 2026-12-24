import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramPresentationData
import ItemListUI
import SGStrings
import GlassBackgroundComponent

final class AyuGramParticleDirectionItem: ListViewItem, ItemListTitledItem {
    let data: ItemListPresentationData
    let direction: Double?
    let sectionId: ItemListSectionId
    let title: String?
    let hint: String?
    let allowsAuto: Bool
    let updated: (Double?) -> Void

    var focusTitle: String {
        return self.title ?? ""
    }

    init(data: ItemListPresentationData, direction: Double?, sectionId: ItemListSectionId, title: String? = nil, hint: String? = nil, allowsAuto: Bool = true, updated: @escaping (Double?) -> Void) {
        self.data = data
        self.direction = direction
        self.sectionId = sectionId
        self.title = title
        self.hint = hint
        self.allowsAuto = allowsAuto
        self.updated = updated
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramParticleDirectionNode()
            let layout = node.update(self, params: params, neighbors: neighbors)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramParticleDirectionNode else { return }
            completion(node.update(self, params: params, neighbors: neighbors), { _ in })
        }
    }
}

private final class AyuGramParticleDirectionNode: ListViewItemNode, ItemListItemNode {
    private let card = UIView()
    private let title = UILabel()
    private let resetGlass = GlassBackgroundView()
    private let reset = UIButton(type: .system)
    private let dial = AyuGramParticleDial(frame: .zero)
    private let hint = UILabel()
    private var item: AyuGramParticleDirectionItem?

    var tag: ItemListItemTag? {
        return nil
    }

    init() {
        super.init(layerBacked: false)
        view.addSubview(card)
        card.layer.cornerCurve = .continuous
        card.addSubview(title)
        card.addSubview(resetGlass)
        resetGlass.contentView.addSubview(reset)
        card.addSubview(dial)
        card.addSubview(hint)
        title.numberOfLines = 0
        title.isAccessibilityElement = false
        hint.numberOfLines = 0
        hint.textAlignment = .center
        hint.isAccessibilityElement = false
        reset.addTarget(self, action: #selector(resetDirection), for: .touchUpInside)
    }

    func displayHighlight() {
        guard let list = self.item?.data.theme.list else {
            return
        }
        self.card.backgroundColor = list.itemHighlightedBackgroundColor
        UIView.animate(withDuration: 0.3, delay: 1.2, options: [.allowUserInteraction], animations: { [weak self] in
            self?.card.backgroundColor = list.itemBlocksBackgroundColor
        })
    }

    @objc private func resetDirection() {
        dial.commit(nil)
    }

    func update(_ item: AyuGramParticleDirectionItem, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors) -> ListViewItemNodeLayout {
        self.item = item
        let list = item.data.theme.list
        let locale = item.data.strings.baseLanguageCode
        let fontSize = item.data.fontSize.itemListBaseFontSize
        let width = max(0, params.width - params.leftInset - params.rightInset)
        let diameter = min(204, max(0, width - 24))
        let inset: CGFloat = 16
        let auto = i18n("Ayu.ParticlesDirectionAuto", locale)
        card.backgroundColor = list.itemBlocksBackgroundColor
        card.layer.cornerRadius = itemListHasRoundedBlockLayout(params) ? 28 : 0
        let showsReset = item.allowsAuto && item.direction != nil
        resetGlass.isHidden = !showsReset
        reset.setTitle(auto, for: .normal)
        reset.setTitleColor(list.itemAccentColor, for: .normal)
        reset.titleLabel?.font = Font.medium(min(17, fontSize * 0.87))
        reset.backgroundColor = .clear
        let buttonWidth = max(68, ceil(reset.sizeThatFits(CGSize(width: width, height: 44)).width) + 24)
        title.font = Font.medium(fontSize)
        title.textColor = list.itemPrimaryTextColor
        title.text = item.title ?? i18n("Ayu.ParticlesDirection", locale)
        let titleWidth = max(1, width - inset * 2 - (item.allowsAuto ? buttonWidth + 8 : 0))
        let headerHeight = max(44, ceil(title.sizeThatFits(CGSize(width: titleWidth, height: .greatestFiniteMagnitude)).height))
        title.frame = CGRect(x: inset, y: 8, width: titleWidth, height: headerHeight)
        resetGlass.frame = CGRect(x: width - inset - buttonWidth, y: 8 + (headerHeight - 40) / 2, width: buttonWidth, height: 40)
        resetGlass.update(size: resetGlass.bounds.size, cornerRadius: 20, isDark: item.data.theme.overallDarkAppearance, tintColor: .init(kind: .panel), isInteractive: true, transition: .immediate)
        reset.frame = resetGlass.bounds
        dial.frame = CGRect(x: floor((width - diameter) / 2), y: title.frame.maxY + 2, width: diameter, height: diameter)
        dial.configure(item, auto: auto, label: title.text)
        hint.text = item.hint ?? i18n("Ayu.ParticlesDirectionHint", locale)
        hint.textColor = list.itemSecondaryTextColor
        hint.font = Font.regular(max(13, fontSize * 0.78))
        let hintWidth = max(1, min(380, width - inset * 2))
        let hintHeight = ceil(hint.sizeThatFits(CGSize(width: hintWidth, height: .greatestFiniteMagnitude)).height)
        hint.frame = CGRect(x: floor((width - hintWidth) / 2), y: dial.frame.maxY + 8, width: hintWidth, height: hintHeight)
        let height = hint.frame.maxY + 16
        card.frame = CGRect(x: params.leftInset, y: 0, width: width, height: height)
        let adjacent = itemListNeighbors(item: item, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self))
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: height), insets: itemListNeighborsGroupedInsets(adjacent, params))
    }
}

private enum AyuGramDialGeometry {
    struct Drag {
        private let start: CGPoint
        private let hitSource: Bool
        private var moved = false

        init(at start: CGPoint, direction: Double?, tailRadius: CGFloat) {
            self.start = start
            let tail = vector((direction ?? 180) + 180, radius: tailRadius)
            hitSource = hypot(start.x - tail.x, start.y - tail.y) <= 18
        }

        mutating func update(at offset: CGPoint, ended: Bool) -> Double? {
            if hitSource && !moved {
                moved = hypot(offset.x - start.x, offset.y - start.y) >= 4
                if !moved && !ended { return nil }
            }
            return bearing(at: offset, movingSource: hitSource && moved)
        }
    }

    static func bearing(at offset: CGPoint, movingSource: Bool) -> Double? {
        guard offset.x.isFinite, offset.y.isFinite, hypot(offset.x, offset.y) >= 16 else { return nil }
        let degrees = atan2(Double(offset.x), -Double(offset.y)) * 180 / .pi
        return (degrees.rounded() + (movingSource ? 540 : 360)).truncatingRemainder(dividingBy: 360)
    }

    static func vector(_ bearing: Double, radius: CGFloat) -> CGPoint {
        let angle = CGFloat(bearing) * .pi / 180
        return CGPoint(x: sin(angle) * radius, y: -cos(angle) * radius)
    }

    static func adjusted(_ bearing: Double?, by step: Int) -> Double {
        return ((bearing ?? 180).rounded() + 360 + Double(step)).truncatingRemainder(dividingBy: 360)
    }

    static func route(_ bearing: Int, points: [String]) -> String {
        let to = ((bearing + 22) / 45) % 8
        func name(_ sector: Int) -> String {
            if sector % 2 == 0 { return points[sector / 2] }
            return points[sector == 1 || sector == 7 ? 0 : 2] + points[sector == 1 || sector == 3 ? 1 : 3]
        }
        return name((to + 4) % 8) + " → " + name(to)
    }
}

private final class AyuGramParticleDial: UIView {
    private let hand = CAShapeLayer()
    private let value = UILabel()
    private let route = UILabel()
    private var points: [String] = []
    private var autoText = ""
    private var locale = ""
    private var direction: Double?
    private var savedDirection: Double?
    private var onChange: ((Double?) -> Void)?
    private var drag: AyuGramDialGeometry.Drag?
    private var handSize: CGSize?
    private var tailRadius: CGFloat { bounds.width * 0.335 }

    override init(frame: CGRect) {
        super.init(frame: frame)
        isOpaque = false
        contentMode = .redraw
        isAccessibilityElement = true
        accessibilityTraits = .adjustable
        disablesInteractiveTransitionGestureRecognizer = true
        layer.addSublayer(hand)
        for label in [value, route] {
            label.textAlignment = .center
            label.adjustsFontSizeToFitWidth = true
            label.minimumScaleFactor = 0.6
            addSubview(label)
        }
        let gesture = UILongPressGestureRecognizer(target: self, action: #selector(turn(_:)))
        gesture.minimumPressDuration = 0
        addGestureRecognizer(gesture)
    }

    required init?(coder: NSCoder) { nil }

    func configure(_ item: AyuGramParticleDirectionItem, auto: String, label: String?) {
        let list = item.data.theme.list
        accessibilityLabel = label
        locale = item.data.strings.baseLanguageCode
        autoText = auto
        points = ["North", "East", "South", "West"].map { i18n("Ayu.ParticlesDirection" + $0, locale) }
        tintColor = list.itemAccentColor
        value.textColor = list.itemPrimaryTextColor
        route.textColor = list.itemSecondaryTextColor
        onChange = item.updated
        savedDirection = item.direction
        if drag == nil { direction = item.direction }
        setNeedsDisplay()
        refresh()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        guard handSize != bounds.size else { return }
        handSize = bounds.size
        let x = bounds.midX
        let y = bounds.midY
        let side = bounds.width
        value.font = UIFont.monospacedDigitSystemFont(ofSize: side * 0.133, weight: .semibold)
        route.font = Font.medium(side * 0.068)
        value.frame = CGRect(x: x - side * 0.207, y: y - side * 0.13, width: side * 0.414, height: side * 0.165)
        route.frame = CGRect(x: x - side * 0.20, y: y + side * 0.033, width: side * 0.4, height: side * 0.102)
        let tip = y - side * 0.353
        let gap = side * 0.226
        let arrow = UIBezierPath()
        arrow.move(to: CGPoint(x: x, y: tip))
        arrow.addLine(to: CGPoint(x: x + 8, y: tip + 15))
        arrow.addLine(to: CGPoint(x: x + 2, y: tip + 12))
        arrow.addLine(to: CGPoint(x: x + 2, y: y - gap))
        arrow.addLine(to: CGPoint(x: x - 2, y: y - gap))
        arrow.addLine(to: CGPoint(x: x - 2, y: tip + 12))
        arrow.addLine(to: CGPoint(x: x - 8, y: tip + 15))
        arrow.close()
        arrow.append(UIBezierPath(roundedRect: CGRect(x: x - 2, y: y + gap, width: 4, height: tailRadius - gap), cornerRadius: 2))
        arrow.append(UIBezierPath(ovalIn: CGRect(x: x - 6, y: y + tailRadius - 6, width: 12, height: 12)))
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        hand.bounds = bounds
        hand.position = CGPoint(x: x, y: y)
        hand.path = arrow.cgPath
        CATransaction.commit()
    }

    override func draw(_ rect: CGRect) {
        guard let context = UIGraphicsGetCurrentContext(), points.count == 4 else { return }
        let radius = bounds.midX
        context.translateBy(x: radius, y: radius)
        context.setFillColor(tintColor.withAlphaComponent(0.065).cgColor)
        context.fillEllipse(in: CGRect(x: -radius * 0.42, y: -radius * 0.42, width: radius * 0.84, height: radius * 0.84))
        let color = route.textColor ?? .gray
        let attributes: [NSAttributedString.Key: Any] = [.font: Font.semibold(radius * 0.13), .foregroundColor: color]
        context.setLineCap(.round)
        for degrees in stride(from: 0, to: 360, by: 3) {
            let within = degrees % 90
            if within == 0 {
                let point = AyuGramDialGeometry.vector(Double(degrees), radius: radius * 0.88)
                let text = points[degrees / 90] as NSString
                let size = text.size(withAttributes: attributes)
                text.draw(at: CGPoint(x: point.x - size.width / 2, y: point.y - size.height / 2), withAttributes: attributes)
            } else if within >= 12 && within <= 78 {
                let major = degrees % 15 == 0
                context.setLineWidth(major ? 1.7 : 1)
                context.setStrokeColor(color.withAlphaComponent(major ? 0.68 : 0.36).cgColor)
                context.move(to: AyuGramDialGeometry.vector(Double(degrees), radius: radius * (major ? 0.77 : 0.82)))
                context.addLine(to: AyuGramDialGeometry.vector(Double(degrees), radius: radius * 0.9))
                context.strokePath()
            }
        }
    }

    private func refresh() {
        guard points.count == 4 else { return }
        let angle = Int((direction ?? 180).rounded()) % 360
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        hand.fillColor = tintColor.cgColor
        hand.setAffineTransform(CGAffineTransform(rotationAngle: CGFloat(angle) * .pi / 180))
        CATransaction.commit()
        value.text = direction == nil ? autoText : "\(angle)°"
        route.text = AyuGramDialGeometry.route(angle, points: points)
        accessibilityValue = direction == nil ? autoText : i18n("Ayu.ParticlesDirectionRoute", locale, Int32((angle + 180) % 360), Int32(angle))
    }

    func commit(_ bearing: Double?) {
        direction = bearing
        refresh()
        guard bearing != savedDirection else { return }
        savedDirection = bearing
        onChange?(bearing)
    }

    override func accessibilityIncrement() {
        commit(AyuGramDialGeometry.adjusted(direction, by: 15))
    }

    override func accessibilityDecrement() {
        commit(AyuGramDialGeometry.adjusted(direction, by: -15))
    }

    override func point(inside point: CGPoint, with event: UIEvent?) -> Bool {
        let distance = hypot(point.x - bounds.midX, point.y - bounds.midY)
        return distance >= bounds.width * 0.2 && distance <= bounds.midX
    }

    @objc private func turn(_ sender: UILongPressGestureRecognizer) {
        let location = sender.location(in: self)
        let offset = CGPoint(x: location.x - bounds.midX, y: location.y - bounds.midY)
        switch sender.state {
        case .began:
            drag = AyuGramDialGeometry.Drag(at: offset, direction: direction, tailRadius: tailRadius)
        case .changed, .ended:
            guard drag != nil else { return }
        case .cancelled, .failed:
            drag = nil
            direction = savedDirection
            refresh()
            return
        default:
            return
        }
        if let angle = drag?.update(at: offset, ended: sender.state == .ended), angle != direction {
            direction = angle
            refresh()
            if sender.state == .changed, angle != savedDirection {
                savedDirection = angle
                onChange?(angle)
            }
        }
        if sender.state == .ended {
            drag = nil
            commit(direction)
        }
    }
}
