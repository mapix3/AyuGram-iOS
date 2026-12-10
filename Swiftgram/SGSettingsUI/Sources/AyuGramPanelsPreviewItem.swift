import UIKit
import Display
import SwiftSignalKit
import TelegramPresentationData
import ItemListUI
import SGSimpleSettings

struct AyuGramPanelsPreviewTab: Equatable {
    let id: String
    let title: String
    let symbol: String
}

final class AyuGramPanelsPreviewItem: ListViewItem, ItemListItem {
    let data: ItemListPresentationData
    let tabs: [AyuGramPanelsPreviewTab]
    let showTitles: Bool
    let wide: Bool
    let search: Bool
    let hidden: Bool
    let heightOffset: CGFloat
    let lift: CGFloat
    let hint: String
    let hiddenText: String
    let tapped: (String) -> Void
    let sectionId: ItemListSectionId
    var isAlwaysPlain: Bool { true }

    init(data: ItemListPresentationData, tabs: [AyuGramPanelsPreviewTab], showTitles: Bool, wide: Bool, search: Bool, hidden: Bool, heightOffset: CGFloat, lift: CGFloat, hint: String, hiddenText: String, tapped: @escaping (String) -> Void, sectionId: ItemListSectionId) {
        self.data = data
        self.tabs = tabs
        self.showTitles = showTitles
        self.wide = wide
        self.search = search
        self.hidden = hidden
        self.heightOffset = heightOffset
        self.lift = lift
        self.hint = hint
        self.hiddenText = hiddenText
        self.tapped = tapped
        self.sectionId = sectionId
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramPanelsPreviewNode()
            let layout = node.update(self, params: params, animated: false)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramPanelsPreviewNode else {
                return
            }
            let layout = node.update(self, params: params, animated: animation.isAnimated)
            completion(layout, { _ in })
        }
    }
}

private final class AyuGramPanelsTabButton: UIControl {
    let id: String
    let icon = UIImageView()
    let label = UILabel()

    init(id: String) {
        self.id = id
        super.init(frame: .zero)
        self.icon.contentMode = .center
        self.label.font = .systemFont(ofSize: 10, weight: .medium)
        self.label.textAlignment = .center
        self.label.adjustsFontSizeToFitWidth = true
        self.label.minimumScaleFactor = 0.7
        self.addSubview(self.icon)
        self.addSubview(self.label)
        self.isAccessibilityElement = true
        self.accessibilityTraits = .button
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isHighlighted: Bool {
        didSet {
            UIView.animate(withDuration: 0.15) {
                self.transform = self.isHighlighted ? CGAffineTransform(scaleX: 0.9, y: 0.9) : .identity
            }
        }
    }
}

private final class AyuGramPanelsPreviewNode: ListViewItemNode {
    private let card = UIView()
    private let screen = UIView()
    private var rows: [UIView] = []
    private let bar = UIView()
    private let barBlur = UIVisualEffectView(effect: UIBlurEffect(style: .systemThinMaterial))
    private let selection = UIView()
    private let searchButton = UIView()
    private let searchBlur = UIVisualEffectView(effect: UIBlurEffect(style: .systemThinMaterial))
    private let searchIcon = UIImageView()
    private let hiddenLabel = UILabel()
    private let hintLabel = UILabel()
    private var buttons: [String: AyuGramPanelsTabButton] = [:]
    private var item: AyuGramPanelsPreviewItem?

    init() {
        super.init(layerBacked: false)
        self.card.clipsToBounds = true
        self.card.layer.cornerRadius = 20
        self.view.addSubview(self.card)
        self.screen.clipsToBounds = true
        self.screen.layer.cornerRadius = 26
        self.screen.layer.borderWidth = 3
        self.card.addSubview(self.screen)
        for _ in 0 ..< 7 {
            let row = UIView()
            row.isUserInteractionEnabled = false
            self.screen.addSubview(row)
            self.rows.append(row)
        }
        self.bar.clipsToBounds = true
        self.barBlur.isUserInteractionEnabled = false
        self.bar.addSubview(self.barBlur)
        self.selection.isUserInteractionEnabled = false
        self.bar.addSubview(self.selection)
        self.screen.addSubview(self.bar)
        self.searchButton.clipsToBounds = true
        self.searchBlur.isUserInteractionEnabled = false
        self.searchButton.addSubview(self.searchBlur)
        self.searchIcon.contentMode = .center
        self.searchButton.addSubview(self.searchIcon)
        self.screen.addSubview(self.searchButton)
        self.hiddenLabel.font = .systemFont(ofSize: 12, weight: .semibold)
        self.hiddenLabel.textAlignment = .center
        self.screen.addSubview(self.hiddenLabel)
        self.hintLabel.font = .systemFont(ofSize: 12)
        self.hintLabel.textAlignment = .center
        self.hintLabel.numberOfLines = 2
        self.card.addSubview(self.hintLabel)
    }

