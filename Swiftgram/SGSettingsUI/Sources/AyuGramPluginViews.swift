import Foundation
import UIKit
import Display
import AccountContext
import TelegramPresentationData

class AyuGramPluginElement: UIControl {
    static let visual: Set<String> = ["alpha", "scaleX", "scaleY", "rotation", "translationX", "translationY", "rotationX", "rotationY", "tracks", "glide", "background", "textColor", "hintColor", "linkColor", "checked", "progress", "enabled", "tint", "clickable", "longClickable", "description", "elevation", "clip", "focused", "selection", "jump", "refreshes", "refreshing", "locked", "reportsScroll", "red", "accent", "scripts", "bridges", "acts", "asks", "tells", "options", "starts", "load", "androidId", "maxLength", "ime", "drawing", "bare", "corner", "pivotX", "pivotY", "touchable", "holds", "takes", "idle", "valueColor", "subtitleColor", "iconTint", "iconBackground", "player", "fit"]

    private static let painters = DispatchQueue(label: "ayugram.plugin.painters", qos: .userInteractive, attributes: .concurrent)

    let node: AyuGramPluginNode
    private(set) weak var canvas: AyuGramPluginCanvas?
    private var backdrop: AyuGramPluginBackdrop?
    private var under: UIImageView?
    private var over: UIImageView?
    private var drawing: AyuGramPluginDrawing?
    private var delayed: AyuGramPluginDrawing?
    private var paints = 0
    private var isBare = false
    private var isCancelled = false
    private var hold: UILongPressGestureRecognizer?
    private var touches: AyuGramPluginTouches?
    private var opacity: CGFloat = 1.0
    private var motion = AyuGramPluginMotion()
    var revision = -1
    var shift: CGFloat = 0.0 {
        didSet {
            if self.shift != oldValue {
                self.pose(at: CACurrentMediaTime())
            }
        }
    }

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        self.node = node
        self.canvas = canvas
        super.init(frame: CGRect())
        self.addTarget(self, action: #selector(self.tapped), for: .touchUpInside)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    var container: UIView {
        return self
    }

    var palette: AyuGramPluginPalette {
        return self.canvas?.palette ?? AyuGramPluginCanvas.fallback
    }

    var isInteractive: Bool {
        return self.node.flag("clickable") || self.node.flag("longClickable")
    }

    var isActive: Bool {
        return self.node.props["enabled"] == nil || self.node.flag("enabled")
    }

    var isTouchable: Bool {
        return self.node.flag("touchable")
    }

    var isIntercepting: Bool {
        return self.node.integer("touchable") == 2
    }

    var isIdle: Bool {
        return self.node.flag("idle") && !self.isInteractive
    }

    var takesTouches: Bool {
        return false
    }

    static func taker(of view: UIView?) -> AyuGramPluginElement? {
        var view = view
        var isNative = false
        while let current = view {
            if let element = current as? AyuGramPluginElement {
                if isNative || element.isInteractive || element.isTouchable || element.takesTouches {
                    return element
                }
            } else if current is UIControl || current is UITextInput {
                isNative = true
            }
            view = current.superview
        }
        return nil
    }

    func position(of touch: UITouch) -> CGPoint {
        guard let parent = self.superview else {
            return touch.location(in: self)
        }
        let point = touch.location(in: parent)
        return CGPoint(x: point.x - self.center.x + self.bounds.width / 2.0, y: point.y - self.center.y + self.bounds.height / 2.0)
    }

    private static func fail(_ recognizers: [UIGestureRecognizer]?) {
        for recognizer in recognizers ?? [] where recognizer is UIPanGestureRecognizer && recognizer.state == .possible && recognizer.isEnabled {
            recognizer.isEnabled = false
            recognizer.isEnabled = true
        }
    }

    private func keepTouches() {
        AyuGramPluginElement.fail(self.container.gestureRecognizers)
        var view: UIView? = self
        while let current = view {
            AyuGramPluginElement.fail(current.gestureRecognizers)
            view = current.superview
        }
    }

    private func takeTouches() {
        func visit(_ view: UIView) {
            for child in view.subviews {
                AyuGramPluginElement.fail(child.gestureRecognizers)
                if let element = child as? AyuGramPluginElement {
                    element.isCancelled = true
                    element.touches?.stop()
                }
                if let control = child as? UIControl, control.isTracking {
                    control.cancelTracking(with: nil)
                }
                visit(child)
            }
        }
        visit(self)
    }

    func send(_ name: String, _ data: [String: Any] = [:]) {
        self.canvas?.send(self.node.id, name, data)
    }

    override func beginTracking(_ touch: UITouch, with event: UIEvent?) -> Bool {
        self.isCancelled = false
        return super.beginTracking(touch, with: event)
    }

    @objc private func tapped() {
        if self.isCancelled {
            self.isCancelled = false
        } else {
            self.pressed()
        }
    }

    func pressed() {
        if self.node.flag("clickable") {
            self.send("click")
        }
    }

    @objc private func held(_ recognizer: UILongPressGestureRecognizer) {
        guard recognizer.state == .began else {
            return
        }
        self.isCancelled = true
        self.cancelTracking(with: nil)
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        self.send("longClick")
    }

    override var isHighlighted: Bool {
        didSet {
            guard self.isHighlighted != oldValue, self.isInteractive else {
                return
            }
            let alpha = self.isHighlighted ? self.opacity * 0.55 : self.opacity
            UIView.animate(withDuration: self.isHighlighted ? 0.05 : 0.25, delay: 0.0, options: [.beginFromCurrentState, .allowUserInteraction], animations: {
                self.alpha = alpha
            })
        }
    }

    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {
        let found = super.hitTest(point, with: event)
        return found === self && !self.isInteractive && (!self.isTouchable || self.isIdle) ? nil : found
    }

