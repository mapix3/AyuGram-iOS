import Foundation
import UIKit
import Display
import TelegramPresentationData

class AyuGramPluginEditElement: AyuGramPluginElement {
    static func isField(_ node: AyuGramPluginNode) -> Bool {
        return node.integer("maxLines") == 1 || AyuGramPluginEditElement.isSecure(node) || (node.integer("inputType").map { $0 != 0 && $0 & 0x20000 == 0 } ?? false)
    }

    static func isSecure(_ node: AyuGramPluginNode) -> Bool {
        if node.flag("password") {
            return true
        }
        guard let type = node.integer("inputType") else {
            return false
        }
        return (type & 0xf == 1 && [0x80, 0xe0].contains(type & 0xff0)) || (type & 0xf == 2 && type & 0xff0 == 0x10)
    }

    private var stamp: Int?
    private var isShown = false
    private var cursor = NSRange(location: 0, length: 0)
    let plate = UIView()
    let issue = UILabel()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.plate.isUserInteractionEnabled = false
        self.plate.layer.cornerRadius = 10.0
        self.plate.layer.cornerCurve = .continuous
        self.addSubview(self.plate)
        self.issue.font = UIFont.systemFont(ofSize: 12.0)
        self.issue.numberOfLines = 2
        self.addSubview(self.issue)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    var style: AyuGramPluginTextStyle {
        return AyuGramPluginTextStyle(size: 16.0, weight: .regular, color: self.palette.text, gravity: 0).resolved(self.node)
    }

    var insets: AyuGramPluginInsets {
        guard self.node.props["padding"] == nil else {
            return self.node.padding
        }
        var insets = AyuGramPluginInsets()
        (insets.left, insets.top, insets.right, insets.bottom) = (12.0, 10.0, 12.0, 10.0)
        return insets
    }

    var error: CGFloat {
        guard let text = self.node.text("error"), !text.isEmpty else {
            return 0.0
        }
        return self.issue.sizeThatFits(CGSize(width: max(1.0, self.bounds.width), height: 100.0)).height + 4.0
    }

    override var isInteractive: Bool {
        return false
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        self.plate.isHidden = self.node.props["background"] != nil
        self.plate.backgroundColor = self.palette.field
        self.issue.text = self.node.text("error")
        self.issue.textColor = self.palette.destructive
        let stamp = self.node.integer("stamp")
        if !self.isShown || stamp != self.stamp {
            self.isShown = true
            self.stamp = stamp
            self.show(self.node.text("text") ?? "")
        } else {
            let _ = self.node.merge(["text": self.shown])
        }
    }

    var shown: String {
        return ""
    }

    func show(_ text: String) {
    }

    func limited(_ text: String, _ range: NSRange, _ replacement: String) -> Bool {
        guard let limit = self.node.integer("maxLength"), limit > 0 else {
            return true
        }
        let length = (text as NSString).length - range.length + (replacement as NSString).length
        return length <= limit || replacement.isEmpty
    }

    func edited(_ text: String, _ range: NSRange) {
        let _ = self.node.merge(["text": text])
        self.cursor = range
        self.send("text", ["value": text, "start": range.location, "end": range.location + range.length])
    }

    func selected(_ text: String, _ range: NSRange) {
        guard self.cursor != range, text == self.node.text("text") ?? "" else {
            return
        }
        self.cursor = range
        self.send("select", ["start": range.location, "end": range.location + range.length])
    }

    var selection: NSRange? {
        guard let values = self.node.props["selection"] as? [Any] else {
            return nil
        }
        let numbers = values.compactMap { ($0 as? NSNumber)?.intValue }
        guard let first = numbers.first else {
            return nil
        }
        let length = (self.shown as NSString).length
        let start = max(0, min(length, first))
        return NSRange(location: start, length: max(0, min(length, numbers.count > 1 ? numbers[1] : first) - start))
    }

    func focused(_ value: Bool) {
        let _ = self.node.merge(["focused": NSNumber(value: value)])
        self.send("focus", ["value": value])
    }

    func configure(_ input: UIView) {
        let type = self.node.integer("inputType") ?? 1
        let setting = AyuGramPluginInputSetting(type: type, ime: self.node.integer("ime") ?? 0)
        if let field = input as? UITextField {
            field.keyboardType = setting.keyboard
            field.returnKeyType = setting.returnKey
            field.autocapitalizationType = setting.capitals
            field.autocorrectionType = setting.correction
            field.keyboardAppearance = self.palette.isDark ? .dark : .light
        } else if let view = input as? UITextView {
            view.keyboardType = setting.keyboard
            view.autocapitalizationType = setting.capitals
            view.autocorrectionType = setting.correction
            view.keyboardAppearance = self.palette.isDark ? .dark : .light
        }
    }