    @objc private func buttonPressed(_ sender: AyuGramPanelsTabButton) {
        self.item?.tapped(sender.id)
    }

    func update(_ item: AyuGramPanelsPreviewItem, params: ListViewItemLayoutParams, animated: Bool) -> ListViewItemNodeLayout {
        self.item = item
        let theme = item.data.theme
        let width = max(200, params.width - params.leftInset - params.rightInset - 32)
        let screenWidth = min(width - 40, 300)
        let screenHeight: CGFloat = 300
        let accent = theme.list.itemAccentColor
        let dark = theme.overallDarkAppearance

        let apply = {
            self.card.backgroundColor = theme.list.blocksBackgroundColor.mixedWith(theme.list.itemBlocksBackgroundColor, alpha: 0.5)
            self.card.frame = CGRect(x: params.leftInset + 16, y: 12, width: width, height: screenHeight + 56)
            self.screen.frame = CGRect(x: floor((width - screenWidth) / 2), y: 14, width: screenWidth, height: screenHeight)
            self.screen.backgroundColor = theme.list.plainBackgroundColor
            self.screen.layer.borderColor = (dark ? UIColor(white: 0.25, alpha: 1) : UIColor(white: 0.12, alpha: 1)).cgColor

            var y: CGFloat = 18
            for (index, row) in self.rows.enumerated() {
                row.subviews.forEach { $0.removeFromSuperview() }
                row.frame = CGRect(x: 12, y: y, width: screenWidth - 24, height: 34)
                let avatar = UIView(frame: CGRect(x: 0, y: 0, width: 34, height: 34))
                avatar.layer.cornerRadius = 17
                let hues: [CGFloat] = [0.58, 0.02, 0.33, 0.78, 0.12, 0.5, 0.9]
                avatar.backgroundColor = UIColor(hue: hues[index % hues.count], saturation: 0.55, brightness: 0.9, alpha: 1)
                row.addSubview(avatar)
                let line1 = UIView(frame: CGRect(x: 44, y: 5, width: (screenWidth - 24 - 44) * (0.45 + CGFloat(index % 3) * 0.12), height: 9))
                line1.layer.cornerRadius = 4.5
                line1.backgroundColor = theme.list.itemPrimaryTextColor.withAlphaComponent(0.28)
                row.addSubview(line1)
                let line2 = UIView(frame: CGRect(x: 44, y: 20, width: (screenWidth - 24 - 44) * (0.7 - CGFloat(index % 2) * 0.15), height: 7))
                line2.layer.cornerRadius = 3.5
                line2.backgroundColor = theme.list.itemSecondaryTextColor.withAlphaComponent(0.22)
                row.addSubview(line2)
                y += 42
            }

            let tabs = item.tabs
            let baseHeight: CGFloat = item.showTitles ? 50 : 40
            let barHeight = baseHeight + item.heightOffset * 0.8
            let searchSide = barHeight
            let side: CGFloat = 10
            let available = screenWidth - side * 2 - (item.search ? searchSide + 6 : 0)
            let fitted = CGFloat(tabs.count) * (item.showTitles ? 58 : 48) + 8
            let barWidth = item.wide ? available : min(available, fitted)
            let barX = item.wide ? side : floor((screenWidth - barWidth - (item.search ? searchSide + 6 : 0)) / 2)
            let bottom: CGFloat = 12 + item.lift * 0.8
            let barY = item.hidden ? screenHeight + 4 : screenHeight - bottom - barHeight
            self.bar.frame = CGRect(x: barX, y: barY, width: barWidth, height: barHeight)
            self.bar.layer.cornerRadius = barHeight / 2
            self.barBlur.frame = self.bar.bounds
            self.bar.layer.borderWidth = 0.5
            self.bar.layer.borderColor = UIColor(white: dark ? 1 : 0, alpha: 0.12).cgColor
            self.bar.alpha = item.hidden ? 0 : 1

            let validIds = Set(tabs.map { $0.id })
            for (id, button) in self.buttons where !validIds.contains(id) {
                button.removeFromSuperview()
                self.buttons.removeValue(forKey: id)
            }
            let itemWidth = tabs.isEmpty ? 0 : (barWidth - 8) / CGFloat(tabs.count)
            for (index, tab) in tabs.enumerated() {
                let button: AyuGramPanelsTabButton
                if let current = self.buttons[tab.id] {
                    button = current
                } else {
                    button = AyuGramPanelsTabButton(id: tab.id)
                    button.addTarget(self, action: #selector(self.buttonPressed(_:)), for: .touchUpInside)
                    self.bar.addSubview(button)
                    self.buttons[tab.id] = button
                }
                let selected = tab.id == AyuGramTabBarLayout.chats
                let color = selected ? accent : theme.list.itemPrimaryTextColor.withAlphaComponent(0.75)
                button.icon.image = UIImage(systemName: tab.symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: item.showTitles ? 17 : 19, weight: .medium))?.withTintColor(color, renderingMode: .alwaysOriginal)
                button.label.text = tab.title
                button.label.textColor = color
                button.label.isHidden = !item.showTitles
                button.accessibilityLabel = tab.title
                let frame = CGRect(x: 4 + CGFloat(index) * itemWidth, y: 4, width: itemWidth, height: barHeight - 8)
                button.frame = frame
                if item.showTitles {
                    let contentTop = floor((frame.height - 38) / 2)
                    button.icon.frame = CGRect(x: 0, y: contentTop, width: frame.width, height: 24)
                    button.label.frame = CGRect(x: 2, y: contentTop + 25, width: frame.width - 4, height: 13)
                } else {
                    button.icon.frame = CGRect(x: 0, y: 0, width: frame.width, height: frame.height)
                }
                if selected {
                    self.selection.frame = frame.insetBy(dx: 1, dy: 0)
                    self.selection.layer.cornerRadius = self.selection.frame.height / 2
                    self.selection.backgroundColor = accent.withAlphaComponent(dark ? 0.22 : 0.14)
                }
            }

            self.searchButton.isHidden = !item.search
            self.searchButton.frame = CGRect(x: barX + barWidth + 6, y: barY, width: searchSide, height: searchSide)
            self.searchButton.layer.cornerRadius = searchSide / 2
            self.searchButton.layer.borderWidth = 0.5
            self.searchButton.layer.borderColor = self.bar.layer.borderColor
            self.searchButton.alpha = item.hidden ? 0 : 1
            self.searchBlur.frame = self.searchButton.bounds
            self.searchIcon.frame = self.searchButton.bounds
            self.searchIcon.image = UIImage(systemName: "magnifyingglass", withConfiguration: UIImage.SymbolConfiguration(pointSize: 17, weight: .medium))?.withTintColor(theme.list.itemPrimaryTextColor.withAlphaComponent(0.75), renderingMode: .alwaysOriginal)

            self.hiddenLabel.text = item.hiddenText
            self.hiddenLabel.textColor = theme.list.itemSecondaryTextColor
            self.hiddenLabel.alpha = item.hidden ? 1 : 0
            self.hiddenLabel.frame = CGRect(x: 0, y: screenHeight - 34, width: screenWidth, height: 20)

            self.hintLabel.text = item.hint
            self.hintLabel.textColor = theme.list.itemSecondaryTextColor
            self.hintLabel.frame = CGRect(x: 12, y: 14 + screenHeight + 6, width: width - 24, height: 32)
        }
        if animated {
            UIView.animate(withDuration: 0.35, delay: 0, usingSpringWithDamping: 0.82, initialSpringVelocity: 0, options: [.beginFromCurrentState, .allowUserInteraction], animations: apply)
        } else {
            apply()
        }
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: screenHeight + 56 + 24), insets: .zero)
    }
}