    func apply(_ changed: Set<String>?) {
        let touched: ([String]) -> Bool = { names in
            return changed.map { changed in names.contains(where: { changed.contains($0) }) } ?? true
        }
        if touched(["visible"]) {
            self.isHidden = self.node.isHidden
        }
        if touched(["background"]) {
            if let value = self.node.props["background"] as? [String: Any] {
                let backdrop: AyuGramPluginBackdrop
                if let current = self.backdrop {
                    backdrop = current
                } else {
                    backdrop = AyuGramPluginBackdrop()
                    self.backdrop = backdrop
                    self.insertSubview(backdrop, at: 0)
                    backdrop.frame = self.bounds
                }
                backdrop.apply(value)
            } else {
                self.backdrop?.removeFromSuperview()
                self.backdrop = nil
            }
        }
        if touched(["clip"]) {
            self.clipsToBounds = self.node.flag("clip")
        }
        if touched(["clip", "corner", "elevation", "background"]) {
            self.setNeedsLayout()
        }
        if touched(["bare"]) {
            let isBare = self.node.flag("bare")
            if self.isBare, !isBare {
                self.blank(1.0)
            }
            self.isBare = isBare
            self.setNeedsLayout()
        }
        if touched(["drawing"]) {
            self.paint(self.node.props["drawing"] as? AyuGramPluginDrawing)
        }
        if touched(["touchable", "idle", "clickable", "longClickable"]) {
            self.restage()
        }
        if changed?.contains("holds") == true, self.node.props["holds"] != nil {
            self.keepTouches()
        }
        if changed?.contains("takes") == true, self.node.props["takes"] != nil {
            self.takeTouches()
        }
        if touched(["elevation", "background", "corner"]) {
            let isRaised = self.node.props["background"] != nil || self.node.props["corner"] != nil
            let elevation = isRaised ? max(0.0, min(24.0, self.node.number("elevation") ?? 0.0)) : 0.0
            self.layer.shadowOpacity = elevation > 0.0 ? 0.18 : 0.0
            self.layer.shadowRadius = elevation
            self.layer.shadowOffset = CGSize(width: 0.0, height: elevation / 3.0)
        }
        if touched(["description"]) {
            self.accessibilityLabel = self.node.text("description")
        }
        if touched(["enabled"]) {
            self.isEnabled = self.isActive
        }
        if touched(["longClickable"]) {
            if self.node.flag("longClickable"), self.hold == nil {
                let hold = UILongPressGestureRecognizer(target: self, action: #selector(self.held(_:)))
                self.hold = hold
                self.addGestureRecognizer(hold)
            }
            self.hold?.isEnabled = self.node.flag("longClickable")
        }
        if touched(["tracks"]) {
            let now = CACurrentMediaTime()
            self.motion.follow(self.node.props["tracks"] as? [String: Any], now: now)
            if self.motion.isMoving(at: now) {
                self.canvas?.follow(self)
            }
        }
        if touched(["tracks", "alpha", "enabled", "scaleX", "scaleY", "rotation", "rotationX", "rotationY", "translationX", "translationY", "pivotX", "pivotY"]) {
            self.pose(at: CACurrentMediaTime())
        }
    }

    func restage() {
        guard self.isTouchable else {
            self.retire()
            return
        }
        let touches = self.touches ?? AyuGramPluginTouches(element: self)
        self.touches = touches
        let owner = self.isIdle ? self.canvas?.stand ?? self : self
        if touches.view !== owner {
            owner.addGestureRecognizer(touches)
        }
        self.disablesInteractiveTransitionGestureRecognizer = self.canvas?.isSealed == true && !self.isIdle
    }

    func retire() {
        guard let touches = self.touches else {
            return
        }
        self.touches = nil
        touches.view?.removeGestureRecognizer(touches)
        self.disablesInteractiveTransitionGestureRecognizer = false
    }

    func fade(_ duration: Double) {
        guard self.motion.isEmpty, !self.isHidden else {
            return
        }
        self.alpha = 0.0
        UIView.animate(withDuration: duration, delay: 0.0, options: [.allowUserInteraction, .curveEaseInOut], animations: {
            self.alpha = self.opacity
        })
    }

    func step(at time: Double) -> Bool {
        self.pose(at: time)
        return self.motion.isMoving(at: time)
    }

    private func pose(at time: Double) {
        defer {
            self.canvas?.posed(self)
        }
        self.motion.settle(at: time)
        let motion = self.motion
        let value: (String, CGFloat) -> CGFloat = { name, fallback in
            return max(-10000.0, min(10000.0, motion.tracks[name]?.value(at: time) ?? self.node.number(name) ?? fallback))
        }
        self.opacity = max(0.0, min(1.0, value("alpha", 1.0))) * (self.isActive ? 1.0 : 0.5)
        if !self.isHighlighted || !self.isInteractive {
            self.alpha = self.opacity
        }
        let x = value("pivotX", self.bounds.width / 2.0) - self.bounds.width / 2.0
        let y = value("pivotY", self.bounds.height / 2.0) - self.bounds.height / 2.0
        let flat = CGAffineTransform(translationX: value("translationX", 0.0) + x, y: value("translationY", 0.0) + y + self.shift).rotated(by: value("rotation", 0.0) * .pi / 180.0)
        let scaleX = value("scaleX", 1.0)
        let scaleY = value("scaleY", 1.0)
        let tiltX = value("rotationX", 0.0)
        let tiltY = value("rotationY", 0.0)
        guard tiltX != 0.0 || tiltY != 0.0 else {
            self.transform = flat.scaledBy(x: scaleX, y: scaleY).translatedBy(x: -x, y: -y)
            return
        }
        var lens = CATransform3DIdentity
        lens.m34 = -1.0 / 1280.0
        var pose = CATransform3DTranslate(CATransform3DIdentity, -x, -y, 0.0)
        pose = CATransform3DConcat(pose, CATransform3DMakeScale(scaleX, scaleY, 1.0))
        pose = CATransform3DConcat(pose, CATransform3DMakeRotation(tiltY * .pi / 180.0, 0.0, 1.0, 0.0))
        pose = CATransform3DConcat(pose, CATransform3DMakeRotation(tiltX * .pi / 180.0, 1.0, 0.0, 0.0))
        pose = CATransform3DConcat(pose, lens)
        self.layer.transform = CATransform3DConcat(pose, CATransform3DMakeAffineTransform(flat))
    }

    private func paint(_ drawing: AyuGramPluginDrawing?) {
        guard drawing != self.drawing else {
            return
        }
        self.drawing = drawing
        self.delayed = nil
        self.paints += 1
        guard let drawing else {
            self.show(under: nil, over: nil)
            return
        }
        if self.window == nil {
            self.delayed = drawing
        } else {
            self.render(drawing)
        }
    }

    private func render(_ drawing: AyuGramPluginDrawing) {
        let request = self.paints
        let size = self.bounds.size
        AyuGramPluginElement.painters.async { [weak self] in
            let under = drawing.under?.image(size)
            let over = drawing.over?.image(size)
            DispatchQueue.main.async { [weak self] in
                guard let self, self.paints == request else {
                    return
                }
                self.show(under: under, over: over)
                self.send("drawn")
            }
        }
    }

    private func show(under: UIImage?, over: UIImage?) {
        let sheet: (UIImageView?, UIImage?) -> UIImageView? = { current, image in
            guard let image else {
                current?.removeFromSuperview()
                return nil
            }
            let view = current ?? UIImageView()
            view.contentMode = .topLeft
            view.isUserInteractionEnabled = false
            view.frame = self.bounds
            view.image = image
            return view
        }
        self.under = sheet(self.under, under)
        self.over = sheet(self.over, over)
        if let under = self.under, under.superview == nil {
            if let backdrop = self.backdrop {
                self.insertSubview(under, aboveSubview: backdrop)
            } else {
                self.insertSubview(under, at: 0)
            }
        }
        if let over = self.over, over.superview == nil {
            self.addSubview(over)
        }
    }

    private func blank(_ alpha: CGFloat) {
        for view in self.subviews where !(view is AyuGramPluginElement) && view !== self.backdrop && view !== self.under && view !== self.over && view !== self.container {
            view.alpha = alpha
        }
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if self.window != nil, let drawing = self.delayed {
            self.delayed = nil
            self.render(drawing)
        }
    }

    func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        return CGSize()
    }

    func arrange() {
    }

    func place(_ frame: CGRect) {
        self.bounds = CGRect(origin: CGPoint(), size: frame.size)
        self.center = CGPoint(x: frame.midX, y: frame.midY)
        self.backdrop?.frame = self.bounds
        self.under?.frame = self.bounds
        self.over?.frame = self.bounds
        if self.node.props["pivotX"] != nil || self.node.props["pivotY"] != nil {
            self.pose(at: CACurrentMediaTime())
        }
        self.arrange()
    }

    func raise(_ child: UIView, over previous: UIView?) {
        if let previous {
            self.container.insertSubview(child, aboveSubview: previous)
        } else if self.container === self, let lowest = self.under ?? self.backdrop {
            self.container.insertSubview(child, aboveSubview: lowest)
        } else {
            self.container.insertSubview(child, at: 0)
        }
    }

    private var outline: UIBezierPath? {
        guard let corner = self.node.numbers("corner", 5) else {
            return self.backdrop?.path(in: self.bounds)
        }
        let rect = CGRect(x: corner[0], y: corner[1], width: max(0.0, corner[2]), height: max(0.0, corner[3]))
        let radius = min(corner[4], rect.width / 2.0, rect.height / 2.0)
        return radius > 0.0 ? UIBezierPath(roundedRect: rect, cornerRadius: radius) : UIBezierPath(rect: rect)
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let outline = self.outline
        if self.node.flag("clip"), let outline {
            let mask = (self.layer.mask as? CAShapeLayer) ?? CAShapeLayer()
            mask.path = outline.cgPath
            self.layer.mask = mask
        } else if self.layer.mask != nil {
            self.layer.mask = nil
        }
        self.layer.shadowPath = self.layer.shadowOpacity > 0.0 ? outline?.cgPath : nil
        if self.isBare {
            self.blank(0.011)
        }
        if let over = self.over, self.subviews.last !== over {
            self.bringSubviewToFront(over)
        }
    }

