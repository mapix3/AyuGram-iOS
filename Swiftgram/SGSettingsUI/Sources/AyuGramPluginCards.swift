import Foundation
import UIKit
import AsyncDisplayKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData

struct AyuGramPluginCard {
    enum Style {
        case alert
        case sheet
        case spinner
        case loading
    }

    struct Button {
        let id: Int64
        let title: String
        var isEnabled = true
        var isHidden = false
        var color: UIColor?
        var isRed = false
    }

    struct Row {
        let title: String
        var icon: [String: Any]?
        var isRed = false
    }

    var style = Style.alert
    var title = ""
    var text = ""
    var spans: [[String: Any]] = []
    var buttons: [Button] = []
    var rows: [Row] = []
    var isCancelable = true
    var closesOutside = true
    var progress: Int?
    var top: [String: Any]?
    var topColor: UIColor?
    var height: CGFloat?

    init() {
    }

    init(_ options: [String: Any]) {
        switch options.text("style") ?? "" {
        case "sheet":
            self.style = .sheet
        case "spinner":
            self.style = .spinner
        case "loading":
            self.style = .loading
        default:
            self.style = .alert
        }
        self.rows = (options["items"] as? [[String: Any]] ?? []).prefix(200).map { Row(title: $0.text("text") ?? "", icon: $0["icon"] as? [String: Any]) }
        if let top = options["top"] as? [String: Any] {
            self.top = top["image"] as? [String: Any]
            self.topColor = (top.number("color") ?? 0) == 0 ? nil : AyuGramPluginPalette.color(top["color"])
        }
        self.height = options.real("height").map { CGFloat($0) }.flatMap { $0 > 0.0 ? min(2000.0, $0) : nil }
        self.merge(options)
    }

    init(dialog options: [String: Any]) {
        let titles = options["buttons"] as? [String] ?? []
        let red = Set((options["destructive"] as? [Any] ?? []).compactMap { ($0 as? NSNumber)?.intValue })
        let icons = options["icons"] as? [String] ?? []
        let isSheet = options.flag("sheet")
        self.style = isSheet ? .sheet : .alert
        self.merge(options.filter { ["title", "text", "cancel"].contains($0.key) })
        if isSheet || titles.count > 4 {
            self.rows = titles.enumerated().map { index, title in
                let icon = index < icons.count && !icons[index].isEmpty ? ["icon": icons[index]] : nil
                return Row(title: title, icon: icon, isRed: red.contains(index))
            }
        } else {
            self.buttons = titles.enumerated().map { index, title in
                return Button(id: Int64(index), title: title, isRed: red.contains(index))
            }
        }
    }

    mutating func merge(_ values: [String: Any]) {
        if let title = values["title"] as? String {
            self.title = String(title.prefix(300))
        }
        if let text = values["text"] as? String {
            self.text = String(text.prefix(8000))
            self.spans = values["spans"] as? [[String: Any]] ?? []
        }
        if let buttons = values["buttons"] as? [[String: Any]] {
            self.buttons = buttons.prefix(6).map { value in
                var button = Button(id: value.number("id") ?? 0, title: String((value.text("text") ?? "").prefix(80)))
                button.isEnabled = value["enabled"] == nil || value.flag("enabled")
                button.isHidden = value.flag("hidden")
                button.color = AyuGramPluginPalette.color(value["color"])
                button.isRed = value.flag("red")
                return button
            }
        }
        if values["cancel"] is NSNumber {
            self.isCancelable = values.flag("cancel")
        }
        if values["outside"] is NSNumber {
            self.closesOutside = values.flag("outside")
        }
        if let progress = values.number("progress") {
            self.progress = Int(max(0, min(100, progress)))
        }
    }
}

final class AyuGramPluginOwnerLabel: UIView {
    private let icon = UIImageView()
    private let label = UILabel()

