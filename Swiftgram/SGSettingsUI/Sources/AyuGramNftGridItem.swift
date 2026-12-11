import Foundation
import UIKit
import Display
import AsyncDisplayKit
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import ItemListUI
import AccountContext
import ComponentFlow
import GiftItemComponent

struct AyuGramNftGridCell: Equatable {
    enum Content: Equatable {
        case collection(StarGift.Gift, count: String)
        case unique(StarGift.UniqueGift, button: String?)
        case placeholder(String)
    }

    let id: String
    let content: Content
    let isPinned: Bool
    let isChecked: Bool
    let badge: String?

    init(id: String, content: Content, isPinned: Bool = false, isChecked: Bool = false, badge: String? = nil) {
        self.id = id
        self.content = content
        self.isPinned = isPinned
        self.isChecked = isChecked
        self.badge = badge
    }
}

final class AyuGramNftGridItem: ListViewItem, ItemListItem {
    let context: AccountContext
    let presentationData: ItemListPresentationData
    let cells: [AyuGramNftGridCell]
    let enabled: Bool
    let isReordering: Bool
    let sectionId: ItemListSectionId
    let action: (Int) -> Void
    let move: ((Int, Int) -> Void)?
    let selectable: Bool = false

    init(context: AccountContext, presentationData: ItemListPresentationData, cells: [AyuGramNftGridCell], enabled: Bool = true, isReordering: Bool = false, sectionId: ItemListSectionId, action: @escaping (Int) -> Void, move: ((Int, Int) -> Void)? = nil) {
        self.context = context
        self.presentationData = presentationData
        self.cells = cells
        self.enabled = enabled
        self.isReordering = isReordering
        self.sectionId = sectionId
        self.action = action
        self.move = move
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        let itemNeighbors = itemListNeighbors(item: self, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self))
        Queue.mainQueue().async {
            let node = AyuGramNftGridNode()
            let layout = node.update(item: self, params: params, neighbors: itemNeighbors, animated: false)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        let itemNeighbors = itemListNeighbors(item: self, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self))
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramNftGridNode else {
                return
            }
            let layout = node.update(item: self, params: params, neighbors: itemNeighbors, animated: animation.isAnimated)
            completion(layout, { _ in })
        }
    }
}

private final class AyuGramNftPlaceholderView: UIButton {
    let iconView = UIImageView()
    let titleView = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.layer.cornerRadius = 16.0
        self.clipsToBounds = true
        self.iconView.contentMode = .scaleAspectFit
        self.iconView.isUserInteractionEnabled = false
        self.titleView.font = Font.semibold(12.0)
        self.titleView.textAlignment = .center
        self.titleView.numberOfLines = 2
        self.titleView.isUserInteractionEnabled = false
        self.addSubview(self.iconView)
        self.addSubview(self.titleView)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func update(title: String, theme: PresentationTheme, size: CGSize) {
        self.backgroundColor = theme.list.itemBlocksBackgroundColor
        let configuration = UIImage.SymbolConfiguration(pointSize: 30.0, weight: .medium)
        self.iconView.image = UIImage(systemName: "gift.fill", withConfiguration: configuration)?.withRenderingMode(.alwaysTemplate)
        self.iconView.tintColor = theme.list.itemSecondaryTextColor
        self.titleView.text = title
        self.titleView.textColor = theme.list.itemPrimaryTextColor
        let iconSide = min(44.0, size.width * 0.4)
        self.iconView.frame = CGRect(x: floor((size.width - iconSide) / 2.0), y: floor(size.height * 0.22), width: iconSide, height: iconSide)
        self.titleView.frame = CGRect(x: 6.0, y: self.iconView.frame.maxY + 6.0, width: size.width - 12.0, height: 32.0)
    }
}