    func detached() {
    }

    static func type(for node: AyuGramPluginNode) -> AyuGramPluginElement.Type {
        switch node.kind {
        case "scroll", "list", "pager":
            return AyuGramPluginScrollElement.self
        case "wheel":
            return AyuGramPluginWheelElement.self
        case "date":
            return AyuGramPluginDateElement.self
        case "color":
            return AyuGramPluginColorElement.self
        case "text", "header", "info":
            return AyuGramPluginTextElement.self
        case "button", "action":
            return AyuGramPluginButtonElement.self
        case "edit":
            return AyuGramPluginEditElement.isField(node) ? AyuGramPluginFieldElement.self : AyuGramPluginAreaElement.self
        case "image":
            return AyuGramPluginImageElement.self
        case "switch", "checkbox", "radio":
            return AyuGramPluginToggleElement.self
        case "seek":
            return AyuGramPluginSeekElement.self
        case "progress":
            return AyuGramPluginProgressElement.self
        case "cell":
            return AyuGramPluginCellElement.self
        case "shadow":
            return AyuGramPluginShadowElement.self
        case "web":
            return AyuGramPluginWebElement.self
        case "video":
            return AyuGramPluginVideoElement.self
        default:
            return AyuGramPluginElement.self
        }
    }
}

private final class AyuGramPluginScroller: UIScrollView {
    override func touchesShouldCancel(in view: UIView) -> Bool {
        return !(view is UISlider)
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer === self.panGestureRecognizer, self.contentSize.width <= self.bounds.width + 0.5 {
            let speed = self.panGestureRecognizer.velocity(in: self)
            if abs(speed.x) > abs(speed.y) {
                return false
            }
        }
        return super.gestureRecognizerShouldBegin(gestureRecognizer)
    }
}

final class AyuGramPluginScrollElement: AyuGramPluginElement, UIScrollViewDelegate {
    private let scroller = AyuGramPluginScroller()
    private var reported = 0.0
    private var jump: [String: Any]?
    private var stamp: NSNumber?
    private var spinner: UIRefreshControl?
    private var page = 0

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.scroller.delegate = self
        self.scroller.isPagingEnabled = self.isPager
        self.scroller.contentInsetAdjustmentBehavior = .never
        self.scroller.keyboardDismissMode = .interactive
        self.scroller.delaysContentTouches = false
        self.addSubview(self.scroller)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var container: UIView {
        return self.scroller
    }

    private var isVertical: Bool {
        return self.node.flag("vertical")
    }

    private var isPager: Bool {
        return self.node.kind == "pager"
    }

    private var isOverflowing: Bool {
        return self.isVertical ? self.scroller.contentSize.height > self.scroller.bounds.height + 0.5 : self.scroller.contentSize.width > self.scroller.bounds.width + 0.5
    }

    override var takesTouches: Bool {
        return true
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let showsBars = !self.isPager && (self.node.props["bars"] == nil || self.node.flag("bars"))
        self.scroller.showsVerticalScrollIndicator = showsBars && self.isVertical
        self.scroller.showsHorizontalScrollIndicator = showsBars && !self.isVertical
        self.updateSpinner()
        self.scroller.isScrollEnabled = (self.isOverflowing || self.spinner != nil) && !self.node.flag("locked")
        if let jump = self.node.props["jump"] as? [String: Any], let stamp = jump["stamp"] as? NSNumber, stamp != self.stamp {
            self.stamp = stamp
            self.jump = jump
        }
    }

    private func updateSpinner() {
        guard self.node.flag("refreshes") || self.node.flag("refreshing") else {
            if let spinner = self.spinner {
                spinner.endRefreshing()
                self.spinner = nil
                self.scroller.refreshControl = nil
                self.scroller.alwaysBounceVertical = false
            }
            return
        }
        let spinner: UIRefreshControl
        if let current = self.spinner {
            spinner = current
        } else {
            spinner = UIRefreshControl()
            spinner.addTarget(self, action: #selector(self.pulled), for: .valueChanged)
            self.spinner = spinner
            self.scroller.refreshControl = spinner
            self.scroller.alwaysBounceVertical = true
        }
        spinner.tintColor = self.palette.secondary
        if self.node.flag("refreshing"), !spinner.isRefreshing {
            spinner.beginRefreshing()
            if self.scroller.contentOffset.y <= 0.0, self.window != nil {
                self.scroller.setContentOffset(CGPoint(x: 0.0, y: -max(60.0, spinner.bounds.height)), animated: true)
            }
        } else if !self.node.flag("refreshing"), spinner.isRefreshing {
            spinner.endRefreshing()
        }
    }

    @objc private func pulled() {
        let _ = self.node.merge(["refreshing": NSNumber(value: true)])
        self.send("refresh")
    }

    func land() {
        guard let jump = self.jump else {
            return
        }
        self.jump = nil
        let length = self.isVertical ? self.scroller.bounds.height : self.scroller.bounds.width
        let limit = (self.isVertical ? self.scroller.contentSize.height : self.scroller.contentSize.width) - length
        let shown = self.node.children.filter { !$0.isGone }
        let target: CGFloat
        if let id = (jump["view"] as? NSNumber)?.int64Value {
            guard let index = shown.firstIndex(where: { $0.id == id }) else {
                return
            }
            if self.isPager {
                self.page = index
                target = CGFloat(index) * length
            } else {
                target = (self.isVertical ? shown[index].frame.minY : shown[index].frame.minX) - ((jump["shift"] as? NSNumber)?.pluginLength ?? 0.0)
            }
        } else if let value = (jump["to"] as? NSNumber)?.pluginLength {
            target = value
        } else {
            return
        }
        let offset = max(0.0, min(target, limit))
        let isSmooth = (jump["still"] as? NSNumber)?.boolValue != true && self.window != nil
        self.scroller.setContentOffset(self.isVertical ? CGPoint(x: 0.0, y: offset) : CGPoint(x: offset, y: 0.0), animated: isSmooth)
        if !isSmooth {
            self.report(isDone: true)
        }
    }

    override func arrange() {
        let isResized = self.scroller.bounds.size != self.bounds.size
        self.scroller.frame = self.bounds
        self.scroller.contentSize = CGSize(width: self.isVertical ? self.bounds.width : self.node.contentSize.width, height: self.isVertical ? self.node.contentSize.height : self.bounds.height)
        self.scroller.isScrollEnabled = (self.isOverflowing || self.spinner != nil) && !self.node.flag("locked")
        if self.isPager, isResized, self.page > 0 {
            let offset = CGFloat(self.page) * (self.isVertical ? self.bounds.height : self.bounds.width)
            self.scroller.contentOffset = self.isVertical ? CGPoint(x: 0.0, y: offset) : CGPoint(x: offset, y: 0.0)
        }
        self.land()
    }

    private func report(isDone: Bool) {
        if isDone, self.isPager {
            let length = self.isVertical ? self.scroller.bounds.height : self.scroller.bounds.width
            let offset = self.isVertical ? self.scroller.contentOffset.y : self.scroller.contentOffset.x
            self.page = length > 0.0 ? max(0, Int((offset / length).rounded())) : 0
        }
        guard self.node.flag("reportsScroll") else {
            return
        }
        let now = CACurrentMediaTime()
        guard isDone || now - self.reported > 0.05 else {
            return
        }
        self.reported = now
        self.send("scroll", ["y": Double(self.isVertical ? self.scroller.contentOffset.y : self.scroller.contentOffset.x), "done": isDone])
    }

    func scrollViewDidScroll(_ scrollView: UIScrollView) {
        self.report(isDone: false)
    }

    func scrollViewDidEndDragging(_ scrollView: UIScrollView, willDecelerate decelerate: Bool) {
        if !decelerate {
            self.report(isDone: true)
        }
    }

    func scrollViewDidEndDecelerating(_ scrollView: UIScrollView) {
        self.report(isDone: true)
    }

    func scrollViewDidEndScrollingAnimation(_ scrollView: UIScrollView) {
        self.report(isDone: true)
    }
}

final class AyuGramPluginRichText: UITextView {
    private let storage = NSTextStorage()