    func follow(_ input: UIView, _ changed: Set<String>?) {
        guard changed == nil || changed?.contains("focused") == true else {
            return
        }
        guard let value = self.node.props["focused"] as? NSNumber else {
            return
        }
        DispatchQueue.main.async {
            if value.boolValue, !input.isFirstResponder, self.window != nil {
                input.becomeFirstResponder()
            } else if !value.boolValue, input.isFirstResponder {
                input.resignFirstResponder()
            }
        }
    }
}

struct AyuGramPluginInputSetting {
    let type: Int
    let ime: Int

    var keyboard: UIKeyboardType {
        switch self.type & 0xf {
        case 2:
            return self.type & 0x1000 != 0 ? .numbersAndPunctuation : (self.type & 0x2000 != 0 ? .decimalPad : .numberPad)
        case 3:
            return .phonePad
        case 1 where self.type & 0xff0 == 0x10:
            return .URL
        case 1 where self.type & 0xff0 == 0x20:
            return .emailAddress
        default:
            return .default
        }
    }

    var returnKey: UIReturnKeyType {
        switch self.ime & 0xff {
        case 2:
            return .go
        case 3:
            return .search
        case 4:
            return .send
        case 5:
            return .next
        default:
            return .done
        }
    }

    var capitals: UITextAutocapitalizationType {
        if self.type & 0x1000 != 0, self.type & 0xf == 1 {
            return .allCharacters
        }
        if self.type & 0x2000 != 0, self.type & 0xf == 1 {
            return .words
        }
        return self.type & 0x4000 != 0 ? .sentences : .none
    }

    var correction: UITextAutocorrectionType {
        return self.type & 0x80000 != 0 || self.type & 0xff0 != 0 ? .no : .default
    }
}

final class AyuGramPluginFieldElement: AyuGramPluginEditElement, UITextFieldDelegate {
    private let field = UITextField()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.field.delegate = self
        self.field.addTarget(self, action: #selector(self.changedText), for: .editingChanged)
        self.addSubview(self.field)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let style = self.style
        self.field.font = style.font(self.node)
        self.field.textColor = style.color
        self.field.tintColor = self.palette.accent
        self.field.textAlignment = AyuGramPluginTextStyle.alignment(style.gravity)
        self.field.isSecureTextEntry = AyuGramPluginEditElement.isSecure(self.node)
        self.field.isEnabled = self.isActive
        self.field.clearButtonMode = .whileEditing
        self.field.attributedPlaceholder = NSAttributedString(string: self.node.text("hint") ?? "", attributes: [.foregroundColor: self.node.color("hintColor") ?? self.palette.placeholder, .font: style.font(self.node)])
        self.configure(self.field)
        self.follow(self.field, changed)
        if changed?.contains("selection") == true, let range = self.selection, let start = self.field.position(from: self.field.beginningOfDocument, offset: range.location), let end = self.field.position(from: start, offset: range.length) {
            self.field.selectedTextRange = self.field.textRange(from: start, to: end)
        }
    }

    override var shown: String {
        return self.field.text ?? ""
    }

    override func show(_ text: String) {
        if self.field.text != text {
            self.field.text = text
        }
    }

    private var range: NSRange {
        guard let range = self.field.selectedTextRange else {
            return NSRange(location: (self.shown as NSString).length, length: 0)
        }
        return NSRange(location: self.field.offset(from: self.field.beginningOfDocument, to: range.start), length: self.field.offset(from: range.start, to: range.end))
    }

    @objc private func changedText() {
        self.edited(self.shown, self.range)
    }

    func textFieldDidChangeSelection(_ textField: UITextField) {
        self.selected(self.shown, self.range)
    }

    func textField(_ textField: UITextField, shouldChangeCharactersIn range: NSRange, replacementString string: String) -> Bool {
        return self.limited(textField.text ?? "", range, string)
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        self.send("submit")
        if (self.node.integer("ime") ?? 0) & 0xff != 5 {
            textField.resignFirstResponder()
        }
        return false
    }

    func textFieldDidBeginEditing(_ textField: UITextField) {
        self.focused(true)
    }

