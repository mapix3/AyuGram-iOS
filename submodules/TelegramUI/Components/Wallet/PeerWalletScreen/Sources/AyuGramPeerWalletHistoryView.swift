import Foundation
import UIKit
import Display
import AccountContext
import ComponentFlow
import MultilineTextComponent
import TelegramPresentationData
import TelegramStringFormatting
import WalletContext
import WalletTransactionItemComponent
import SGStrings

private final class AyuGramTokenIconComponent: Component {
    let symbol: String
    let backgroundColor: UIColor
    let textColor: UIColor

    init(symbol: String, backgroundColor: UIColor, textColor: UIColor) {
        self.symbol = symbol
        self.backgroundColor = backgroundColor
        self.textColor = textColor
    }

    static func ==(lhs: AyuGramTokenIconComponent, rhs: AyuGramTokenIconComponent) -> Bool {
        return lhs.symbol == rhs.symbol && lhs.backgroundColor == rhs.backgroundColor && lhs.textColor == rhs.textColor
    }

    final class View: UIView {
        private let label = UILabel()

        override init(frame: CGRect) {
            super.init(frame: frame)
            self.layer.cornerRadius = 20.0
            self.label.font = Font.semibold(18.0)
            self.label.textAlignment = .center
            self.addSubview(self.label)
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        func update(component: AyuGramTokenIconComponent) -> CGSize {
            let size = CGSize(width: 40.0, height: 40.0)
            self.backgroundColor = component.backgroundColor
            self.label.text = component.symbol
            self.label.textColor = component.textColor
            self.label.frame = CGRect(origin: .zero, size: size)
            return size
        }
    }

    func makeView() -> View {
        return View(frame: .zero)
    }

    func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self)
    }
}

final class AyuGramPeerWalletHistoryView: UIView, UIScrollViewDelegate {
    private final class Row: HighlightTrackingButton {
        let content = ComponentView<Empty>()
        let separator = UIView()
        var action: (() -> Void)?

        override init(frame: CGRect) {
            super.init(frame: frame)
            self.separator.isUserInteractionEnabled = false
            self.addSubview(self.separator)
            self.addTarget(self, action: #selector(self.pressed), for: .touchUpInside)
            self.highligthedChanged = { [weak self] highlighted in
                self?.alpha = highlighted ? 0.55 : 1.0
            }
        }

        required init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }

        @objc private func pressed() {
            self.action?()
        }
    }

    private struct Layout {
        let context: AccountContext
        let theme: PresentationTheme
        let strings: PresentationStrings
        let dateTimeFormat: PresentationDateTimeFormat
        let size: CGSize
    }

    static let minimumHeight: CGFloat = 140.0

    private static let headerHeight: CGFloat = 46.0
    private static let rowHeight: CGFloat = 79.0

    var selected: ((AyuGramWalletHistory.Item) -> Void)?

    private let titleLabel = UILabel()
    private let sourceLabel = UILabel()
    private let headerSeparator = UIView()
    private let scrollView = UIScrollView()
    private let statusLabel = UILabel()
    private let statusButton = UIButton(type: .system)
    private let indicator = UIActivityIndicatorView(style: .medium)

