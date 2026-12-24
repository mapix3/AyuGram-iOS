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
    let newYear: Bool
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
    let hat = UIImageView()
    let label = UILabel()
    let badge = UILabel()

    init(id: String) {
        self.id = id
        super.init(frame: .zero)
        self.badge.font = ayuUIFont(10, .semibold)
        self.badge.textColor = .white
        self.badge.textAlignment = .center
        self.badge.clipsToBounds = true
        self.badge.isHidden = true
        self.icon.contentMode = .center
        self.label.font = ayuUIFont(10, .medium)
        self.label.textAlignment = .center
        self.label.adjustsFontSizeToFitWidth = true
        self.label.minimumScaleFactor = 0.7
        self.addSubview(self.icon)
        self.addSubview(self.hat)
        self.addSubview(self.label)
        self.addSubview(self.badge)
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

private func ayuPanelsGlassView() -> UIVisualEffectView {
    let effect: UIVisualEffect
    if #available(iOS 26.0, *) {
        let glass = UIGlassEffect(style: .regular)
        glass.isInteractive = false
        effect = glass
    } else {
        effect = UIBlurEffect(style: .systemUltraThinMaterial)
    }
    let view = UIVisualEffectView(effect: effect)
    view.isUserInteractionEnabled = false
    view.clipsToBounds = true
    view.layer.cornerCurve = .continuous
    return view
}

private struct AyuGramPanelsSampleChat {
    let name: String
    let text: String
    let time: String
    let unread: Int
    let hue: CGFloat
}

private let ayuPanelsSampleChats: [AyuGramPanelsSampleChat] = [
    AyuGramPanelsSampleChat(name: "AyuGram", text: "New build is ready 🚀", time: "22:18", unread: 3, hue: 0.74),
    AyuGramPanelsSampleChat(name: "Alex", text: "see you at 8?", time: "21:40", unread: 1, hue: 0.58),
    AyuGramPanelsSampleChat(name: "Design", text: "Photo", time: "20:05", unread: 0, hue: 0.02),
    AyuGramPanelsSampleChat(name: "Mia", text: "haha yes 😂", time: "19:12", unread: 0, hue: 0.9),
    AyuGramPanelsSampleChat(name: "Music", text: "Montagem Gelado", time: "Tue", unread: 12, hue: 0.33),
    AyuGramPanelsSampleChat(name: "Max", text: "ok", time: "Mon", unread: 0, hue: 0.12),
    AyuGramPanelsSampleChat(name: "Saved", text: "link", time: "Sun", unread: 0, hue: 0.5),
    AyuGramPanelsSampleChat(name: "Team", text: "Voice message", time: "Sat", unread: 0, hue: 0.66)
]