    init() {
        let manager = NSLayoutManager()
        let container = NSTextContainer(size: CGSize(width: 0.0, height: CGFloat.greatestFiniteMagnitude))
        container.widthTracksTextView = true
        manager.addTextContainer(container)
        self.storage.addLayoutManager(manager)
        super.init(frame: CGRect(), textContainer: container)
        self.isEditable = false
        self.isScrollEnabled = false
        self.backgroundColor = .clear
        self.textContainerInset = UIEdgeInsets()
        self.textContainer.lineFragmentPadding = 0.0
        self.adjustsFontForContentSizeCategory = false
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func click(at point: CGPoint) -> NSNumber? {
        let length = self.attributedText.length
        guard length > 0 else {
            return nil
        }
        let used = self.layoutManager.usedRect(for: self.textContainer)
        guard used.insetBy(dx: -6.0, dy: -6.0).contains(point) else {
            return nil
        }
        let index = self.layoutManager.characterIndex(for: point, in: self.textContainer, fractionOfDistanceBetweenInsertionPoints: nil)
        guard index < length else {
            return nil
        }
        return self.attributedText.attribute(AyuGramPluginTextStyle.click, at: index, effectiveRange: nil) as? NSNumber
    }

    override func point(inside point: CGPoint, with event: UIEvent?) -> Bool {
        return super.point(inside: point, with: event) && (self.isSelectable || self.click(at: point) != nil)
    }
}

final class AyuGramPluginTextBlock: NSObject {
    private weak var host: UIView?
    private let label = UILabel()
    private var rich: AyuGramPluginRichText?
    private var cache: [CGFloat: CGSize] = [:]
    var clicked: ((NSNumber) -> Void)?

    init(host: UIView) {
        self.host = host
        super.init()
        self.label.isUserInteractionEnabled = false
        host.addSubview(self.label)
    }

    private var content = NSAttributedString(string: "")
    private var lines = 0
    private var emojis: [(NSRange, CGSize, AyuGramPluginStickerView)] = []
    weak var runtime: AyuGramPythonRuntime?

    private var context: AccountContext? {
        return (self.runtime ?? (self.host as? AyuGramPluginElement)?.canvas?.runtime)?.manager?.context
    }

    func set(_ text: NSAttributedString, lines: Int, truncation: NSLineBreakMode, isSelectable: Bool) {
        self.cache.removeAll()
        self.content = text
        self.lines = max(0, lines)
        var hasClicks = false
        text.enumerateAttribute(AyuGramPluginTextStyle.click, in: NSRange(location: 0, length: text.length), options: [], using: { value, _, stop in
            if value != nil {
                hasClicks = true
                stop.pointee = true
            }
        })
        for (_, _, view) in self.emojis {
            view.removeFromSuperview()
        }
        self.emojis = []
        if let context = self.context {
            text.enumerateAttribute(AyuGramPluginTextStyle.emoji, in: NSRange(location: 0, length: text.length), options: [], using: { value, range, stop in
                guard let id = (value as? NSNumber)?.int64Value else {
                    return
                }
                for location in range.location ..< NSMaxRange(range) where self.emojis.count < 100 {
                    guard let attachment = text.attribute(.attachment, at: location, effectiveRange: nil) as? NSTextAttachment else {
                        continue
                    }
                    let color = text.attribute(.foregroundColor, at: location, effectiveRange: nil) as? UIColor ?? .gray
                    self.emojis.append((NSRange(location: location, length: 1), attachment.bounds.size, AyuGramPluginStickerView(sticker: AyuGramPluginSticker(context: context, id: id, file: nil), color: color)))
                }
                if self.emojis.count >= 100 {
                    stop.pointee = true
                }
            })
        }
        if hasClicks || isSelectable || !self.emojis.isEmpty || text.length > 3000 {
            let rich: AyuGramPluginRichText
            if let current = self.rich {
                rich = current
            } else {
                rich = AyuGramPluginRichText()
                rich.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.tapped(_:))))
                self.rich = rich
                self.host?.addSubview(rich)
            }
            rich.isSelectable = isSelectable
            rich.textContainer.maximumNumberOfLines = self.lines
            rich.textContainer.lineBreakMode = truncation
            rich.attributedText = text
            for (_, _, view) in self.emojis {
                rich.addSubview(view)
            }
            self.label.isHidden = true
            self.label.attributedText = nil
        } else {
            self.rich?.removeFromSuperview()
            self.rich = nil
            self.label.isHidden = false
            self.label.numberOfLines = self.lines
            self.label.attributedText = text
            self.label.lineBreakMode = truncation
        }
    }

    @objc private func tapped(_ recognizer: UITapGestureRecognizer) {
        guard let rich = self.rich, let span = rich.click(at: recognizer.location(in: rich)) else {
            return
        }
        self.clicked?(span)
    }

    var isEmpty: Bool {
        return self.content.length == 0
    }

    func size(_ width: CGFloat?) -> CGSize {
        let limit = max(1.0, width ?? 100000.0)
        if let known = self.cache[limit] {
            return known
        }
        guard self.content.length > 0 else {
            return CGSize()
        }
        let fitted = (self.rich ?? self.label).sizeThatFits(CGSize(width: limit, height: .greatestFiniteMagnitude))
        let size = CGSize(width: min(limit, fitted.width.rounded(.up)), height: fitted.height.rounded(.up))
        self.cache[limit] = size
        return size
    }

    func place(_ frame: CGRect) {
        (self.rich ?? self.label).frame = frame
        guard let rich = self.rich, !self.emojis.isEmpty else {
            return
        }
        let manager = rich.layoutManager
        manager.ensureLayout(for: rich.textContainer)
        let shown = manager.glyphRange(for: rich.textContainer)
        for (range, size, view) in self.emojis {
            let glyphs = manager.glyphRange(forCharacterRange: range, actualCharacterRange: nil)
            guard glyphs.length > 0, NSMaxRange(glyphs) <= NSMaxRange(shown) else {
                view.isHidden = true
                continue
            }
            let area = manager.boundingRect(forGlyphRange: glyphs, in: rich.textContainer)
            view.isHidden = false
            view.frame = CGRect(x: area.midX - size.width / 2.0, y: area.midY - size.height / 2.0, width: size.width, height: size.height)
        }
    }

    func remove() {
        self.label.removeFromSuperview()
        self.rich?.removeFromSuperview()
    }
}

extension AyuGramPluginNode {
    var truncation: NSLineBreakMode {
        switch self.text("ellipsize") ?? "" {
        case "START":
            return .byTruncatingHead
        case "MIDDLE":
            return .byTruncatingMiddle
        default:
            return .byTruncatingTail
        }
    }
}

final class AyuGramPluginTextElement: AyuGramPluginElement {
    private lazy var block = AyuGramPluginTextBlock(host: self)
    private var icons: [UIImageView] = []
    private var sizes: [Int: CGSize] = [:]
    private var described: NSArray?

    private var style: AyuGramPluginTextStyle {
        let palette = self.palette
        switch self.node.kind {
        case "header":
            return AyuGramPluginTextStyle(size: 14.0, weight: .semibold, color: palette.accent, gravity: 0)
        case "info":
            return AyuGramPluginTextStyle(size: 13.0, weight: .regular, color: palette.secondary, gravity: 0)
        default:
            return AyuGramPluginTextStyle(size: 15.0, weight: .regular, color: palette.text, gravity: 0)
        }
    }