    init(name: String) {
        super.init(frame: CGRect())
        self.isUserInteractionEnabled = false
        self.icon.contentMode = .center
        self.icon.image = UIImage(systemName: "puzzlepiece.extension.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 10.0, weight: .semibold))?.withRenderingMode(.alwaysTemplate)
        self.label.font = UIFont.systemFont(ofSize: 12.0, weight: .medium)
        self.label.lineBreakMode = .byTruncatingTail
        self.label.text = name
        self.addSubview(self.icon)
        self.addSubview(self.label)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func apply(_ palette: AyuGramPluginPalette) {
        self.icon.tintColor = palette.secondary
        self.label.textColor = palette.secondary
    }

    func width(_ limit: CGFloat) -> CGFloat {
        return min(limit, 18.0 + self.label.sizeThatFits(CGSize(width: limit, height: 20.0)).width.rounded(.up))
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.icon.frame = CGRect(x: 0.0, y: 0.0, width: 14.0, height: self.bounds.height)
        self.label.frame = CGRect(x: 18.0, y: 0.0, width: max(0.0, self.bounds.width - 18.0), height: self.bounds.height)
    }
}

private final class AyuGramPluginCardRow: UIControl {
    private let icon = UIImageView()
    private let label = UILabel()
    private let hasIcon: Bool

    init(row: AyuGramPluginCard.Row, runtime: AyuGramPythonRuntime, palette: AyuGramPluginPalette) {
        self.hasIcon = row.icon != nil
        super.init(frame: CGRect())
        let color = row.isRed ? palette.destructive : palette.text
        self.label.text = row.title
        self.label.font = UIFont.systemFont(ofSize: 17.0)
        self.label.textColor = color
        self.label.numberOfLines = 2
        self.icon.contentMode = .center
        self.icon.tintColor = row.isRed ? palette.destructive : palette.secondary
        self.addSubview(self.icon)
        self.addSubview(self.label)
        self.isAccessibilityElement = true
        self.accessibilityLabel = row.title
        self.accessibilityTraits = .button
        if let value = row.icon {
            AyuGramPluginPictures.load(value, runtime: runtime, size: 19.0, movesStickers: true, completion: { [weak self] picture in
                guard let self, let picture else {
                    return
                }
                picture.show(in: self.icon, tint: nil, fallback: row.isRed ? palette.destructive : palette.secondary)
                self.icon.contentMode = picture.isSymbol ? .center : .scaleAspectFit
            })
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isHighlighted: Bool {
        didSet {
            self.alpha = self.isHighlighted ? 0.5 : 1.0
        }
    }

    func height(_ width: CGFloat) -> CGFloat {
        return max(50.0, self.label.sizeThatFits(CGSize(width: max(1.0, width - (self.hasIcon ? 76.0 : 40.0)), height: 100.0)).height + 22.0)
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.icon.frame = CGRect(x: 18.0, y: (self.bounds.height - 28.0) / 2.0, width: 28.0, height: 28.0)
        let left: CGFloat = self.hasIcon ? 58.0 : 20.0
        self.label.frame = CGRect(x: left, y: 0.0, width: max(0.0, self.bounds.width - left - 18.0), height: self.bounds.height)
    }
}

final class AyuGramPluginCardView: UIView {
    let runtime: AyuGramPythonRuntime
    let canvas: AyuGramPluginCanvas?
    private(set) var card: AyuGramPluginCard
    private(set) var palette: AyuGramPluginPalette
    private let owner: AyuGramPluginOwnerLabel
    private let closeButton = UIButton(type: .system)
    private let scroller = UIScrollView()
    private let topPlate = UIView()
    private let topImage = UIImageView()
    private lazy var titleBlock = AyuGramPluginTextBlock(host: self.scroller)
    private lazy var textBlock = AyuGramPluginTextBlock(host: self.scroller)
    private let spinner = UIActivityIndicatorView(style: .large)
    private let bar = UIProgressView(progressViewStyle: .default)
    private let percent = UILabel()
    private var rows: [AyuGramPluginCardRow] = []
    private var buttons: [UIButton] = []
    private var isForcedClosable = false
    var pressed: ((Int64) -> Void)?
    var picked: ((Int) -> Void)?
    var closed: (() -> Void)?
    var linked: ((NSNumber) -> Void)?

    init(runtime: AyuGramPythonRuntime, card: AyuGramPluginCard, canvas: AyuGramPluginCanvas?, palette: AyuGramPluginPalette) {
        self.runtime = runtime
        self.card = card
        self.canvas = canvas
        self.palette = palette
        self.owner = AyuGramPluginOwnerLabel(name: runtime.info.name)
        super.init(frame: CGRect())
        self.layer.cornerRadius = 26.0
        self.layer.cornerCurve = .continuous
        self.clipsToBounds = true
        self.scroller.contentInsetAdjustmentBehavior = .never
        self.scroller.keyboardDismissMode = .interactive
        self.addSubview(self.scroller)
        self.topPlate.isUserInteractionEnabled = false
        self.topImage.contentMode = .scaleAspectFit
        self.scroller.addSubview(self.topPlate)
        self.scroller.addSubview(self.topImage)
        self.spinner.isUserInteractionEnabled = false
        self.scroller.addSubview(self.spinner)
        self.scroller.addSubview(self.bar)
        self.percent.font = UIFont.monospacedDigitSystemFont(ofSize: 13.0, weight: .regular)
        self.percent.textAlignment = .right
        self.scroller.addSubview(self.percent)
        if let canvas {
            self.scroller.addSubview(canvas)
        }
        self.closeButton.setImage(UIImage(systemName: "xmark", withConfiguration: UIImage.SymbolConfiguration(pointSize: 12.0, weight: .bold)), for: .normal)
        self.closeButton.addTarget(self, action: #selector(self.closePressed), for: .touchUpInside)
        self.titleBlock.runtime = runtime
        self.textBlock.runtime = runtime
        self.addSubview(self.owner)
        self.addSubview(self.closeButton)
        self.rebuild()
        self.loadTop()
        if !card.isCancelable {
            DispatchQueue.main.asyncAfter(deadline: .now() + 6.0, execute: { [weak self] in
                self?.isForcedClosable = true
                self?.refreshClose()
            })
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    @objc private func closePressed() {
        self.closed?()
    }

    @objc private func buttonPressed(_ button: UIButton) {
        self.endEditing(true)
        self.pressed?(Int64(button.tag))
    }

    @objc private func rowPressed(_ row: UIControl) {
        self.picked?(row.tag)
    }

    private func refreshClose() {
        self.closeButton.isHidden = !(self.card.isCancelable || self.isForcedClosable)
    }

    func update(_ values: [String: Any]) {
        self.card.merge(values)
        self.rebuild()
    }

    func repaint(_ palette: AyuGramPluginPalette) {
        self.palette = palette
        self.rebuild()
        self.canvas?.repaint(palette)
    }

    private func loadTop() {
        guard let top = self.card.top else {
            return
        }
        AyuGramPluginPictures.load(top, runtime: self.runtime, size: 44.0, movesStickers: true, completion: { [weak self] picture in
            guard let self, let picture else {
                return
            }
            picture.show(in: self.topImage, tint: nil, fallback: self.card.topColor == nil ? self.palette.accent : .white)
            self.canvas?.needsLayout()
            self.resized?()
        })
    }

    var resized: (() -> Void)?

    private func rebuild() {
        let palette = self.palette
        let card = self.card
        self.backgroundColor = palette.dialog
        self.owner.apply(palette)
        self.closeButton.tintColor = palette.secondary
        self.refreshClose()
        self.topPlate.backgroundColor = card.topColor ?? palette.accent
        self.topPlate.isHidden = card.top == nil || card.topColor == nil
        self.topImage.tintColor = card.topColor == nil ? palette.accent : .white
        let isSheet = card.style == .sheet
        self.titleBlock.set(AyuGramPluginTextStyle(size: isSheet ? 20.0 : 17.0, weight: .semibold, color: palette.text, gravity: isSheet ? 3 : 1).attributed(card.title, spans: [], node: nil, palette: palette), lines: 0, truncation: .byTruncatingTail, isSelectable: false)
        self.textBlock.set(AyuGramPluginTextStyle(size: 15.0, weight: .regular, color: palette.text, gravity: card.text.count > 160 || isSheet ? 3 : 1).attributed(card.text, spans: card.spans, node: nil, palette: palette), lines: 0, truncation: .byWordWrapping, isSelectable: false)
        self.textBlock.clicked = { [weak self] span in
            self?.linked?(span)
        }
        self.spinner.color = palette.secondary
        if card.style == .spinner {
            self.spinner.startAnimating()
        } else {
            self.spinner.stopAnimating()
        }
        self.bar.progressTintColor = palette.accent
        self.bar.trackTintColor = palette.field
        self.bar.isHidden = card.style != .loading
        self.percent.isHidden = card.style != .loading
        self.percent.textColor = palette.secondary
        self.percent.text = String(card.progress ?? 0) + "%"
        self.bar.setProgress(Float(card.progress ?? 0) / 100.0, animated: self.window != nil)
        for row in self.rows {
            row.removeFromSuperview()
        }
        self.rows = card.rows.enumerated().map { index, row in
            let view = AyuGramPluginCardRow(row: row, runtime: self.runtime, palette: palette)
            view.tag = index
            view.addTarget(self, action: #selector(self.rowPressed(_:)), for: .touchUpInside)
            self.scroller.addSubview(view)
            return view
        }
        for button in self.buttons {
            button.removeFromSuperview()
        }
        let visible = card.buttons.filter { !$0.isHidden }
        self.buttons = visible.enumerated().map { index, value in
            let button = UIButton(type: .system)
            button.tag = Int(value.id)
            let isMain = index == 0 && !value.isRed
            let color = value.isRed ? palette.destructive : (value.color ?? palette.accent)
            button.setTitle(value.title, for: .normal)
            button.setTitleColor(isMain ? palette.onAccent : color, for: .normal)
            button.setTitleColor((isMain ? palette.onAccent : color).withAlphaComponent(0.4), for: .disabled)
            button.titleLabel?.font = UIFont.systemFont(ofSize: 17.0, weight: isMain ? .semibold : .medium)
            button.titleLabel?.lineBreakMode = .byTruncatingTail
            button.backgroundColor = isMain ? color : color.withAlphaComponent(0.12)
            button.layer.cornerRadius = 14.0
            button.layer.cornerCurve = .continuous
            button.isEnabled = value.isEnabled
            button.alpha = value.isEnabled ? 1.0 : 0.6
            button.titleLabel?.adjustsFontSizeToFitWidth = true
            button.titleLabel?.minimumScaleFactor = 0.7
            button.addTarget(self, action: #selector(self.buttonPressed(_:)), for: .touchUpInside)
            self.addSubview(button)
            return button
        }
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        guard let pan = gestureRecognizer as? UIPanGestureRecognizer, pan.view === self else {
            return super.gestureRecognizerShouldBegin(gestureRecognizer)
        }
        let speed = pan.velocity(in: self)
        guard speed.y > abs(speed.x) else {
            return false
        }
        if let canvas = self.canvas, canvas.takesDrags(at: pan.location(in: canvas)) {
            return false
        }
        return true
    }

    func fit(width: CGFloat, limit: CGFloat, bottom: CGFloat) -> CGSize {
        let card = self.card
        let isSheet = card.style == .sheet
        let inset: CGFloat = 20.0
        let header: CGFloat = 38.0
        let ownerWidth = self.owner.width(width - 100.0)
        self.owner.frame = CGRect(x: isSheet ? inset : ((width - ownerWidth) / 2.0).rounded(), y: 12.0, width: ownerWidth, height: 18.0)
        self.closeButton.frame = CGRect(x: width - 46.0, y: 0.0, width: 44.0, height: 42.0)
        var footer: CGFloat = bottom
        var arrangement: [(UIButton, CGRect)] = []
        if !self.buttons.isEmpty {
            let isRow = self.buttons.count == 2 && self.buttons.allSatisfy { $0.sizeThatFits(CGSize(width: 1000.0, height: 50.0)).width + 24.0 <= (width - inset * 2.0 - 10.0) / 2.0 }
            if isRow {
                let side = (width - inset * 2.0 - 10.0) / 2.0
                arrangement = [(self.buttons[1], CGRect(x: inset, y: 12.0, width: side, height: 48.0)), (self.buttons[0], CGRect(x: inset + side + 10.0, y: 12.0, width: side, height: 48.0))]
                footer += 12.0 + 48.0 + 18.0
            } else {
                var y: CGFloat = 12.0
                for button in self.buttons {
                    arrangement.append((button, CGRect(x: inset, y: y, width: width - inset * 2.0, height: 48.0)))
                    y += 56.0
                }
                footer += y + 10.0
            }
        } else {
            footer += 12.0
        }
        let available = max(60.0, limit - header - footer)
        var y: CGFloat = 4.0
        if card.top != nil {
            self.topPlate.frame = CGRect(x: 0.0, y: 0.0, width: width, height: 96.0)
            self.topImage.frame = CGRect(x: (width - 64.0) / 2.0, y: 16.0, width: 64.0, height: 64.0)
            y = 108.0
        }
        let content = width - inset * 2.0
        if !card.title.isEmpty {
            let size = self.titleBlock.size(content)
            self.titleBlock.place(CGRect(x: inset, y: y, width: content, height: size.height))
            y += size.height + 8.0
        }
        if !card.text.isEmpty {
            let size = self.textBlock.size(content)
            self.textBlock.place(CGRect(x: inset, y: y, width: content, height: size.height))
            y += size.height + 8.0
        }
        if card.style == .spinner {
            self.spinner.center = CGPoint(x: width / 2.0, y: y + 30.0)
            y += 64.0
        }
        if card.style == .loading {
            self.bar.frame = CGRect(x: inset, y: y + 14.0, width: content - 56.0, height: 4.0)
            self.percent.frame = CGRect(x: width - inset - 50.0, y: y + 6.0, width: 50.0, height: 20.0)
            y += 36.0
        }
        for row in self.rows {
            let height = row.height(width)
            row.frame = CGRect(x: 0.0, y: y, width: width, height: height)
            y += height
        }
        if let canvas = self.canvas {
            let rest = max(120.0, available - y)
            let size = canvas.fit(width: .exact(width), height: card.height.map { .exact(min(rest, $0)) } ?? .atMost(rest))
            canvas.frame = CGRect(x: 0.0, y: y, width: width, height: size.height)
            canvas.arrange()
            y += size.height
        }
        let height = min(available, y)
        self.scroller.frame = CGRect(x: 0.0, y: header, width: width, height: height)
        self.scroller.contentSize = CGSize(width: width, height: y)
        self.scroller.isScrollEnabled = y > height + 0.5
        for (button, frame) in arrangement {
            button.frame = frame.offsetBy(dx: 0.0, dy: header + height)
        }
        return CGSize(width: width, height: header + height + footer)
    }
}

protocol AyuGramPluginSurface: AnyObject {
    var runtime: AyuGramPythonRuntime { get }
    var isPage: Bool { get }
    func update(_ values: [String: Any])
    func close()
}

final class AyuGramPluginCardController: ViewController, AyuGramPluginSurface {
    let runtime: AyuGramPythonRuntime
    let isPage = false
    private let context: AccountContext
    private let cardView: AyuGramPluginCardView
    private let dim = UIView()
    private let platform = UIView()
    private var presentationDataDisposable: Disposable?
    private var currentLayout: ContainerViewLayout?
    private var isShown = false
    private var isClosed = false
    private var drag: CGFloat = 0.0
    var event: ((String, [String: Any]) -> Void)?
    var finished: (() -> Void)?

    init(context: AccountContext, runtime: AyuGramPythonRuntime, card: AyuGramPluginCard, canvas: AyuGramPluginCanvas?, palette: AyuGramPluginPalette) {
        self.context = context
        self.runtime = runtime
        self.cardView = AyuGramPluginCardView(runtime: runtime, card: card, canvas: canvas, palette: palette)
        super.init(navigationBarPresentationData: nil)
        self.statusBar.statusBarStyle = .Ignore
        self.blocksBackgroundWhenInOverlay = true
        canvas?.resized = { [weak self] in
            self?.relayout()
        }
        self.cardView.resized = { [weak self] in
            self?.relayout()
        }
        self.cardView.pressed = { [weak self] id in
            self?.event?("button", ["id": id])
        }
        self.cardView.picked = { [weak self] index in
            self?.event?("item", ["index": index])
        }
        self.cardView.linked = { [weak self] span in
            self?.event?("span", ["span": span])
        }
        self.cardView.closed = { [weak self] in
            self?.cancel()
        }
        self.presentationDataDisposable = (context.sharedContext.presentationData
        |> deliverOnMainQueue).startStrict(next: { [weak self] data in
            self?.cardView.repaint(AyuGramPluginPalette(theme: data.theme))
            self?.relayout()
        })
    }

    required init(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.presentationDataDisposable?.dispose()
    }

    private var isSheet: Bool {
        return self.cardView.card.style == .sheet
    }

    override func loadDisplayNode() {
        self.displayNode = ASDisplayNode()
        self.displayNodeDidLoad()
        self.dim.backgroundColor = UIColor(white: 0.0, alpha: 0.45)
        self.dim.alpha = 0.0
        self.dim.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.outsidePressed)))
        self.displayNode.view.addSubview(self.dim)
        self.platform.addSubview(self.cardView)
        self.displayNode.view.addSubview(self.platform)
        if self.isSheet {
            let pan = UIPanGestureRecognizer(target: self, action: #selector(self.dragged(_:)))
            self.cardView.addGestureRecognizer(pan)
        }
    }

    @objc private func outsidePressed() {
        if self.cardView.card.isCancelable, self.cardView.card.closesOutside {
            self.cancel()
        } else {
            self.cardView.endEditing(true)
        }
    }

    @objc private func dragged(_ recognizer: UIPanGestureRecognizer) {
        guard self.cardView.card.isCancelable else {
            return
        }
        self.drag = max(0.0, recognizer.translation(in: self.displayNode.view).y)
        switch recognizer.state {
        case .changed:
            self.platform.transform = CGAffineTransform(translationX: 0.0, y: self.drag)
        case .ended, .cancelled, .failed:
            if recognizer.state == .ended, self.drag > 90.0 || recognizer.velocity(in: self.displayNode.view).y > 700.0 {
                self.cancel()
            } else {
                UIView.animate(withDuration: 0.25, delay: 0.0, options: [.beginFromCurrentState, .curveEaseOut], animations: {
                    self.platform.transform = .identity
                })
            }
        default:
            break
        }
    }

    private func cancel() {
        guard !self.isClosed else {
            return
        }
        self.event?("dismiss", [:])
        self.close()
    }

    override func containerLayoutUpdated(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        super.containerLayoutUpdated(layout, transition: transition)
        self.currentLayout = layout
        self.arrange(layout, transition: transition)
        if !self.isShown {
            self.isShown = true
            self.appear()
        }
    }

    private func relayout() {
        guard let layout = self.currentLayout, !self.isClosed else {
            return
        }
        self.arrange(layout, transition: self.isShown ? .animated(duration: 0.2, curve: .easeInOut) : .immediate)
    }

    private func arrange(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        self.dim.frame = CGRect(origin: CGPoint(), size: layout.size)
        let input = layout.inputHeight ?? 0.0
        let top = max(layout.statusBarHeight ?? 0.0, layout.safeInsets.top) + 12.0
        let area = layout.size.width - layout.safeInsets.left - layout.safeInsets.right
        let hasCanvas = self.cardView.canvas != nil
        let bounds: CGRect
        if self.isSheet {
            let width = min(560.0, area - 12.0)
            let bottom = input > 0.0 ? input + 6.0 : 6.0
            let inner = input > 0.0 ? 0.0 : max(0.0, layout.intrinsicInsets.bottom - 6.0)
            let size = self.cardView.fit(width: width, limit: max(160.0, layout.size.height - top - bottom), bottom: inner)
            bounds = CGRect(x: ((layout.size.width - width) / 2.0).rounded(), y: layout.size.height - bottom - size.height, width: width, height: size.height)
        } else {
            let width = min(hasCanvas ? 400.0 : 320.0, area - 36.0)
            let bottom = max(input, layout.intrinsicInsets.bottom) + 12.0
            let size = self.cardView.fit(width: width, limit: max(160.0, layout.size.height - top - bottom), bottom: 0.0)
            bounds = CGRect(x: ((layout.size.width - width) / 2.0).rounded(), y: (top + (layout.size.height - top - bottom - size.height) / 2.0).rounded(), width: width, height: size.height)
        }
        let update = {
            self.platform.bounds = CGRect(origin: CGPoint(), size: bounds.size)
            self.platform.center = CGPoint(x: bounds.midX, y: bounds.midY)
            self.cardView.frame = CGRect(origin: CGPoint(), size: bounds.size)
        }
        if case let .animated(duration, _) = transition {
            UIView.animate(withDuration: duration, delay: 0.0, options: [.beginFromCurrentState, .curveEaseInOut, .allowUserInteraction], animations: update)
        } else {
            update()
        }
    }

    private var hiddenTransform: CGAffineTransform {
        return self.isSheet ? CGAffineTransform(translationX: 0.0, y: self.cardView.bounds.height + 60.0) : CGAffineTransform(scaleX: 1.08, y: 1.08)
    }

    private func appear() {
        self.platform.transform = self.hiddenTransform
        self.platform.alpha = self.isSheet ? 1.0 : 0.0
        UIView.animate(withDuration: 0.35, delay: 0.0, usingSpringWithDamping: 0.9, initialSpringVelocity: 0.0, options: [.allowUserInteraction], animations: {
            self.dim.alpha = 1.0
            self.platform.alpha = 1.0
            self.platform.transform = .identity
        })
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if self.isClosed {
            self.remove()
        }
    }

    func update(_ values: [String: Any]) {
        if let changes = values["changes"] as? [[String: Any]] {
            self.cardView.canvas?.update(changes)
        }
        if ["title", "text", "buttons", "cancel", "outside", "progress"].contains(where: { values[$0] != nil }) {
            self.cardView.update(values)
            self.relayout()
        }
    }

    private func remove() {
        self.presentingViewController?.dismiss(animated: false, completion: nil)
    }

    func close() {
        guard !self.isClosed else {
            return
        }
        self.isClosed = true
        self.cardView.canvas?.close()
        self.finished?()
        self.finished = nil
        guard self.isShown else {
            self.remove()
            return
        }
        self.cardView.endEditing(true)
        self.displayNode.view.isUserInteractionEnabled = false
        UIView.animate(withDuration: 0.2, delay: 0.0, options: [.beginFromCurrentState, .curveEaseIn], animations: {
            self.dim.alpha = 0.0
            if self.isSheet {
                self.platform.transform = self.hiddenTransform
            } else {
                self.platform.alpha = 0.0
            }
        }, completion: { _ in
            self.remove()
        })
    }

    override func dismiss(completion: (() -> Void)? = nil) {
        self.cancel()
        completion?()
    }
}