private final class AyuGramPanelsChatRow: UIView {
    let avatar = CAGradientLayer()
    let initial = UILabel()
    let name = UILabel()
    let text = UILabel()
    let time = UILabel()
    let badge = UILabel()
    let separator = UIView()

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        self.avatar.startPoint = CGPoint(x: 0.5, y: 0.0)
        self.avatar.endPoint = CGPoint(x: 0.5, y: 1.0)
        self.layer.addSublayer(self.avatar)
        self.initial.font = ayuUIFont(15, .semibold)
        self.initial.textColor = .white
        self.initial.textAlignment = .center
        self.addSubview(self.initial)
        self.name.font = ayuUIFont(13, .semibold)
        self.text.font = ayuUIFont(12)
        self.time.font = ayuUIFont(10)
        self.time.textAlignment = .right
        self.badge.font = ayuUIFont(10, .semibold)
        self.badge.textAlignment = .center
        self.badge.textColor = .white
        self.badge.clipsToBounds = true
        for view in [self.name, self.text, self.time, self.badge, self.separator] {
            self.addSubview(view)
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func apply(_ chat: AyuGramPanelsSampleChat, theme: PresentationTheme, width: CGFloat, last: Bool) {
        let side: CGFloat = 38
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.avatar.frame = CGRect(x: 0, y: 6, width: side, height: side)
        self.avatar.cornerRadius = side / 2
        self.avatar.colors = [UIColor(hue: chat.hue, saturation: 0.45, brightness: 1.0, alpha: 1).cgColor, UIColor(hue: chat.hue, saturation: 0.75, brightness: 0.82, alpha: 1).cgColor]
        CATransaction.commit()
        self.initial.text = String(chat.name.prefix(1))
        self.initial.frame = CGRect(x: 0, y: 6, width: side, height: side)
        let textX = side + 10
        self.time.text = chat.time
        self.time.textColor = theme.list.itemSecondaryTextColor
        self.time.frame = CGRect(x: width - 40, y: 8, width: 40, height: 14)
        self.name.text = chat.name
        self.name.textColor = theme.list.itemPrimaryTextColor
        self.name.frame = CGRect(x: textX, y: 7, width: width - textX - 44, height: 17)
        self.text.text = chat.text
        self.text.textColor = theme.list.itemSecondaryTextColor
        self.text.frame = CGRect(x: textX, y: 25, width: width - textX - 30, height: 16)
        self.badge.isHidden = chat.unread == 0
        self.badge.text = "\(chat.unread)"
        self.badge.backgroundColor = theme.list.itemAccentColor
        let badgeWidth = max(17, self.badge.intrinsicContentSize.width + 9)
        self.badge.frame = CGRect(x: width - badgeWidth, y: 25, width: badgeWidth, height: 17)
        self.badge.layer.cornerRadius = 8.5
        self.separator.backgroundColor = theme.list.itemPlainSeparatorColor
        self.separator.isHidden = last
        self.separator.frame = CGRect(x: textX, y: 49.5, width: width - textX, height: 0.5)
    }
}

private final class AyuGramPanelsPreviewNode: ListViewItemNode {
    private let card = UIView()
    private let bezel = UIView()
    private let screen = UIView()
    private let wallpaper = CAGradientLayer()
    private let island = UIView()
    private let clock = UILabel()
    private let statusIcons = UIImageView()
    private let titleLabel = UILabel()
    private let searchField = UIView()
    private let searchFieldIcon = UIImageView()
    private let searchFieldText = UILabel()
    private var rows: [AyuGramPanelsChatRow] = []
    private let bottomFade = CAGradientLayer()
    private let bar = UIView()
    private let barGlass = ayuPanelsGlassView()
    private let selection = UIView()
    private let searchButton = UIView()
    private let searchGlass = ayuPanelsGlassView()
    private let searchIcon = UIImageView()
    private let homeIndicator = UIView()
    private let hiddenLabel = UILabel()
    private let hintLabel = UILabel()
    private var buttons: [String: AyuGramPanelsTabButton] = [:]
    private var item: AyuGramPanelsPreviewItem?

    init() {
        super.init(layerBacked: false)
        self.card.clipsToBounds = true
        self.card.layer.cornerRadius = 26
        self.card.layer.cornerCurve = .continuous
        self.view.addSubview(self.card)
        self.bezel.layer.cornerRadius = 40
        self.bezel.layer.cornerCurve = .continuous
        self.bezel.layer.shadowColor = UIColor.black.cgColor
        self.bezel.layer.shadowOpacity = 0.35
        self.bezel.layer.shadowRadius = 18
        self.bezel.layer.shadowOffset = CGSize(width: 0, height: 8)
        self.card.addSubview(self.bezel)
        self.screen.clipsToBounds = true
        self.screen.layer.cornerRadius = 34
        self.screen.layer.cornerCurve = .continuous
        self.bezel.addSubview(self.screen)
        self.screen.layer.addSublayer(self.wallpaper)
        self.island.backgroundColor = .black
        self.screen.addSubview(self.island)
        self.clock.font = ayuUIFont(12, .semibold)
        self.clock.text = "9:41"
        self.clock.textAlignment = .center
        self.screen.addSubview(self.clock)
        self.statusIcons.contentMode = .right
        self.screen.addSubview(self.statusIcons)
        self.titleLabel.font = ayuUIFont(24, .bold)
        self.screen.addSubview(self.titleLabel)
        self.searchField.layer.cornerCurve = .continuous
        self.searchField.addSubview(self.searchFieldIcon)
        self.searchFieldText.font = ayuUIFont(12)
        self.searchField.addSubview(self.searchFieldText)
        self.screen.addSubview(self.searchField)
        for _ in 0 ..< ayuPanelsSampleChats.count {
            let row = AyuGramPanelsChatRow(frame: .zero)
            self.screen.addSubview(row)
            self.rows.append(row)
        }
        self.screen.layer.addSublayer(self.bottomFade)
        self.bar.clipsToBounds = true
        self.bar.layer.cornerCurve = .continuous
        self.bar.addSubview(self.barGlass)
        self.selection.isUserInteractionEnabled = false
        self.selection.layer.cornerCurve = .continuous
        self.bar.addSubview(self.selection)
        self.screen.addSubview(self.bar)
        self.searchButton.clipsToBounds = true
        self.searchButton.addSubview(self.searchGlass)
        self.searchIcon.contentMode = .center
        self.searchButton.addSubview(self.searchIcon)
        self.screen.addSubview(self.searchButton)
        self.homeIndicator.layer.cornerRadius = 2
        self.screen.addSubview(self.homeIndicator)
        self.hiddenLabel.font = ayuUIFont(12, .semibold)
        self.hiddenLabel.textAlignment = .center
        self.hiddenLabel.clipsToBounds = true
        self.screen.addSubview(self.hiddenLabel)
        self.hintLabel.font = ayuUIFont(12)
        self.hintLabel.textAlignment = .center
        self.hintLabel.numberOfLines = 2
        self.card.addSubview(self.hintLabel)
    }