    func textFieldDidEndEditing(_ textField: UITextField) {
        self.focused(false)
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let insets = self.insets
        let line = self.style.font(self.node).lineHeight.rounded(.up)
        return CGSize(width: width.limit ?? 220.0, height: line + insets.vertical + self.error)
    }

    override func arrange() {
        let insets = self.insets
        let error = self.error
        let height = max(0.0, self.bounds.height - error)
        self.plate.frame = CGRect(x: 0.0, y: 0.0, width: self.bounds.width, height: height)
        self.field.frame = CGRect(x: insets.left, y: 0.0, width: max(0.0, self.bounds.width - insets.horizontal), height: height)
        self.issue.frame = CGRect(x: 2.0, y: height + 4.0, width: max(0.0, self.bounds.width - 4.0), height: max(0.0, error - 4.0))
    }
}

final class AyuGramPluginAreaElement: AyuGramPluginEditElement, UITextViewDelegate {
    private let area = UITextView()
    private let hint = UILabel()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.area.delegate = self
        self.area.backgroundColor = .clear
        self.area.textContainerInset = UIEdgeInsets()
        self.area.textContainer.lineFragmentPadding = 0.0
        self.hint.numberOfLines = 0
        self.hint.isUserInteractionEnabled = false
        self.addSubview(self.hint)
        self.addSubview(self.area)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let style = self.style
        self.area.font = style.font(self.node)
        self.area.textColor = style.color
        self.area.tintColor = self.palette.accent
        self.area.textAlignment = AyuGramPluginTextStyle.alignment(style.gravity)
        self.area.isEditable = self.isActive
        self.hint.font = style.font(self.node)
        self.hint.textAlignment = self.area.textAlignment
        self.hint.textColor = self.node.color("hintColor") ?? self.palette.placeholder
        self.hint.text = self.node.text("hint")
        self.configure(self.area)
        self.follow(self.area, changed)
        if changed?.contains("selection") == true, let range = self.selection {
            self.area.selectedRange = range
        }
        self.updateHint()
    }

    override var shown: String {
        return self.area.text
    }

    override func show(_ text: String) {
        if self.area.text != text {
            self.area.text = text
        }
        self.updateHint()
    }

    private func updateHint() {
        self.hint.isHidden = !self.area.text.isEmpty
    }

    func textView(_ textView: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {
        return self.limited(textView.text, range, text)
    }

    func textViewDidChange(_ textView: UITextView) {
        self.updateHint()
        self.edited(textView.text, textView.selectedRange)
        self.canvas?.needsLayout()
    }

    func textViewDidChangeSelection(_ textView: UITextView) {
        self.selected(textView.text, textView.selectedRange)
    }

    func textViewDidBeginEditing(_ textView: UITextView) {
        self.focused(true)
    }

    func textViewDidEndEditing(_ textView: UITextView) {
        self.focused(false)
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let insets = self.insets
        let line = self.style.font(self.node).lineHeight.rounded(.up)
        let limit = max(1.0, (width.limit ?? 220.0) - insets.horizontal)
        let bounds = CGSize(width: limit, height: .greatestFiniteMagnitude)
        var content = max(line, self.area.sizeThatFits(bounds).height)
        if self.area.text.isEmpty {
            content = max(content, self.hint.sizeThatFits(bounds).height)
        }
        content = max(content, line * CGFloat(max(1, min(30, self.node.integer("minLines") ?? 1))))
        let lines = self.node.integer("maxLines") ?? 0
        content = min(content, line * CGFloat(lines > 0 ? min(60, lines) : 14))
        return CGSize(width: width.limit ?? 220.0, height: content.rounded(.up) + insets.vertical + self.error)
    }

    override func arrange() {
        let insets = self.insets
        let error = self.error
        let height = max(0.0, self.bounds.height - error)
        self.plate.frame = CGRect(x: 0.0, y: 0.0, width: self.bounds.width, height: height)
        let area = CGRect(x: insets.left, y: insets.top, width: max(0.0, self.bounds.width - insets.horizontal), height: max(0.0, height - insets.vertical))
        self.area.frame = area
        self.hint.frame = CGRect(x: area.minX, y: area.minY, width: area.width, height: min(area.height, self.hint.sizeThatFits(CGSize(width: area.width, height: .greatestFiniteMagnitude)).height))
        self.issue.frame = CGRect(x: 2.0, y: height + 4.0, width: max(0.0, self.bounds.width - 4.0), height: max(0.0, error - 4.0))
    }
}