    private var insets: AyuGramPluginInsets {
        guard self.node.props["padding"] == nil else {
            return self.node.padding
        }
        var insets = AyuGramPluginInsets()
        if self.node.kind == "header" {
            (insets.left, insets.top, insets.right, insets.bottom) = (16.0, 14.0, 16.0, 6.0)
        } else if self.node.kind == "info" {
            (insets.left, insets.top, insets.right, insets.bottom) = (16.0, 8.0, 16.0, 14.0)
        }
        return insets
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        self.block.clicked = { [weak self] span in
            self?.send("span", ["span": span])
        }
        self.block.set(self.style.resolved(self.node).attributed(self.node, palette: self.palette), lines: self.node.integer("maxLines") ?? 0, truncation: self.node.truncation, isSelectable: self.node.flag("selectable"))
        self.loadIcons()
    }

    private func loadIcons() {
        let values = self.node.props["icons"] as? [Any] ?? []
        if let described = self.described, described.isEqual(to: values) {
            return
        }
        self.described = values as NSArray
        for icon in self.icons {
            icon.removeFromSuperview()
        }
        self.icons = []
        self.sizes = [:]
        guard values.count == 4 else {
            return
        }
        self.icons = values.enumerated().map { index, value in
            let view = UIImageView()
            view.contentMode = .scaleAspectFit
            view.isHidden = true
            self.addSubview(view)
            if let value = value as? [String: Any] {
                AyuGramPluginPictures.load(value, runtime: self.canvas?.runtime, size: AyuGramPluginTextElement.side(value).map { max(8.0, $0.height * 0.8) } ?? 18.0, movesStickers: true, completion: { [weak self, weak view] picture in
                    guard let self, let view, let picture, view.superview === self else {
                        return
                    }
                    self.sizes[index] = picture.size
                    picture.show(in: view, tint: nil, fallback: self.style.resolved(self.node).color)
                    view.isHidden = false
                    self.setNeedsLayout()
                    self.canvas?.needsLayout()
                })
            }
            return view
        }
    }

    private static func side(_ value: Any?) -> CGSize? {
        let numbers = ((value as? [String: Any])?["side"] as? [Any] ?? []).compactMap { ($0 as? NSNumber)?.pluginLength }
        return numbers.count == 2 && numbers[0] > 0.0 && numbers[1] > 0.0 ? CGSize(width: numbers[0], height: numbers[1]) : nil
    }

    private func iconSize(_ index: Int) -> CGSize {
        guard self.icons.count == 4, !self.icons[index].isHidden, var size = self.sizes[index], size.width > 0.0, size.height > 0.0 else {
            return CGSize()
        }
        if let side = AyuGramPluginTextElement.side((self.node.props["icons"] as? [Any])?[index]) {
            size = side
        } else {
            let scale = min(1.0, 48.0 / max(size.width, size.height))
            size = CGSize(width: size.width * scale, height: size.height * scale)
        }
        let gap = self.node.number("iconPadding") ?? 6.0
        return CGSize(width: size.width + (index % 2 == 0 ? gap : 0.0), height: size.height + (index % 2 == 1 ? gap : 0.0))
    }

    private var edges: AyuGramPluginInsets {
        var insets = self.insets
        insets.left += self.iconSize(0).width
        insets.top += self.iconSize(1).height
        insets.right += self.iconSize(2).width
        insets.bottom += self.iconSize(3).height
        return insets
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let insets = self.edges
        let limit = [width.limit, self.node.number("maxWidth")].compactMap { $0 }.min()
        let text = self.block.size(limit.map { $0 - insets.horizontal })
        let style = self.style.resolved(self.node)
        let line = style.font(self.node).lineHeight.rounded(.up)
        let lines = CGFloat(max(self.node.kind == "text" ? 1 : 0, min(40, self.node.integer("minLines") ?? 0)))
        let content = max(text.height, line * lines, self.iconSize(0).height, self.iconSize(2).height)
        let fills = self.node.kind != "text"
        return CGSize(width: fills ? width.limit ?? text.width + insets.horizontal : text.width + insets.horizontal, height: content + insets.vertical)
    }

    override func arrange() {
        let insets = self.edges
        let area = CGRect(x: insets.left, y: insets.top, width: max(0.0, self.bounds.width - insets.horizontal), height: max(0.0, self.bounds.height - insets.vertical))
        let gravity = self.style.resolved(self.node).gravity
        let text = self.block.size(area.width)
        self.block.place(CGRect(x: area.minX, y: area.minY + max(0.0, AyuGramPluginGravity.offset(vertical: gravity, size: text.height, available: area.height)), width: area.width, height: min(text.height, area.height)))
        guard self.icons.count == 4 else {
            return
        }
        let gap = self.node.number("iconPadding") ?? 6.0
        for (index, icon) in self.icons.enumerated() where !icon.isHidden {
            var size = self.iconSize(index)
            if index % 2 == 0 {
                size.width -= gap
            } else {
                size.height -= gap
            }
            let origin: CGPoint
            switch index {
            case 0:
                origin = CGPoint(x: self.insets.left, y: area.midY - size.height / 2.0)
            case 1:
                origin = CGPoint(x: area.midX - size.width / 2.0, y: self.insets.top)
            case 2:
                origin = CGPoint(x: self.bounds.width - self.insets.right - size.width, y: area.midY - size.height / 2.0)
            default:
                origin = CGPoint(x: area.midX - size.width / 2.0, y: self.bounds.height - self.insets.bottom - size.height)
            }
            icon.frame = CGRect(origin: origin, size: size)
        }
    }
}

final class AyuGramPluginButtonElement: AyuGramPluginElement {
    private let plate = UIView()
    private lazy var block = AyuGramPluginTextBlock(host: self)
    private lazy var detail = AyuGramPluginTextBlock(host: self)
    private let spinner = UIActivityIndicatorView(style: .medium)

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.plate.isUserInteractionEnabled = false
        self.plate.layer.cornerRadius = 12.0
        self.plate.layer.cornerCurve = .continuous
        self.addSubview(self.plate)
        self.spinner.hidesWhenStopped = true
        self.spinner.isUserInteractionEnabled = false
        self.addSubview(self.spinner)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private var isAction: Bool {
        return self.node.kind == "action"
    }

    private var isFilled: Bool {
        return self.isAction && self.node.flag("filled")
    }

    private var insets: AyuGramPluginInsets {
        guard self.node.props["padding"] == nil else {
            return self.node.padding
        }
        var insets = AyuGramPluginInsets()
        (insets.left, insets.top, insets.right, insets.bottom) = (16.0, 8.0, 16.0, 8.0)
        return insets
    }