    @objc private func buttonPressed(_ sender: AyuGramPanelsTabButton) {
        UISelectionFeedbackGenerator().selectionChanged()
        self.item?.tapped(sender.id)
    }

    func update(_ item: AyuGramPanelsPreviewItem, params: ListViewItemLayoutParams, animated: Bool) -> ListViewItemNodeLayout {
        self.item = item
        let theme = item.data.theme
        let width = max(200, params.width - params.leftInset - params.rightInset - 32)
        let screenWidth = min(width - 48, 300)
        let screenHeight: CGFloat = 360
        let bezelInset: CGFloat = 6
        let accent = theme.list.itemAccentColor
        let dark = theme.overallDarkAppearance
        let primary = theme.list.itemPrimaryTextColor
        let cardHeight = screenHeight + bezelInset * 2 + 24 + 44

        let apply = {
            self.card.backgroundColor = theme.list.itemBlocksBackgroundColor
            self.card.frame = CGRect(x: params.leftInset + 16, y: 12, width: width, height: cardHeight)
            self.bezel.frame = CGRect(x: floor((width - screenWidth) / 2) - bezelInset, y: 18, width: screenWidth + bezelInset * 2, height: screenHeight + bezelInset * 2)
            self.bezel.backgroundColor = dark ? UIColor(white: 0.16, alpha: 1) : UIColor(white: 0.1, alpha: 1)
            self.screen.frame = CGRect(x: bezelInset, y: bezelInset, width: screenWidth, height: screenHeight)
            let base = theme.list.plainBackgroundColor
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            self.wallpaper.frame = self.screen.bounds
            self.wallpaper.colors = [accent.withAlphaComponent(dark ? 0.18 : 0.1).cgColor, base.cgColor, base.cgColor]
            self.wallpaper.locations = [0.0, 0.35, 1.0]
            self.bottomFade.colors = [base.withAlphaComponent(0.0).cgColor, base.withAlphaComponent(0.85).cgColor]
            CATransaction.commit()

            self.island.frame = CGRect(x: (screenWidth - 74) / 2, y: 9, width: 74, height: 21)
            self.island.layer.cornerRadius = 10.5
            self.clock.textColor = primary
            self.clock.frame = CGRect(x: 14, y: 11, width: 50, height: 17)
            self.statusIcons.image = UIImage(systemName: "wifi", withConfiguration: UIImage.SymbolConfiguration(pointSize: 10, weight: .semibold))?.withTintColor(primary, renderingMode: .alwaysOriginal)
            self.statusIcons.frame = CGRect(x: screenWidth - 70, y: 11, width: 38, height: 17)

            let chatsTitle = item.tabs.first(where: { $0.id == AyuGramTabBarLayout.chats })?.title ?? "Chats"
            self.titleLabel.text = chatsTitle
            self.titleLabel.textColor = primary
            self.titleLabel.frame = CGRect(x: 16, y: 40, width: screenWidth - 32, height: 30)
            self.searchField.frame = CGRect(x: 14, y: 76, width: screenWidth - 28, height: 30)
            self.searchField.layer.cornerRadius = 15
            self.searchField.backgroundColor = primary.withAlphaComponent(dark ? 0.1 : 0.06)
            self.searchFieldIcon.image = UIImage(systemName: "magnifyingglass", withConfiguration: UIImage.SymbolConfiguration(pointSize: 11, weight: .medium))?.withTintColor(theme.list.itemSecondaryTextColor, renderingMode: .alwaysOriginal)
            self.searchFieldIcon.frame = CGRect(x: 10, y: 8, width: 14, height: 14)
            self.searchFieldText.text = item.data.strings.Common_Search
            self.searchFieldText.textColor = theme.list.itemSecondaryTextColor
            self.searchFieldText.frame = CGRect(x: 28, y: 7, width: screenWidth - 70, height: 16)

            var y: CGFloat = 114
            for (index, row) in self.rows.enumerated() {
                row.frame = CGRect(x: 14, y: y, width: screenWidth - 28, height: 50)
                row.apply(ayuPanelsSampleChats[index], theme: theme, width: screenWidth - 28, last: index == self.rows.count - 1)
                y += 50
            }

            let tabs = item.tabs
            let baseHeight: CGFloat = item.showTitles ? 52 : 42
            let barHeight = baseHeight + item.heightOffset * 0.8
            let searchSide = barHeight
            let side: CGFloat = 12
            let gap: CGFloat = 7
            let available = screenWidth - side * 2 - (item.search ? searchSide + gap : 0)
            let fitted = CGFloat(tabs.count) * (item.showTitles ? 60 : 50) + 8
            let barWidth = item.wide ? available : min(available, fitted)
            let groupWidth = barWidth + (item.search ? searchSide + gap : 0)
            let barX = item.wide ? side : floor((screenWidth - groupWidth) / 2)
            let bottom: CGFloat = 16 + item.lift * 0.8
            let barY = item.hidden ? screenHeight + 8 : screenHeight - bottom - barHeight
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            let fadeTop = item.hidden ? screenHeight : barY - 24
            self.bottomFade.frame = CGRect(x: 0, y: fadeTop, width: screenWidth, height: screenHeight - fadeTop)
            CATransaction.commit()
            self.bar.frame = CGRect(x: barX, y: barY, width: barWidth, height: barHeight)
            self.bar.layer.cornerRadius = barHeight / 2
            self.barGlass.frame = self.bar.bounds
            self.barGlass.layer.cornerRadius = barHeight / 2
            self.bar.layer.borderWidth = 0.5
            self.bar.layer.borderColor = UIColor(white: dark ? 1 : 0, alpha: dark ? 0.14 : 0.08).cgColor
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
                let color = selected ? accent : primary.withAlphaComponent(0.85)
                let symbolImage = UIImage(systemName: tab.symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: item.showTitles ? 18 : 20, weight: .semibold))
                button.icon.image = ((tab.newYear ? AyuGramNewYearIcons.image(id: tab.id) : nil) ?? symbolImage)?.withTintColor(color, renderingMode: .alwaysOriginal)
                button.label.text = tab.title
                button.label.textColor = color
                button.label.font = ayuUIFont(10, selected ? .semibold : .medium)
                button.label.isHidden = !item.showTitles
                button.accessibilityLabel = tab.title
                button.badge.isHidden = tab.id != AyuGramTabBarLayout.chats
                button.badge.text = "16"
                let frame = CGRect(x: 4 + CGFloat(index) * itemWidth, y: 4, width: itemWidth, height: barHeight - 8)
                button.frame = frame
                let iconHeight: CGFloat = 24
                if item.showTitles {
                    let contentTop = floor((frame.height - 38) / 2)
                    button.icon.frame = CGRect(x: 0, y: contentTop, width: frame.width, height: iconHeight)
                    button.label.frame = CGRect(x: 2, y: contentTop + 25, width: frame.width - 4, height: 13)
                } else {
                    button.icon.frame = CGRect(x: 0, y: 0, width: frame.width, height: frame.height)
                }
                button.hat.image = tab.newYear && AyuGramNewYearIcons.showsHat(id: tab.id) ? AyuGramNewYearIcons.hatImage(dark: dark) : nil
                button.hat.frame = AyuGramNewYearIcons.hatFrame(iconCenter: CGPoint(x: button.icon.frame.midX, y: button.icon.frame.midY), scale: item.showTitles ? 0.85 : 0.95)
                let badgeWidth = max(17, button.badge.intrinsicContentSize.width + 8)
                button.badge.frame = CGRect(x: frame.width / 2 + 4, y: button.icon.frame.midY - 15, width: badgeWidth, height: 17)
                button.badge.layer.cornerRadius = 8.5
                button.badge.backgroundColor = UIColor(red: 1.0, green: 0.27, blue: 0.23, alpha: 1)
                if selected {
                    self.selection.frame = frame
                    self.selection.layer.cornerRadius = frame.height / 2
                    self.selection.backgroundColor = primary.withAlphaComponent(dark ? 0.12 : 0.07)
                }
            }