private final class AyuGramNftGridNode: ListViewItemNode {
    private var item: AyuGramNftGridItem?
    private var giftViews: [String: ComponentView<Empty>] = [:]
    private var placeholderViews: [String: AyuGramNftPlaceholderView] = [:]
    private var checkViews: [String: UIImageView] = [:]
    private var badgeViews: [String: UILabel] = [:]
    private var cellFrames: [CGRect] = []
    private var orderedIds: [String] = []
    private var dragId: String?
    private var dragFrom = 0
    private var dragTo = 0
    private var dragOffset = CGPoint()
    private var dragRecognizer: UILongPressGestureRecognizer?
    private let reorderHaptic = UISelectionFeedbackGenerator()

    init() {
        super.init(layerBacked: false)
    }

    override func didLoad() {
        super.didLoad()
        let recognizer = UILongPressGestureRecognizer(target: self, action: #selector(self.dragGesture(_:)))
        recognizer.minimumPressDuration = 0.12
        recognizer.allowableMovement = .greatestFiniteMagnitude
        recognizer.isEnabled = false
        self.view.addGestureRecognizer(recognizer)
        self.dragRecognizer = recognizer
    }

    private func cellView(_ id: String) -> UIView? {
        if let view = self.giftViews[id]?.view {
            return view
        }
        return self.placeholderViews[id]
    }

    private func attachedViews(_ id: String) -> [UIView] {
        var result: [UIView] = []
        if let view = self.checkViews[id] {
            result.append(view)
        }
        if let view = self.badgeViews[id] {
            result.append(view)
        }
        return result
    }

    private func setWiggle(_ view: UIView, on: Bool, index: Int) {
        if on {
            if view.layer.animation(forKey: "ayuWiggle") == nil {
                let animation = CAKeyframeAnimation(keyPath: "transform.rotation.z")
                animation.values = [-0.022, 0.022, -0.022]
                animation.keyTimes = [0.0, 0.5, 1.0]
                animation.duration = 0.28 + Double(index % 3) * 0.02
                animation.repeatCount = .infinity
                animation.timeOffset = Double(index) * 0.07
                animation.isRemovedOnCompletion = false
                view.layer.add(animation, forKey: "ayuWiggle")
            }
        } else {
            view.layer.removeAnimation(forKey: "ayuWiggle")
        }
    }

    private func layoutOrder(_ order: [String], animated: Bool) {
        let apply = {
            for (index, id) in order.enumerated() where index < self.cellFrames.count && id != self.dragId {
                let frame = self.cellFrames[index]
                guard let view = self.cellView(id) else {
                    continue
                }
                let delta = CGPoint(x: frame.midX - view.center.x, y: frame.midY - view.center.y)
                view.center = CGPoint(x: frame.midX, y: frame.midY)
                for attached in self.attachedViews(id) {
                    attached.center = CGPoint(x: attached.center.x + delta.x, y: attached.center.y + delta.y)
                }
            }
        }
        if animated {
            UIView.animate(withDuration: 0.22, delay: 0.0, options: [.curveEaseInOut, .beginFromCurrentState], animations: apply)
        } else {
            apply()
        }
    }

    private func index(at point: CGPoint) -> Int? {
        var best: Int?
        var distance = CGFloat.greatestFiniteMagnitude
        for (index, frame) in self.cellFrames.enumerated() {
            let d = hypot(frame.midX - point.x, frame.midY - point.y)
            if d < distance {
                distance = d
                best = index
            }
        }
        return best
    }

    @objc private func dragGesture(_ recognizer: UILongPressGestureRecognizer) {
        guard let item = self.item, item.isReordering else {
            return
        }
        let point = recognizer.location(in: self.view)
        switch recognizer.state {
        case .began:
            guard let index = self.cellFrames.firstIndex(where: { $0.contains(point) }), index < self.orderedIds.count else {
                recognizer.isEnabled = false
                recognizer.isEnabled = true
                return
            }
            let id = self.orderedIds[index]
            guard let view = self.cellView(id) else {
                return
            }
            self.dragId = id
            self.dragFrom = index
            self.dragTo = index
            self.dragOffset = CGPoint(x: view.center.x - point.x, y: view.center.y - point.y)
            self.setWiggle(view, on: false, index: index)
            self.view.bringSubviewToFront(view)
            for attached in self.attachedViews(id) {
                self.view.bringSubviewToFront(attached)
            }
            self.reorderHaptic.prepare()
            self.reorderHaptic.selectionChanged()
            UIView.animate(withDuration: 0.18, animations: {
                view.transform = CGAffineTransform(scaleX: 1.08, y: 1.08)
                view.alpha = 0.92
            })
        case .changed:
            guard let id = self.dragId, let view = self.cellView(id) else {
                return
            }
            let center = CGPoint(x: point.x + self.dragOffset.x, y: point.y + self.dragOffset.y)
            let delta = CGPoint(x: center.x - view.center.x, y: center.y - view.center.y)
            view.center = center
            for attached in self.attachedViews(id) {
                attached.center = CGPoint(x: attached.center.x + delta.x, y: attached.center.y + delta.y)
            }
            if let target = self.index(at: center), target != self.dragTo {
                self.dragTo = target
                var order = self.orderedIds
                order.remove(at: self.dragFrom)
                order.insert(id, at: target)
                self.reorderHaptic.selectionChanged()
                self.layoutOrder(order, animated: true)
            }
        case .ended, .cancelled, .failed:
            guard let id = self.dragId, let view = self.cellView(id) else {
                return
            }
            let from = self.dragFrom
            let to = self.dragTo
            self.dragId = nil
            if to < self.cellFrames.count {
                let frame = self.cellFrames[to]
                let delta = CGPoint(x: frame.midX - view.center.x, y: frame.midY - view.center.y)
                UIView.animate(withDuration: 0.2, animations: {
                    view.transform = .identity
                    view.alpha = 1.0
                    view.center = CGPoint(x: frame.midX, y: frame.midY)
                    for attached in self.attachedViews(id) {
                        attached.center = CGPoint(x: attached.center.x + delta.x, y: attached.center.y + delta.y)
                    }
                }, completion: { [weak self] _ in
                    guard let self, let item = self.item, item.isReordering else {
                        return
                    }
                    self.setWiggle(view, on: true, index: to)
                })
            }
            if from != to && recognizer.state == .ended {
                var order = self.orderedIds
                order.remove(at: from)
                order.insert(id, at: to)
                self.orderedIds = order
                item.move?(from, to)
            } else {
                self.layoutOrder(self.orderedIds, animated: true)
            }
        default:
            break
        }
    }

    private static func checkImage(color: UIColor) -> UIImage? {
        return generateImage(CGSize(width: 24.0, height: 24.0), rotatedContext: { size, context in
            context.clear(CGRect(origin: CGPoint(), size: size))
            context.setFillColor(UIColor.white.cgColor)
            context.fillEllipse(in: CGRect(origin: CGPoint(), size: size))
            context.setFillColor(color.cgColor)
            context.fillEllipse(in: CGRect(origin: CGPoint(), size: size).insetBy(dx: 2.0, dy: 2.0))
            context.setStrokeColor(UIColor.white.cgColor)
            context.setLineWidth(2.0)
            context.setLineCap(.round)
            context.setLineJoin(.round)
            context.move(to: CGPoint(x: 7.0, y: 12.4))
            context.addLine(to: CGPoint(x: 10.6, y: 16.0))
            context.addLine(to: CGPoint(x: 17.2, y: 8.6))
            context.strokePath()
        })
    }

    private static func ribbon(for gift: StarGift.UniqueGift, hidesText: Bool) -> GiftItemComponent.Ribbon {
        var color: GiftItemComponent.Ribbon.Color = .blue
        for attribute in gift.attributes {
            if case let .backdrop(_, _, innerColor, outerColor, _, _, _) = attribute {
                color = .custom(outerColor, innerColor)
                break
            }
        }
        return GiftItemComponent.Ribbon(text: hidesText ? "" : "#\(gift.number)", font: .monospaced, color: color)
    }

    func update(item: AyuGramNftGridItem, params: ListViewItemLayoutParams, neighbors: ItemListNeighbors, animated: Bool) -> ListViewItemNodeLayout {
        self.item = item
        self.cellFrames = []
        self.orderedIds = item.cells.map { $0.id }
        let reordering = item.isReordering && item.move != nil && item.enabled
        self.dragRecognizer?.isEnabled = reordering
        self.view.disablesInteractiveTransitionGestureRecognizer = reordering
        let theme = item.presentationData.theme
        let strings = item.presentationData.strings
        let sideInset = params.leftInset + 16.0
        let spacing: CGFloat = 10.0
        let gridWidth = max(120.0, params.width - sideInset - params.rightInset - 16.0)
        let cellWidth = floor((gridWidth - spacing * 2.0) / 3.0)
        let usesButton = item.cells.contains(where: { cell in
            switch cell.content {
            case .collection:
                return true
            case let .unique(_, button):
                return button != nil
            case .placeholder:
                return false
            }
        })
        let cellHeight: CGFloat = usesButton ? 154.0 : cellWidth
        let rows = (item.cells.count + 2) / 3
        let contentHeight = rows == 0 ? 0.0 : CGFloat(rows) * cellHeight + CGFloat(rows - 1) * spacing
        var insets = itemListNeighborsGroupedInsets(neighbors, params)
        insets.top = min(insets.top, 8.0)
        insets.bottom = min(insets.bottom, 8.0)
        let transition: ComponentTransition = animated ? .easeInOut(duration: 0.2) : .immediate

        var validIds = Set<String>()
        for (index, cell) in item.cells.enumerated() {
            validIds.insert(cell.id)
            let column = index % 3
            let row = index / 3
            let frame = CGRect(x: sideInset + CGFloat(column) * (cellWidth + spacing), y: CGFloat(row) * (cellHeight + spacing), width: cellWidth, height: cellHeight)
            self.cellFrames.append(frame)
            let action: () -> Void = { [weak self] in
                guard let self, let item = self.item, item.enabled else {
                    return
                }
                item.action(index)
            }

            switch cell.content {
            case let .placeholder(title):
                if let view = self.giftViews.removeValue(forKey: cell.id) {
                    view.view?.removeFromSuperview()
                }
                let placeholder: AyuGramNftPlaceholderView
                if let current = self.placeholderViews[cell.id] {
                    placeholder = current
                } else {
                    placeholder = AyuGramNftPlaceholderView(frame: frame)
                    placeholder.addTarget(self, action: #selector(self.placeholderPressed(_:)), for: .touchUpInside)
                    self.placeholderViews[cell.id] = placeholder
                    self.view.addSubview(placeholder)
                }
                placeholder.tag = index
                placeholder.frame = frame
                placeholder.alpha = item.enabled ? 1.0 : 0.5
                placeholder.update(title: title, theme: theme, size: frame.size)
                if self.dragId == nil {
                    placeholder.transform = .identity
                    placeholder.frame = frame
                }
                placeholder.isUserInteractionEnabled = !reordering
                self.setWiggle(placeholder, on: reordering, index: index)
            case .collection, .unique:
                if let placeholder = self.placeholderViews.removeValue(forKey: cell.id) {
                    placeholder.removeFromSuperview()
                }
                let subject: GiftItemComponent.Subject
                var ribbon: GiftItemComponent.Ribbon?
                let mode: GiftItemComponent.Mode
                switch cell.content {
                case let .collection(gift, count):
                    subject = .starGift(gift: gift, price: count)
                    mode = .generic
                case let .unique(gift, button):
                    subject = .uniqueGift(gift: gift, price: button)
                    ribbon = AyuGramNftGridNode.ribbon(for: gift, hidesText: cell.isChecked)
                    mode = button != nil ? .generic : .profile
                case .placeholder:
                    continue
                }
                let giftView: ComponentView<Empty>
                var giftTransition = transition
                if let current = self.giftViews[cell.id] {
                    giftView = current
                } else {
                    giftView = ComponentView()
                    giftTransition = .immediate
                    self.giftViews[cell.id] = giftView
                }
                let _ = giftView.update(
                    transition: giftTransition,
                    component: AnyComponent(GiftItemComponent(
                        context: item.context,
                        style: .glass,
                        theme: theme,
                        strings: strings,
                        subject: subject,
                        ribbon: ribbon,
                        isSelected: cell.isChecked,
                        isPinned: cell.isPinned,
                        mode: mode,
                        action: action
                    )),
                    environment: {},
                    containerSize: frame.size
                )
                if let view = giftView.view {
                    if view.superview == nil {
                        self.view.addSubview(view)
                    }
                    if self.dragId == nil {
                        view.transform = .identity
                        giftTransition.setFrame(view: view, frame: frame)
                    }
                    view.alpha = item.enabled ? 1.0 : 0.5
                    view.isUserInteractionEnabled = !reordering
                    self.setWiggle(view, on: reordering, index: index)
                }
            }

            if cell.isChecked {
                let checkView: UIImageView
                if let current = self.checkViews[cell.id] {
                    checkView = current
                } else {
                    checkView = UIImageView()
                    checkView.isUserInteractionEnabled = false
                    self.checkViews[cell.id] = checkView
                    if animated {
                        checkView.layer.animateScale(from: 0.1, to: 1.0, duration: 0.25)
                        checkView.layer.animateAlpha(from: 0.0, to: 1.0, duration: 0.2)
                    }
                }
                checkView.image = AyuGramNftGridNode.checkImage(color: theme.list.itemCheckColors.fillColor)
                self.view.addSubview(checkView)
                checkView.frame = CGRect(x: frame.maxX - 24.0 - 6.0, y: frame.minY + 6.0, width: 24.0, height: 24.0)
            } else if let checkView = self.checkViews.removeValue(forKey: cell.id) {
                checkView.removeFromSuperview()
            }

            if let badge = cell.badge, !badge.isEmpty {
                let badgeView: UILabel
                if let current = self.badgeViews[cell.id] {
                    badgeView = current
                } else {
                    badgeView = UILabel()
                    badgeView.isUserInteractionEnabled = false
                    badgeView.font = Font.semibold(11.0)
                    badgeView.textAlignment = .center
                    badgeView.textColor = .white
                    badgeView.clipsToBounds = true
                    self.badgeViews[cell.id] = badgeView
                }
                badgeView.text = badge
                badgeView.backgroundColor = UIColor(white: 0.0, alpha: 0.45)
                self.view.addSubview(badgeView)
                let textWidth = ceil(badgeView.sizeThatFits(CGSize(width: frame.width, height: 20.0)).width)
                let badgeWidth = min(frame.width - 12.0, textWidth + 14.0)
                badgeView.layer.cornerRadius = 9.0
                badgeView.frame = CGRect(x: floor(frame.midX - badgeWidth / 2.0), y: frame.maxY - 18.0 - 7.0, width: badgeWidth, height: 18.0)
            } else if let badgeView = self.badgeViews.removeValue(forKey: cell.id) {
                badgeView.removeFromSuperview()
            }
        }

        for (id, view) in self.giftViews where !validIds.contains(id) {
            view.view?.removeFromSuperview()
            self.giftViews.removeValue(forKey: id)
        }
        for (id, view) in self.placeholderViews where !validIds.contains(id) {
            view.removeFromSuperview()
            self.placeholderViews.removeValue(forKey: id)
        }
        for (id, view) in self.checkViews where !validIds.contains(id) {
            view.removeFromSuperview()
            self.checkViews.removeValue(forKey: id)
        }
        for (id, view) in self.badgeViews where !validIds.contains(id) {
            view.removeFromSuperview()
            self.badgeViews.removeValue(forKey: id)
        }

        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: contentHeight), insets: insets)
    }

    @objc private func placeholderPressed(_ sender: UIButton) {
        guard let item = self.item, item.enabled else {
            return
        }
        item.action(sender.tag)
    }
}