    override var accessibilityTraits: UIAccessibilityTraits {
        get {
            return self.isActive ? .button : [.button, .notEnabled]
        }
        set {
            super.accessibilityTraits = newValue
        }
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let palette = self.palette
        let color = self.isFilled ? palette.onAccent : palette.accent
        self.plate.isHidden = self.node.props["background"] != nil
        self.plate.backgroundColor = self.isFilled ? palette.accent : palette.accent.withAlphaComponent(self.isAction ? 0.0 : 0.12)
        let style = AyuGramPluginTextStyle(size: self.isAction ? 17.0 : 16.0, weight: self.isAction ? .semibold : .medium, color: color, gravity: 17).resolved(self.node)
        let title = NSMutableAttributedString(attributedString: style.attributed(self.node, palette: palette))
        if let count = self.node.text("count"), count != "0" {
            title.append(NSAttributedString(string: "  " + count, attributes: [.font: UIFont.systemFont(ofSize: style.size - 2.0, weight: .medium), .foregroundColor: style.color.withAlphaComponent(0.7)]))
        }
        self.block.set(title, lines: self.node.integer("maxLines") ?? 0, truncation: self.node.truncation, isSelectable: false)
        self.detail.set(AyuGramPluginTextStyle(size: 13.0, weight: .regular, color: style.color.withAlphaComponent(0.75), gravity: 17).attributed(self.node.text("subtitle") ?? "", spans: [], node: nil, palette: palette), lines: 2, truncation: .byTruncatingTail, isSelectable: false)
        self.spinner.color = style.color
        if self.node.flag("loading") {
            self.spinner.startAnimating()
        } else {
            self.spinner.stopAnimating()
        }
        self.accessibilityLabel = self.node.text("description") ?? self.node.text("text")
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let insets = self.insets
        let limit = width.limit.map { $0 - insets.horizontal }
        let title = self.block.size(limit)
        let detail = self.detail.size(limit)
        let content = CGSize(width: max(title.width, detail.width) + insets.horizontal, height: title.height + detail.height + insets.vertical)
        let isBare = self.node.props["minHeight"] != nil || self.node.props["padding"] != nil
        return CGSize(width: self.isAction ? width.limit ?? content.width : content.width, height: max(content.height, self.isAction ? 48.0 : (isBare ? 0.0 : 40.0)))
    }

    override func arrange() {
        self.plate.frame = self.bounds
        let insets = self.insets
        let area = CGRect(x: insets.left, y: insets.top, width: max(0.0, self.bounds.width - insets.horizontal), height: max(0.0, self.bounds.height - insets.vertical))
        let title = self.block.size(area.width)
        let detail = self.detail.size(area.width)
        let isLoading = self.node.flag("loading")
        let y = area.minY + (area.height - title.height - detail.height) / 2.0
        self.block.place(CGRect(x: isLoading ? -10000.0 : area.minX, y: y, width: area.width, height: title.height))
        self.detail.place(CGRect(x: isLoading ? -10000.0 : area.minX, y: y + title.height, width: area.width, height: detail.height))
        self.spinner.center = CGPoint(x: self.bounds.midX, y: self.bounds.midY)
        self.clipsToBounds = isLoading || self.node.flag("clip")
    }
}

final class AyuGramPluginToggleElement: AyuGramPluginElement {
    private lazy var block = AyuGramPluginTextBlock(host: self)
    private let control = UISwitch()
    private let mark = UIImageView()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.control.addTarget(self, action: #selector(self.switched), for: .valueChanged)
        self.addSubview(self.control)
        self.mark.contentMode = .center
        self.addSubview(self.mark)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private var isSwitch: Bool {
        return self.node.kind == "switch"
    }

    override var isInteractive: Bool {
        return true
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let palette = self.palette
        let isOn = self.node.flag("checked")
        self.control.isHidden = !self.isSwitch
        self.mark.isHidden = self.isSwitch
        self.control.isEnabled = self.isActive
        self.control.onTintColor = palette.accent
        if self.control.isOn != isOn {
            self.control.setOn(isOn, animated: changed != nil && self.window != nil)
        }
        let isRadio = self.node.kind == "radio"
        self.mark.image = UIImage(systemName: isOn ? (isRadio ? "largecircle.fill.circle" : "checkmark.square.fill") : (isRadio ? "circle" : "square"), withConfiguration: UIImage.SymbolConfiguration(pointSize: 21.0, weight: .regular))
        self.mark.tintColor = isOn ? palette.accent : palette.secondary
        self.block.set(AyuGramPluginTextStyle(size: 16.0, weight: .regular, color: palette.text, gravity: 0).resolved(self.node).attributed(self.node, palette: palette), lines: self.node.integer("maxLines") ?? 0, truncation: self.node.truncation, isSelectable: false)
        self.accessibilityLabel = self.node.text("description") ?? self.node.text("text")
        self.accessibilityTraits = isOn ? [.button, .selected] : .button
    }

    private func change(_ value: Bool) {
        let _ = self.node.merge(["checked": NSNumber(value: value)])
        self.apply(["checked"])
        self.send("checked", ["value": value])
    }

    @objc private func switched() {
        self.change(self.control.isOn)
    }

    override func pressed() {
        let isOn = self.node.flag("checked")
        if self.node.kind == "radio", isOn {
            self.send("click")
            return
        }
        UISelectionFeedbackGenerator().selectionChanged()
        self.change(!isOn)
    }

    private var box: CGSize {
        return self.isSwitch ? self.control.intrinsicContentSize : CGSize(width: 28.0, height: 28.0)
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        let box = self.box
        let gap: CGFloat = self.block.isEmpty ? 0.0 : 8.0
        let text = self.block.size(width.limit.map { $0 - box.width - gap - padding.horizontal })
        return CGSize(width: text.width + gap + box.width + padding.horizontal, height: max(box.height, text.height) + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        let area = CGRect(x: padding.left, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal), height: max(0.0, self.bounds.height - padding.vertical))
        let box = self.box
        let gap: CGFloat = self.block.isEmpty ? 0.0 : 8.0
        let text = self.block.size(max(1.0, area.width - box.width - gap))
        if self.isSwitch {
            self.control.frame = CGRect(x: area.maxX - box.width, y: area.midY - box.height / 2.0, width: box.width, height: box.height)
            self.block.place(CGRect(x: area.minX, y: area.midY - text.height / 2.0, width: max(0.0, area.width - box.width - gap), height: text.height))
        } else {
            self.mark.frame = CGRect(x: area.minX, y: area.midY - box.height / 2.0, width: box.width, height: box.height)
            self.block.place(CGRect(x: area.minX + box.width + gap, y: area.midY - text.height / 2.0, width: max(0.0, area.width - box.width - gap), height: text.height))
        }
    }
}

final class AyuGramPluginSeekElement: AyuGramPluginElement {
    private let slider = UISlider()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.slider.addTarget(self, action: #selector(self.moved), for: .valueChanged)
        self.slider.addTarget(self, action: #selector(self.began), for: .touchDown)
        self.slider.addTarget(self, action: #selector(self.ended), for: [.touchUpInside, .touchUpOutside, .touchCancel])
        self.slider.disablesInteractiveTransitionGestureRecognizer = true
        self.addSubview(self.slider)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let least = Float(self.node.number("min") ?? 0.0)
        self.slider.minimumValue = least
        self.slider.maximumValue = max(least + 0.0001, Float(self.node.number("max") ?? 100.0))
        self.slider.minimumTrackTintColor = self.palette.accent
        self.slider.isEnabled = self.isActive
        if !self.slider.isTracking {
            self.slider.setValue(Float(self.node.number("progress") ?? 0.0), animated: changed != nil && self.window != nil)
        }
    }

    @objc private func began() {
        self.send("seekStart")
    }

    @objc private func moved() {
        let _ = self.node.merge(["progress": NSNumber(value: Double(self.slider.value))])
        self.send("seek", ["value": Double(self.slider.value)])
    }

    @objc private func ended() {
        self.send("seekEnd")
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        return CGSize(width: width.limit ?? 200.0, height: 34.0 + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        self.slider.frame = CGRect(x: padding.left + 2.0, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal - 4.0), height: max(0.0, self.bounds.height - padding.vertical))
    }
}

final class AyuGramPluginProgressElement: AyuGramPluginElement {
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let bar = UIProgressView(progressViewStyle: .default)
    private let ring = CAShapeLayer()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.spinner.isUserInteractionEnabled = false
        self.bar.isUserInteractionEnabled = false
        self.addSubview(self.spinner)
        self.addSubview(self.bar)
        self.ring.fillColor = nil
        self.ring.lineCap = .round
        self.layer.addSublayer(self.ring)
    }

    private var isRing: Bool {
        return self.node.flag("ring")
    }

    private var stroke: CGFloat {
        return max(1.0, min(20.0, self.node.number("stroke") ?? 3.0))
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let isSpinning = self.node.flag("indeterminate")
        let color = self.node.color("tint") ?? self.palette.accent
        self.spinner.isHidden = !isSpinning
        self.bar.isHidden = isSpinning || self.isRing
        self.ring.isHidden = isSpinning || !self.isRing
        self.ring.strokeColor = color.cgColor
        self.spinner.color = color
        self.bar.progressTintColor = color
        self.bar.trackTintColor = self.palette.field
        if isSpinning {
            self.spinner.startAnimating()
        } else {
            self.spinner.stopAnimating()
            let limit = max(0.0001, self.node.number("max") ?? 100.0)
            let share = max(0.0, min(1.0, (self.node.number("progress") ?? 0.0) / limit))
            self.bar.setProgress(Float(share), animated: changed != nil && self.window != nil)
            self.ring.strokeEnd = max(0.02, share)
        }
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        if self.node.flag("indeterminate") || self.isRing {
            let size = max(20.0, min(120.0, self.node.number("size") ?? 32.0))
            return CGSize(width: size + padding.horizontal, height: size + padding.vertical)
        }
        return CGSize(width: width.limit ?? 160.0, height: 4.0 + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        let area = CGRect(x: padding.left, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal), height: max(0.0, self.bounds.height - padding.vertical))
        let side = min(area.width, area.height)
        self.spinner.transform = .identity
        self.spinner.center = CGPoint(x: area.midX, y: area.midY)
        if side > 24.0 {
            self.spinner.transform = CGAffineTransform(scaleX: side / 28.0, y: side / 28.0)
        }
        self.bar.frame = CGRect(x: area.minX, y: area.midY - 2.0, width: area.width, height: 4.0)
        let stroke = self.stroke
        let radius = max(1.0, (min(side, self.node.number("size") ?? side) - stroke) / 2.0)
        self.ring.frame = self.bounds
        self.ring.lineWidth = stroke
        self.ring.path = UIBezierPath(arcCenter: CGPoint(x: area.midX, y: area.midY), radius: radius, startAngle: -.pi / 2.0, endAngle: .pi * 1.5, clockwise: true).cgPath
    }
}

final class AyuGramPluginShadowElement: AyuGramPluginElement {
    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        return CGSize(width: width.limit ?? 0.0, height: 14.0)
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        self.backgroundColor = self.node.props["background"] == nil ? self.palette.grouped : nil
    }
}

final class AyuGramPluginImageElement: AyuGramPluginElement {
    private let picture = UIImageView()
    private var filler: AyuGramPluginBackdrop?
    private var source: NSDictionary?
    private var loaded: AyuGramPluginPicture?
    private var loads = 0

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.picture.isUserInteractionEnabled = false
        self.picture.clipsToBounds = true
        self.addSubview(self.picture)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let source = self.node.props["image"] as? [String: Any]
        if (source as NSDictionary?) != self.source {
            self.source = source as NSDictionary?
            self.load(source)
        }
        self.refresh()
    }