            self.searchButton.isHidden = !item.search
            self.searchButton.frame = CGRect(x: barX + barWidth + gap, y: barY, width: searchSide, height: searchSide)
            self.searchButton.layer.cornerRadius = searchSide / 2
            self.searchButton.layer.borderWidth = 0.5
            self.searchButton.layer.borderColor = self.bar.layer.borderColor
            self.searchButton.alpha = item.hidden ? 0 : 1
            self.searchGlass.frame = self.searchButton.bounds
            self.searchGlass.layer.cornerRadius = searchSide / 2
            self.searchIcon.frame = self.searchButton.bounds
            self.searchIcon.image = UIImage(systemName: "magnifyingglass", withConfiguration: UIImage.SymbolConfiguration(pointSize: 18, weight: .semibold))?.withTintColor(primary.withAlphaComponent(0.85), renderingMode: .alwaysOriginal)

            self.homeIndicator.backgroundColor = primary.withAlphaComponent(0.85)
            self.homeIndicator.frame = CGRect(x: (screenWidth - 100) / 2, y: screenHeight - 7, width: 100, height: 4)

            self.hiddenLabel.text = item.hiddenText
            self.hiddenLabel.textColor = theme.list.itemSecondaryTextColor
            self.hiddenLabel.backgroundColor = primary.withAlphaComponent(dark ? 0.1 : 0.06)
            self.hiddenLabel.alpha = item.hidden ? 1 : 0
            let hiddenWidth = min(screenWidth - 40, self.hiddenLabel.intrinsicContentSize.width + 28)
            self.hiddenLabel.frame = CGRect(x: (screenWidth - hiddenWidth) / 2, y: screenHeight - 46, width: hiddenWidth, height: 26)
            self.hiddenLabel.layer.cornerRadius = 13