    private var layout: Layout?
    private var history: AyuGramWalletHistory?
    private var offsets: [CGFloat] = [0.0]
    private var rows: [String: Row] = [:]
    private var isActive = false
    private var isCheckScheduled = false
    private var isUpdatingLayout = false

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.clipsToBounds = true
        self.layer.cornerRadius = 26.0
        self.layer.cornerCurve = .continuous
        self.titleLabel.font = Font.semibold(17.0)
        self.titleLabel.accessibilityTraits = .header
        self.sourceLabel.font = Font.regular(13.0)
        self.sourceLabel.textAlignment = .right
        self.statusLabel.font = Font.regular(13.0)
        self.statusLabel.textAlignment = .center
        self.statusLabel.numberOfLines = 0
        self.statusButton.titleLabel?.font = Font.regular(17.0)
        self.statusButton.addTarget(self, action: #selector(self.statusPressed), for: .touchUpInside)
        self.scrollView.delegate = self
        self.scrollView.alwaysBounceVertical = true
        self.scrollView.contentInsetAdjustmentBehavior = .never
        self.scrollView.scrollsToTop = false
        self.scrollView.delaysContentTouches = false
        self.addSubview(self.scrollView)
        self.scrollView.addSubview(self.statusLabel)
        self.scrollView.addSubview(self.statusButton)
        self.scrollView.addSubview(self.indicator)
        self.addSubview(self.titleLabel)
        self.addSubview(self.sourceLabel)
        self.addSubview(self.headerSeparator)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    @objc private func statusPressed() {
        self.history?.loadMore()
    }

    func activate() {
        guard !self.isActive else {
            return
        }
        self.isActive = true
        self.scheduleCheck()
    }

    func scrollViewDidScroll(_ scrollView: UIScrollView) {
        guard !self.isUpdatingLayout else {
            return
        }
        self.updateRows()
        self.updateHeader()
        self.loadMoreIfNeeded(isScrolling: true)
    }

    private func updateHeader() {
        self.headerSeparator.alpha = min(1.0, max(0.0, self.scrollView.contentOffset.y / 8.0))
    }

    private func scheduleCheck() {
        guard !self.isCheckScheduled else {
            return
        }
        self.isCheckScheduled = true
        DispatchQueue.main.async { [weak self] in
            guard let self else {
                return
            }
            self.isCheckScheduled = false
            self.loadMoreIfNeeded(isScrolling: false)
        }
    }

    private func loadMoreIfNeeded(isScrolling: Bool) {
        guard self.isActive, let history = self.history, history.status == .idle, !history.isPaused else {
            return
        }
        guard self.scrollView.contentOffset.y + self.scrollView.bounds.height + (isScrolling ? 400.0 : 80.0) > (self.offsets.last ?? 0.0) else {
            return
        }
        history.loadMore()
    }

    func update(context: AccountContext, theme: PresentationTheme, strings: PresentationStrings, dateTimeFormat: PresentationDateTimeFormat, history: AyuGramWalletHistory, size: CGSize) {
        self.isUpdatingLayout = true
        defer {
            self.isUpdatingLayout = false
        }
        let locale = strings.baseLanguageCode
        if self.history !== history {
            self.history = history
            self.scrollView.contentOffset = .zero
        }
        self.layout = Layout(context: context, theme: theme, strings: strings, dateTimeFormat: dateTimeFormat, size: size)

        self.backgroundColor = theme.list.itemBlocksBackgroundColor
        self.headerSeparator.backgroundColor = theme.list.itemBlocksSeparatorColor
        self.titleLabel.textColor = theme.list.itemPrimaryTextColor
        self.titleLabel.text = strings.Wallet_Transactions
        self.sourceLabel.textColor = theme.list.itemSecondaryTextColor
        self.sourceLabel.text = history.isPublicNode ? AyuGramWalletHistory.publicNodeName : nil
        self.statusLabel.textColor = theme.list.freeTextColor
        self.statusButton.setTitleColor(theme.list.itemAccentColor, for: .normal)
        self.indicator.color = theme.list.itemSecondaryTextColor

        let headerHeight = AyuGramPeerWalletHistoryView.headerHeight
        let sourceSize = self.sourceLabel.sizeThatFits(CGSize(width: size.width * 0.5, height: headerHeight))
        self.titleLabel.frame = CGRect(x: 16.0, y: 0.0, width: max(1.0, size.width - 40.0 - sourceSize.width), height: headerHeight)
        self.sourceLabel.frame = CGRect(x: size.width - 16.0 - sourceSize.width, y: 0.0, width: sourceSize.width, height: headerHeight)
        self.headerSeparator.frame = CGRect(x: 0.0, y: headerHeight - UIScreenPixel, width: size.width, height: UIScreenPixel)
        self.scrollView.frame = CGRect(x: 0.0, y: headerHeight, width: size.width, height: max(0.0, size.height - headerHeight))

        self.offsets = [0.0]
        for item in history.items {
            let height = AyuGramPeerWalletHistoryView.rowHeight + (item.transaction.collectible == nil ? 0.0 : WalletTransactionItemComponent.collectibleRowExtraHeight)
            self.offsets.append((self.offsets.last ?? 0.0) + height)
        }

        var contentHeight = self.offsets.last ?? 0.0
        var status: String?
        var button: String?
        var isLoading = false
        switch history.status {
        case .loading:
            isLoading = true
        case .failed:
            status = i18n("Ayu.WalletHistory.Failed", locale)
            button = i18n("Ayu.WalletHistory.Retry", locale)
        case .idle:
            if history.isPaused {
                status = i18n("Ayu.WalletHistory.Paused", locale)
                button = i18n("Ayu.WalletHistory.More", locale)
            } else {
                isLoading = true
            }
        case .finished:
            var parts: [String] = []
            if history.items.isEmpty {
                parts.append(i18n("Ayu.WalletHistory.Empty", locale))
            }
            if history.hasHidden {
                parts.append(strings.Wallet_HiddenTransactions(formatTonAmountText(10_000_000, dateTimeFormat: dateTimeFormat, formatString: strings.Currency_Grams)).string)
            }
            if history.isPublicNode {
                parts.append(i18n("Ayu.WalletHistory.Public", locale, AyuGramWalletHistory.publicNodeName))
            }
            status = parts.isEmpty ? nil : parts.joined(separator: "\n\n")
        }
        self.indicator.isHidden = !isLoading
        if isLoading {
            self.indicator.startAnimating()
            let side = self.indicator.intrinsicContentSize
            let height = history.items.isEmpty ? max(60.0, self.scrollView.bounds.height) : 60.0
            self.indicator.frame = CGRect(x: floor((size.width - side.width) * 0.5), y: contentHeight + floor((height - side.height) * 0.5), width: side.width, height: side.height)
            contentHeight += height
        } else {
            self.indicator.stopAnimating()
        }
        self.statusLabel.isHidden = status == nil
        self.statusLabel.text = status
        if status != nil {
            let textSize = self.statusLabel.sizeThatFits(CGSize(width: max(1.0, size.width - 48.0), height: .greatestFiniteMagnitude))
            let buttonHeight: CGFloat = button == nil ? 0.0 : 44.0
            let blockHeight = textSize.height + buttonHeight
            let top = history.items.isEmpty ? max(16.0, floor((self.scrollView.bounds.height - blockHeight) * 0.5)) : contentHeight + 14.0
            self.statusLabel.frame = CGRect(x: 24.0, y: top, width: max(1.0, size.width - 48.0), height: textSize.height)
            contentHeight = top + textSize.height + (button == nil ? 16.0 : 0.0)
        }
        self.statusButton.isHidden = button == nil
        if let button {
            self.statusButton.setTitle(button, for: .normal)
            self.statusButton.frame = CGRect(x: 24.0, y: contentHeight, width: max(1.0, size.width - 48.0), height: 44.0)
            contentHeight += 44.0
        }
        self.scrollView.contentSize = CGSize(width: size.width, height: contentHeight)
        self.updateRows()
        self.updateHeader()
        self.scheduleCheck()
    }

    private func updateRows() {
        guard let layout = self.layout, let history = self.history else {
            return
        }
        let visible = (self.scrollView.contentOffset.y - 120.0) ... (self.scrollView.contentOffset.y + self.scrollView.bounds.height + 120.0)
        var used = Set<String>()
        for (index, item) in history.items.enumerated() where index + 1 < self.offsets.count {
            let top = self.offsets[index]
            let height = self.offsets[index + 1] - top
            if top > visible.upperBound {
                break
            }
            if top + height < visible.lowerBound {
                continue
            }
            let id = item.transaction.id
            used.insert(id)
            let row: Row
            if let current = self.rows[id] {
                row = current
            } else {
                row = Row(frame: .zero)
                self.rows[id] = row
                self.scrollView.insertSubview(row, at: 0)
            }
            row.frame = CGRect(x: 0.0, y: top, width: layout.size.width, height: height)
            row.separator.backgroundColor = layout.theme.list.itemBlocksSeparatorColor
            row.separator.frame = CGRect(x: 68.0, y: height - UIScreenPixel, width: max(0.0, layout.size.width - 68.0), height: UIScreenPixel)
            row.action = { [weak self] in
                self?.selected?(item)
            }
            let contentSize = CGSize(width: max(1.0, layout.size.width - 32.0), height: height)
            let size = row.content.update(transition: .immediate, component: AnyComponent(self.component(item, layout: layout)), environment: {}, containerSize: contentSize)
            if let view = row.content.view {
                if view.superview == nil {
                    view.isUserInteractionEnabled = false
                    row.addSubview(view)
                }
                view.frame = CGRect(origin: CGPoint(x: 16.0, y: 9.0), size: size)
            }
            row.accessibilityLabel = [self.peerTitle(item.transaction), self.date(item.transaction, layout: layout)].joined(separator: ", ")
        }
        for (id, row) in self.rows where !used.contains(id) {
            row.removeFromSuperview()
            self.rows.removeValue(forKey: id)
        }
    }

    private func component(_ item: AyuGramWalletHistory.Item, layout: Layout) -> WalletTransactionItemComponent {
        guard let token = item.token else {
            return WalletTransactionItemComponent(
                context: layout.context,
                theme: layout.theme,
                strings: layout.strings,
                dateTimeFormat: layout.dateTimeFormat,
                transaction: item.transaction
            )
        }
        let locale = layout.strings.baseLanguageCode
        let isIncoming = item.transaction.direction == .incoming
        let list = layout.theme.list
        func text(_ string: String, font: UIFont, color: UIColor) -> AnyComponent<Empty> {
            return AnyComponent(MultilineTextComponent(text: .plain(NSAttributedString(string: string, font: font, textColor: color)), maximumNumberOfLines: 1))
        }
        let amount: String
        if let symbol = token.symbol {
            let value = token.amount.map { $0.replacingOccurrences(of: ".", with: layout.dateTimeFormat.decimalSeparator) + " " } ?? ""
            amount = (isIncoming ? "+" : "–") + value + symbol
        } else {
            amount = token.isLoading ? "…" : i18n(token.isFailed ? "Ayu.WalletHistory.TokenFailed" : "Ayu.WalletHistory.UnknownToken", locale)
        }
        return WalletTransactionItemComponent(
            context: layout.context,
            theme: layout.theme,
            strings: layout.strings,
            dateTimeFormat: layout.dateTimeFormat,
            content: WalletTransactionItemComponent.Content(
                avatar: AnyComponent(AyuGramTokenIconComponent(symbol: token.symbol.map { String($0.prefix(1)).uppercased() } ?? "?", backgroundColor: list.itemSecondaryTextColor.withAlphaComponent(0.15), textColor: list.itemSecondaryTextColor)),
                title: text(self.peerTitle(item.transaction), font: Font.semibold(17.0), color: list.itemPrimaryTextColor),
                subtitle: text(isIncoming ? layout.strings.Wallet_Transaction_IncomingTransfer : layout.strings.Wallet_Transaction_OutgoingTransfer, font: Font.regular(15.0), color: list.itemPrimaryTextColor),
                trailingContent: text(amount, font: Font.regular(15.0), color: token.symbol == nil ? list.itemSecondaryTextColor : (isIncoming ? list.itemDisclosureActions.constructive.fillColor : list.itemPrimaryTextColor)),
                additionalContent: text(self.date(item.transaction, layout: layout), font: Font.regular(14.0), color: list.itemSecondaryTextColor),
                minimumHeight: 62.0,
                insets: UIEdgeInsets(top: 2.0, left: 0.0, bottom: 0.0, right: 0.0),
                spacing: 10.0
            )
        )
    }

    private func peerTitle(_ transaction: WalletContext.Transaction) -> String {
        switch transaction.peer {
        case let .user(peer, _, _), let .channel(peer, _, _):
            return peer.debugDisplayTitle
        case let .address(address, domain):
            if let domain, !domain.isEmpty {
                return domain
            }
            return address.count > 12 ? "\(address.prefix(4))…\(address.suffix(4))" : address
        default:
            return ""
        }
    }

    private func date(_ transaction: WalletContext.Transaction, layout: Layout) -> String {
        return stringForMediumDate(timestamp: transaction.timestamp, strings: layout.strings, dateTimeFormat: layout.dateTimeFormat)
    }
}