    private func load(_ source: [String: Any]?) {
        self.loads += 1
        let request = self.loads
        self.filler?.removeFromSuperview()
        self.filler = nil
        guard let source else {
            self.loaded = nil
            return
        }
        if let drawable = source["drawable"] as? [String: Any] {
            let filler = AyuGramPluginBackdrop()
            filler.apply(drawable)
            self.filler = filler
            self.insertSubview(filler, belowSubview: self.picture)
            self.loaded = nil
            return
        }
        let side = [self.node.placement?.width, self.node.placement?.height].compactMap { $0 }.filter { $0 > 0.0 }.min() ?? 24.0
        let padding = self.node.padding
        let size = max(10.0, min(120.0, (side - max(padding.horizontal, padding.vertical)) * 0.8))
        let cover = self.node.props["cover"] as? [String: Any]
        var isDone = false
        AyuGramPluginPictures.load(source, runtime: self.canvas?.runtime, size: size, movesStickers: true, completion: { [weak self] picture in
            guard let self, self.loads == request, picture != nil || cover == nil else {
                return
            }
            isDone = true
            self.show(picture)
        })
        guard let cover, !isDone else {
            return
        }
        AyuGramPluginPictures.load(cover, runtime: self.canvas?.runtime, size: size, movesStickers: false, completion: { [weak self] picture in
            if let self, self.loads == request, !isDone {
                self.show(picture)
            }
        })
    }

    private func show(_ picture: AyuGramPluginPicture?) {
        let isResized = self.loaded?.size != picture?.size
        self.loaded = picture
        self.refresh()
        if isResized {
            self.canvas?.needsLayout()
        }
    }

    private var isSymbol: Bool {
        return self.loaded?.isSymbol ?? false
    }

    private func refresh() {
        if let loaded = self.loaded {
            loaded.show(in: self.picture, tint: self.node.color("tint"), fallback: self.palette.secondary)
        } else {
            AyuGramPluginPicture.clear(self.picture)
        }
        self.setNeedsLayout()
        self.picture.layer.cornerRadius = self.node.number("radius") ?? 0.0
        switch self.node.text("scaleType") ?? "" {
        case "CENTER_CROP":
            self.picture.contentMode = .scaleAspectFill
        case "FIT_XY":
            self.picture.contentMode = .scaleToFill
        case "CENTER":
            self.picture.contentMode = .center
        default:
            self.picture.contentMode = self.isSymbol ? .center : .scaleAspectFit
        }
        self.accessibilityLabel = self.node.text("description")
        self.isAccessibilityElement = self.accessibilityLabel != nil
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        let source = self.node.props["image"] as? [String: Any] ?? [:]
        var size = self.node.numbers("natural", 2).map { CGSize(width: $0[0], height: $0[1]) } ?? AyuGramPluginPictures.size(source) ?? self.loaded?.size ?? CGSize()
        guard size.width > 0.0, size.height > 0.0 else {
            return CGSize(width: padding.horizontal, height: padding.vertical)
        }
        let limits = CGSize(width: min(width.limit ?? 100000.0, self.node.number("maxWidth") ?? 100000.0) - padding.horizontal, height: min(height.limit ?? 100000.0, self.node.number("maxHeight") ?? 100000.0) - padding.vertical)
        let isAdjusted = self.node.flag("adjust") || self.isSymbol == false
        if isAdjusted {
            var scale = min(1.0, limits.width / size.width, limits.height / size.height)
            if self.node.flag("adjust") {
                if width.isExact {
                    scale = limits.width / size.width
                } else if height.isExact {
                    scale = limits.height / size.height
                }
            }
            size = CGSize(width: size.width * max(0.0, scale), height: size.height * max(0.0, scale))
        }
        return CGSize(width: size.width + padding.horizontal, height: size.height + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        self.picture.frame = CGRect(x: padding.left, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal), height: max(0.0, self.bounds.height - padding.vertical))
        self.filler?.frame = self.picture.frame
    }

    override func detached() {
        self.loads += 1
    }
}