final class AyuGramPluginCanvas: UIView {
    static let fallback = AyuGramPluginPalette(theme: defaultPresentationTheme)

    let surface: Int64
    weak var runtime: AyuGramPythonRuntime?
    let root: AyuGramPluginNode
    private(set) var palette: AyuGramPluginPalette
    private var elements: [Int64: AyuGramPluginElement] = [:]
    private lazy var engine = AyuGramPluginLayout(measure: { [weak self] node, width, height in
        return self?.elements[node.id]?.measure(width, height) ?? CGSize()
    })
    private var isPending = false
    private var isReporting = false
    private var isClosed = false
    private var reported: [Int64: CGRect] = [:]
    private var origin: CGPoint?
    private var moving: [ObjectIdentifier: AyuGramPluginElement] = [:]
    private var clock: ConstantDisplayLinkAnimator?
    private var glide = 0.0
    private var settled = Set<ObjectIdentifier>()
    private var seals: [Int64: UIImageView] = [:]
    private(set) weak var stand: UIView?
    var isSealed = false
    var isRow = false
    var resized: (() -> Void)?
    var arranged: (() -> Void)?

    init?(surface: Int64, runtime: AyuGramPythonRuntime, tree: [String: Any], palette: AyuGramPluginPalette) {
        guard let root = AyuGramPluginNode(tree) else {
            return nil
        }
        self.surface = surface
        self.runtime = runtime
        self.root = root
        self.palette = palette
        super.init(frame: CGRect())
        self.sync()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func send(_ view: Int64, _ name: String, _ data: [String: Any]) {
        self.runtime?.view(surface: self.surface, view: view, name: name, data: data)
    }

    func send(_ view: Int64, _ name: String, _ data: [String: Any], completion: @escaping () -> Void) {
        guard let runtime = self.runtime else {
            completion()
            return
        }
        runtime.view(surface: self.surface, view: view, name: name, data: data, completion: completion)
    }

    func ask(_ view: Int64, event: String, _ name: String, _ data: [String: Any], timeout: Double, completion: @escaping (Any?) -> Void) {
        guard let runtime = self.runtime else {
            completion(nil)
            return
        }
        runtime.question(event, surface: self.surface, view: view, name: name, data: data, timeout: timeout, completion: completion)
    }

    func repaint(_ palette: AyuGramPluginPalette) {
        self.palette = palette
        for element in self.elements.values {
            element.apply(nil)
        }
        for seal in self.seals.values {
            self.paint(seal)
        }
        self.needsLayout()
    }

    func restage(_ stand: UIView) {
        self.stand = stand
        for element in self.elements.values {
            element.restage()
        }
    }

    private func paint(_ seal: UIImageView) {
        seal.tintColor = self.palette.secondary
        seal.backgroundColor = self.isRow ? .clear : self.palette.block.withAlphaComponent(0.85)
    }

    private func attach(_ seal: UIImageView, to element: AyuGramPluginElement) {
        let bounds = element.bounds
        guard !self.isRow else {
            seal.center = element.convert(CGPoint(x: bounds.minX, y: bounds.midY), to: self).applying(CGAffineTransform(translationX: 8.0, y: 0.0))
            seal.alpha = element.isHidden ? 0.0 : element.alpha
            return
        }
        let corner = element.convert(CGPoint(x: bounds.maxX, y: bounds.minY), to: self)
        let inset: CGFloat = min(bounds.width, bounds.height) < 30.0 ? -2.0 : 7.0
        let x = max(9.0, min(self.bounds.width - 9.0, corner.x - inset))
        let y = max(self.safeAreaInsets.top + 9.0, min(self.bounds.height - 9.0, corner.y + inset))
        seal.center = CGPoint(x: x, y: y)
        seal.alpha = element.isHidden ? 0.0 : element.alpha
    }

    private var stamped: [AyuGramPluginNode] {
        let nodes = self.root.children.flatMap { node -> [AyuGramPluginNode] in
            return node.isHidden ? [] : node.integer("dock") == nil ? [node] : node.children
        }
        return nodes.filter { !$0.isHidden && $0.frame.width >= 2.0 && $0.frame.height >= 2.0 }
    }

    var docks: [(edge: Int, element: AyuGramPluginElement)] {
        return self.root.children.compactMap { node in
            guard let edge = node.integer("dock"), edge != 0, !node.isHidden, node.frame.width >= 2.0, node.frame.height >= 2.0, let element = self.elements[node.id] else {
                return nil
            }
            return (edge, element)
        }
    }

    private func seal() {
        guard self.isSealed || self.isRow else {
            return
        }
        var alive = Set<Int64>()
        for node in self.stamped {
            guard let element = self.elements[node.id] else {
                continue
            }
            alive.insert(node.id)
            let seal: UIImageView
            if let current = self.seals[node.id] {
                seal = current
            } else {
                seal = UIImageView(image: UIImage(systemName: "puzzlepiece.extension.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 7.0, weight: .semibold)))
                seal.contentMode = .center
                seal.bounds = CGRect(x: 0.0, y: 0.0, width: 14.0, height: 14.0)
                seal.layer.cornerRadius = 7.0
                seal.isUserInteractionEnabled = false
                self.paint(seal)
                self.seals[node.id] = seal
            }
            if seal.superview !== self || self.subviews.first === seal {
                self.addSubview(seal)
            }
            self.attach(seal, to: element)
        }
        for (id, seal) in self.seals where !alive.contains(id) {
            seal.removeFromSuperview()
            self.seals.removeValue(forKey: id)
        }
    }

    func posed(_ element: AyuGramPluginElement) {
        guard !self.seals.isEmpty else {
            return
        }
        for node in element.node.integer("dock") == nil ? [element.node] : element.node.children {
            if let seal = self.seals[node.id], let item = self.elements[node.id] {
                self.attach(seal, to: item)
            }
        }
    }

    func follow(_ element: AyuGramPluginElement) {
        self.moving[ObjectIdentifier(element)] = element
        self.syncClock()
    }

    private func syncClock() {
        let isMoving = !self.moving.isEmpty && !self.isClosed && self.window != nil
        if isMoving, self.clock == nil {
            self.clock = ConstantDisplayLinkAnimator(update: { [weak self] in
                self?.step()
            })
        }
        self.clock?.isPaused = !isMoving
    }

    private func step() {
        let now = CACurrentMediaTime()
        self.moving = self.moving.filter { $0.value.canvas === self && $0.value.step(at: now) }
        self.syncClock()
    }

    func needsLayout() {
        guard !self.isPending else {
            return
        }
        self.isPending = true
        DispatchQueue.main.async { [weak self] in
            guard let self else {
                return
            }
            self.isPending = false
            self.resized?()
        }
    }

    private func sync() {
        var alive = Set<Int64>()
        func visit(_ node: AyuGramPluginNode, _ parent: AyuGramPluginElement?, _ previous: UIView?) -> UIView {
            alive.insert(node.id)
            let element: AyuGramPluginElement
            let kind = AyuGramPluginElement.type(for: node)
            if let current = self.elements[node.id], current.node === node, type(of: current) == kind {
                element = current
            } else {
                if let old = self.elements[node.id] {
                    self.moving.removeValue(forKey: ObjectIdentifier(old))
                    old.retire()
                    old.detached()
                    old.removeFromSuperview()
                }
                element = kind.init(node: node, canvas: self)
                self.elements[node.id] = element
            }
            if element.revision != node.revision {
                element.revision = node.revision
                element.apply(nil)
            }
            if let parent {
                parent.raise(element, over: previous)
            } else if element.superview !== self {
                self.addSubview(element)
            }
            var last: UIView?
            for child in node.children {
                last = visit(child, element, last)
            }
            return element
        }
        let _ = visit(self.root, nil, nil)
        for (id, element) in self.elements where !alive.contains(id) {
            element.retire()
            element.detached()
            element.removeFromSuperview()
            self.elements.removeValue(forKey: id)
            self.moving.removeValue(forKey: ObjectIdentifier(element))
        }
    }

    func update(_ changes: [[String: Any]]) {
        var needsLayout = false
        var needsSync = false
        var jumping: [AyuGramPluginScrollElement] = []
        for change in changes {
            guard let id = (change["id"] as? NSNumber)?.int64Value else {
                continue
            }
            if let glide = ((change["props"] as? [String: Any])?["glide"] as? NSNumber)?.pluginLength, glide > 0.0 {
                self.glide = max(self.glide, min(2.0, Double(glide) / 1000.0))
                needsLayout = true
            }
            if (change["full"] as? NSNumber)?.boolValue == true, let updated = AyuGramPluginNode(change) {
                var known: [Int64: AyuGramPluginNode] = [:]
                self.root.walk { known[$0.id] = $0 }
                if let target = known[id] {
                    target.replace(with: updated, reusing: known)
                    needsSync = true
                }
            } else if let element = self.elements[id] {
                if let layout = change["layout"] {
                    element.node.relocate(layout as? [String: Any])
                    needsLayout = true
                }
                let changed = element.node.merge(change["props"] as? [String: Any] ?? [:])
                guard !changed.isEmpty else {
                    continue
                }
                if type(of: element) == AyuGramPluginElement.type(for: element.node) {
                    element.apply(changed)
                    if changed.contains("jump"), let element = element as? AyuGramPluginScrollElement {
                        jumping.append(element)
                    }
                } else {
                    needsSync = true
                }
                if !changed.isSubset(of: AyuGramPluginElement.visual) {
                    needsLayout = true
                }
            }
        }
        if needsSync {
            self.sync()
        }
        if needsSync || needsLayout {
            self.needsLayout()
        } else if !self.isPending {
            for element in jumping {
                element.land()
            }
        }
    }

    func fit(width: AyuGramPluginSpan, height: AyuGramPluginSpan) -> CGSize {
        self.root.frame.origin = CGPoint()
        return self.engine.fit(self.root, width: width, height: height)
    }

    func arrange() {
        let glide = self.window == nil ? 0.0 : self.glide
        self.glide = 0.0
        var settled = Set<ObjectIdentifier>()
        var fresh: [AyuGramPluginElement] = []
        func visit(_ node: AyuGramPluginNode, isShown: Bool, _ body: (AyuGramPluginElement, CGRect, Bool) -> Void) {
            let isShown = isShown && !node.isHidden
            if let element = self.elements[node.id] {
                body(element, node.frame, isShown)
            }
            for child in node.children {
                visit(child, isShown: isShown, body)
            }
        }
        visit(self.root, isShown: true) { element, frame, isShown in
            let key = ObjectIdentifier(element)
            if isShown {
                settled.insert(key)
            }
            if glide <= 0.0 {
                element.place(frame)
            } else if !self.settled.contains(key) {
                UIView.performWithoutAnimation {
                    element.place(frame)
                }
                if isShown {
                    fresh.append(element)
                }
            }
        }
        if glide > 0.0 {
            let known = self.settled
            for element in fresh {
                element.fade(glide)
            }
            UIView.animate(withDuration: glide, delay: 0.0, options: [.beginFromCurrentState, .allowUserInteraction, .curveEaseInOut], animations: {
                visit(self.root, isShown: true) { element, frame, _ in
                    if known.contains(ObjectIdentifier(element)) {
                        element.place(frame)
                    }
                }
            })
        }
        self.settled = settled
        self.seal()
        self.arranged?()
        self.planReport()
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        self.syncClock()
        if self.window != nil {
            self.planReport()
        }
    }

    private func planReport() {
        guard !self.isReporting else {
            return
        }
        self.isReporting = true
        DispatchQueue.main.async { [weak self] in
            self?.isReporting = false
            self?.report()
        }
    }

    private func report() {
        guard !self.isClosed, !self.bounds.isEmpty else {
            return
        }
        var frames: [[Any]] = []
        var known: [Int64: CGRect] = [:]
        func visit(_ node: AyuGramPluginNode) {
            guard !node.isGone else {
                return
            }
            let frame = node.frame
            known[node.id] = frame
            if self.reported[node.id] != frame {
                frames.append([node.id, Double(frame.minX), Double(frame.minY), Double(frame.width), Double(frame.height)])
            }
            for child in node.children {
                visit(child)
            }
        }
        visit(self.root)
        self.reported = known
        let origin = self.convert(CGPoint(), to: nil)
        guard !frames.isEmpty || origin != self.origin else {
            return
        }
        self.origin = origin
        self.send(0, "frames", ["frames": frames, "origin": [Double(origin.x), Double(origin.y)]])
    }

    func takesDrags(at point: CGPoint) -> Bool {
        var view = self.hitTest(point, with: nil)
        while let current = view, current !== self {
            if current is UISlider {
                return true
            }
            view = current.superview
        }
        return false
    }

    func close() {
        self.isClosed = true
        self.moving = [:]
        self.syncClock()
        for element in self.elements.values {
            element.retire()
            element.detached()
        }
    }
}