            self.hintLabel.text = item.hint
            self.hintLabel.textColor = theme.list.itemSecondaryTextColor
            self.hintLabel.frame = CGRect(x: 14, y: self.bezel.frame.maxY + 10, width: width - 28, height: 32)
        }
        if animated {
            UIView.animate(withDuration: 0.4, delay: 0, usingSpringWithDamping: 0.8, initialSpringVelocity: 0, options: [.beginFromCurrentState, .allowUserInteraction], animations: apply)
        } else {
            apply()
        }
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: cardHeight + 24), insets: .zero)
    }
}

final class AyuGramPanelsSliderItem: ListViewItem, ItemListTitledItem {
    let data: ItemListPresentationData
    let title: String
    let value: Double
    let range: ClosedRange<Double>
    let unit: String
    let updated: (Double) -> Void
    let sectionId: ItemListSectionId

    var focusTitle: String {
        return self.title
    }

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

private final class AyuGramPanelsSliderNode: ListViewItemNode, ItemListItemNode {
    private let background = UIView()
    private let titleLabel = UILabel()
    private let valueLabel = UILabel()
    private let slider = UISlider()
    private let feedback = UISelectionFeedbackGenerator()
    private var item: AyuGramPanelsSliderItem?
    private var lastStep: Int = -1

    var tag: ItemListItemTag? {
        return nil
    }

    init() {
        super.init(layerBacked: false)
        self.view.addSubview(self.background)
        self.titleLabel.font = ayuUIFont(17)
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

    func displayHighlight() {
        guard let theme = self.item?.data.theme else {
            return
        }
        self.background.backgroundColor = theme.list.itemHighlightedBackgroundColor
        UIView.animate(withDuration: 0.3, delay: 1.2, options: [.allowUserInteraction], animations: { [weak self] in
            self?.background.backgroundColor = theme.list.itemBlocksBackgroundColor
        })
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