final class AyuGramPluginCellElement: AyuGramPluginElement {
    private let plate = UIView()
    private let icon = UIImageView()
    private lazy var title = AyuGramPluginTextBlock(host: self)
    private lazy var detail = AyuGramPluginTextBlock(host: self)
    private lazy var value = AyuGramPluginTextBlock(host: self)
    private let control = UISwitch()
    private let mark = UIImageView()
    private let line = UIView()
    private var source: NSDictionary?
    private var loaded: AyuGramPluginPicture?
    private var loads = 0

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.plate.isUserInteractionEnabled = false
        self.plate.layer.cornerRadius = 7.0
        self.plate.layer.cornerCurve = .continuous
        self.addSubview(self.plate)
        self.icon.contentMode = .scaleAspectFit
        self.icon.clipsToBounds = true
        self.addSubview(self.icon)
        self.control.addTarget(self, action: #selector(self.switched), for: .valueChanged)
        self.addSubview(self.control)
        self.mark.contentMode = .center
        self.mark.image = UIImage(systemName: "checkmark", withConfiguration: UIImage.SymbolConfiguration(pointSize: 16.0, weight: .semibold))
        self.addSubview(self.mark)
        self.line.isUserInteractionEnabled = false
        self.addSubview(self.line)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private var isToggle: Bool {
        return self.node.flag("toggle")
    }

    override var isInteractive: Bool {
        return self.isToggle || super.isInteractive
    }

    private var below: String? {
        return self.node.text("subtitle") ?? (self.isToggle || self.node.flag("detail") ? self.node.text("value") : nil)
    }

    private var aside: String? {
        return self.node.text("subtitle") != nil || !(self.isToggle || self.node.flag("detail")) ? self.node.text("value") : nil
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let palette = self.palette
        let color = self.node.flag("red") ? palette.destructive : (self.node.flag("accent") ? palette.accent : palette.text)
        self.title.set(AyuGramPluginTextStyle(size: 17.0, weight: .regular, color: color, gravity: 0).resolved(self.node).attributed(self.node, palette: palette), lines: self.node.integer("maxLines") ?? 0, truncation: self.node.truncation, isSelectable: false)
        let detailColor = self.node.color("subtitleColor") ?? (self.node.text("subtitle") == nil ? self.node.color("valueColor") : nil) ?? palette.secondary
        self.detail.set(AyuGramPluginTextStyle(size: 14.0, weight: .regular, color: detailColor, gravity: 0).attributed(self.below ?? "", spans: [], node: nil, palette: palette), lines: 0, truncation: .byTruncatingTail, isSelectable: false)
        self.value.set(AyuGramPluginTextStyle(size: 17.0, weight: .regular, color: self.node.color("valueColor") ?? palette.secondary, gravity: 5).attributed(self.aside ?? "", spans: [], node: nil, palette: palette), lines: 1, truncation: .byTruncatingTail, isSelectable: false)
        self.control.isHidden = !self.isToggle
        self.control.isEnabled = self.isActive
        self.control.onTintColor = palette.accent
        if self.control.isOn != self.node.flag("checked") {
            self.control.setOn(self.node.flag("checked"), animated: changed != nil && self.window != nil)
        }
        self.mark.isHidden = !self.node.flag("mark")
        self.mark.tintColor = palette.accent
        self.line.backgroundColor = palette.separator
        self.line.isHidden = !self.node.flag("divider")
        let plate = self.node.color("iconBackground")
        self.plate.isHidden = plate == nil || self.node.props["icon"] == nil
        self.plate.backgroundColor = plate
        let source = self.node.props["icon"] as? [String: Any]
        if (source as NSDictionary?) != self.source {
            self.source = source as NSDictionary?
            self.loads += 1
            let request = self.loads
            self.loaded = nil
            if let source {
                AyuGramPluginPictures.load(source, runtime: self.canvas?.runtime, size: 20.0, movesStickers: true, completion: { [weak self] picture in
                    guard let self, self.loads == request else {
                        return
                    }
                    self.loaded = picture
                    self.showIcon()
                    self.canvas?.needsLayout()
                })
            }
        }
        self.showIcon()
        self.accessibilityLabel = [self.node.text("text"), self.node.text("subtitle"), self.node.text("value")].compactMap { $0 }.joined(separator: ", ")
        self.isAccessibilityElement = !self.isToggle
        self.accessibilityTraits = self.isInteractive ? .button : .staticText
    }

    private func showIcon() {
        guard let loaded = self.loaded else {
            AyuGramPluginPicture.clear(self.icon)
            return
        }
        let palette = self.palette
        let isPlated = self.node.color("iconBackground") != nil
        let fallback = isPlated ? UIColor.white : (self.node.flag("red") ? palette.destructive : (self.node.flag("accent") ? palette.accent : palette.secondary))
        loaded.show(in: self.icon, tint: self.node.color("iconTint"), fallback: fallback)
        let isSmall = max(loaded.size.width, loaded.size.height) < 28.0
        self.icon.contentMode = loaded.sticker != nil ? .scaleAspectFit : (loaded.isSymbol || isPlated || isSmall ? .center : .scaleAspectFill)
        self.setNeedsLayout()
    }

    @objc private func switched() {
        self.change(self.control.isOn)
    }

    private func change(_ value: Bool) {
        let _ = self.node.merge(["checked": NSNumber(value: value)])
        self.control.setOn(value, animated: true)
        self.send("checked", ["value": value])
    }

    override func pressed() {
        if self.isToggle {
            self.change(!self.node.flag("checked"))
        } else {
            super.pressed()
        }
    }

    private struct Parts {
        var icon = CGRect()
        var title = CGRect()
        var detail = CGRect()
        var value = CGRect()
        var height: CGFloat = 0.0
    }

    private func parts(_ width: CGFloat) -> Parts {
        var parts = Parts()
        var left: CGFloat = 16.0
        var right: CGFloat = 16.0
        let media = (self.node.props["icon"] as? [String: Any])?["media"] as? [String: Any]
        let isAvatar = media != nil && media?["emoji"] == nil
        let side: CGFloat = isAvatar ? 40.0 : 28.0
        if self.node.props["icon"] is [String: Any] {
            parts.icon = CGRect(x: left, y: 0.0, width: side, height: side)
            left += side + 14.0
        }
        if self.isToggle {
            right += self.control.intrinsicContentSize.width + 12.0
        } else if self.node.flag("mark") {
            right += 28.0
        }
        let available = max(20.0, width - left - right)
        let natural = self.value.isEmpty ? CGSize() : self.value.size(nil)
        let value = min(natural.width, max(available * 0.35, available - max(self.title.size(nil).width, self.detail.size(nil).width) - 12.0))
        let space = natural.width > 0.0 ? max(20.0, available - value - 12.0) : available
        let title = self.title.size(space)
        let detail = self.detail.size(space)
        let gap: CGFloat = detail.height > 0.0 ? 2.0 : 0.0
        let content = title.height + gap + detail.height
        parts.height = max(isAvatar ? 58.0 : 46.0, max(content, natural.height) + 20.0)
        let y = (parts.height - content) / 2.0
        parts.title = CGRect(x: left, y: y, width: space, height: title.height)
        parts.detail = CGRect(x: left, y: y + title.height + gap, width: space, height: detail.height)
        parts.value = CGRect(x: left + available - value, y: (parts.height - natural.height) / 2.0, width: value, height: natural.height)
        parts.icon.origin.y = (parts.height - side) / 2.0
        return parts
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let limit = width.limit ?? 320.0
        return CGSize(width: limit, height: self.parts(limit).height)
    }

    override func arrange() {
        let parts = self.parts(self.bounds.width)
        let shift = max(0.0, (self.bounds.height - parts.height) / 2.0)
        self.icon.frame = parts.icon.offsetBy(dx: 0.0, dy: shift)
        self.plate.frame = self.icon.frame
        self.icon.layer.cornerRadius = self.icon.contentMode == .scaleAspectFill ? (parts.icon.width > 30.0 ? parts.icon.width / 2.0 : 7.0) : 0.0
        self.title.place(parts.title.offsetBy(dx: 0.0, dy: shift))
        self.detail.place(parts.detail.offsetBy(dx: 0.0, dy: shift))
        self.value.place(parts.value.offsetBy(dx: 0.0, dy: shift))
        let size = self.control.intrinsicContentSize
        self.control.frame = CGRect(x: self.bounds.width - 16.0 - size.width, y: (self.bounds.height - size.height) / 2.0, width: size.width, height: size.height)
        self.mark.frame = CGRect(x: self.bounds.width - 40.0, y: (self.bounds.height - 24.0) / 2.0, width: 24.0, height: 24.0)
        self.line.frame = CGRect(x: parts.title.minX, y: self.bounds.height - UIScreenPixel, width: max(0.0, self.bounds.width - parts.title.minX), height: UIScreenPixel)
    }

    override func detached() {
        self.loads += 1
    }
}