final class AyuGramPanelsSliderItem: ListViewItem, ItemListItem {
    let data: ItemListPresentationData
    let title: String
    let value: Double
    let range: ClosedRange<Double>
    let unit: String
    let updated: (Double) -> Void
    let sectionId: ItemListSectionId

    init(data: ItemListPresentationData, title: String, value: Double, range: ClosedRange<Double>, unit: String, updated: @escaping (Double) -> Void, sectionId: ItemListSectionId) {
        self.data = data
        self.title = title
        self.value = value
        self.range = range
        self.unit = unit
        self.updated = updated
        self.sectionId = sectionId
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramPanelsSliderNode()
            let layout = node.update(self, params: params, neighbors: neighbors)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramPanelsSliderNode else {
                return
            }
            let layout = node.update(self, params: params, neighbors: neighbors)
            completion(layout, { _ in })
        }
    }
}

private final class AyuGramPanelsSliderNode: ListViewItemNode {
    private let background = UIView()
    private let titleLabel = UILabel()
    private let valueLabel = UILabel()
    private let slider = UISlider()
    private let feedback = UISelectionFeedbackGenerator()
    private var item: AyuGramPanelsSliderItem?
    private var lastStep: Int = -1

    init() {
        super.init(layerBacked: false)
        self.view.addSubview(self.background)
        self.titleLabel.font = .systemFont(ofSize: 17)
        self.valueLabel.font = .monospacedDigitSystemFont(ofSize: 17, weight: .regular)
        self.valueLabel.textAlignment = .right
        self.background.addSubview(self.titleLabel)
        self.background.addSubview(self.valueLabel)
        self.background.addSubview(self.slider)
        self.background.layer.cornerRadius = 26
        self.background.clipsToBounds = true
        self.slider.addTarget(self, action: #selector(self.changed), for: .valueChanged)
        self.slider.addTarget(self, action: #selector(self.ended), for: [.touchUpInside, .touchUpOutside, .touchCancel])
    }

    private func label(_ value: Int, item: AyuGramPanelsSliderItem) -> String {
        return "\(value) \(item.unit)"
    }

    @objc private func changed() {
        guard let item = self.item else {
            return
        }
        let step = Int(Double(self.slider.value).rounded())
        if step != self.lastStep {
            self.lastStep = step
            self.feedback.selectionChanged()
            self.valueLabel.text = self.label(step, item: item)
        }
    }

    @objc private func ended() {
        guard let item = self.item else {
            return
        }
        let step = Double(self.slider.value).rounded()
        self.slider.setValue(Float(step), animated: true)
        item.updated(step)
    }

    func update(_ item: AyuGramPanelsSliderItem, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors) -> ListViewItemNodeLayout {
        self.item = item
        let theme = item.data.theme
        let height: CGFloat = 92
        self.background.frame = CGRect(x: params.leftInset + 16, y: 0, width: params.width - params.leftInset - params.rightInset - 32, height: height)
        self.background.backgroundColor = theme.list.itemBlocksBackgroundColor
        self.titleLabel.text = item.title
        self.titleLabel.textColor = theme.list.itemPrimaryTextColor
        self.valueLabel.textColor = theme.list.itemSecondaryTextColor
        let inner = self.background.bounds.width - 40
        self.titleLabel.frame = CGRect(x: 20, y: 14, width: inner - 80, height: 22)
        self.valueLabel.frame = CGRect(x: 20 + inner - 80, y: 14, width: 80, height: 22)
        self.slider.frame = CGRect(x: 20, y: 46, width: inner, height: 32)
        self.slider.minimumValue = Float(item.range.lowerBound)
        self.slider.maximumValue = Float(item.range.upperBound)
        self.slider.minimumTrackTintColor = theme.list.itemAccentColor
        if !self.slider.isTracking {
            self.slider.value = Float(item.value)
            self.lastStep = Int(item.value)
            self.valueLabel.text = self.label(Int(item.value), item: item)
        }
        self.slider.accessibilityLabel = item.title
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: height + 12), insets: .zero)
    }
}
