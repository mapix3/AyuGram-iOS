import Foundation
import UIKit
import Display
import AccountContext

final class AyuGramPluginWheelElement: AyuGramPluginElement, UIPickerViewDataSource, UIPickerViewDelegate {
    private let wheel = UIPickerView()
    private var items: [String] = []

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.wheel.dataSource = self
        self.wheel.delegate = self
        self.addSubview(self.wheel)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var takesTouches: Bool {
        return true
    }

    private var font: UIFont {
        return UIFont.systemFont(ofSize: max(10.0, min(40.0, self.node.number("textSize") ?? 20.0)))
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        self.wheel.isUserInteractionEnabled = self.isActive
        self.wheel.overrideUserInterfaceStyle = self.palette.isDark ? .dark : .light
        let items = (self.node.props["items"] as? [Any] ?? []).prefix(20000).map { ($0 as? String) ?? String(describing: $0) }
        if items != self.items || changed == nil || changed?.contains("textColor") == true || changed?.contains("textSize") == true {
            self.items = items
            self.wheel.reloadAllComponents()
        }
        let index = max(0, min(self.items.count - 1, self.node.integer("index") ?? 0))
        if !self.items.isEmpty, self.wheel.selectedRow(inComponent: 0) != index {
            self.wheel.selectRow(index, inComponent: 0, animated: changed != nil && self.window != nil)
        }
    }

    func numberOfComponents(in pickerView: UIPickerView) -> Int {
        return 1
    }

    func pickerView(_ pickerView: UIPickerView, numberOfRowsInComponent component: Int) -> Int {
        return self.items.count
    }

    func pickerView(_ pickerView: UIPickerView, rowHeightForComponent component: Int) -> CGFloat {
        return (self.font.lineHeight + 10.0).rounded(.up)
    }

    func pickerView(_ pickerView: UIPickerView, viewForRow row: Int, forComponent component: Int, reusing view: UIView?) -> UIView {
        let label = (view as? UILabel) ?? UILabel()
        label.textAlignment = .center
        label.adjustsFontSizeToFitWidth = true
        label.minimumScaleFactor = 0.6
        label.font = self.font
        label.textColor = self.node.color("textColor") ?? self.palette.text
        label.text = row < self.items.count ? self.items[row] : ""
        return label
    }

    func pickerView(_ pickerView: UIPickerView, didSelectRow row: Int, inComponent component: Int) {
        let _ = self.node.merge(["index": NSNumber(value: row)])
        self.send("picked", ["index": row])
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        var widest: CGFloat = 0.0
        for item in self.items.prefix(200) {
            widest = max(widest, (item as NSString).size(withAttributes: [.font: self.font]).width)
        }
        return CGSize(width: max(64.0, widest.rounded(.up) + 40.0) + padding.horizontal, height: 160.0 + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        self.wheel.frame = CGRect(x: padding.left, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal), height: max(0.0, self.bounds.height - padding.vertical))
    }
}

final class AyuGramPluginDateElement: AyuGramPluginElement {
    private let picker = UIDatePicker()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.picker.timeZone = TimeZone(secondsFromGMT: 0)
        self.picker.addTarget(self, action: #selector(self.changed), for: .valueChanged)
        self.addSubview(self.picker)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var takesTouches: Bool {
        return true
    }

    private func date(_ name: String) -> Date? {
        guard let value = (self.node.props[name] as? NSNumber)?.doubleValue, value.isFinite, abs(value) < 100_000_000_000.0 else {
            return nil
        }
        return Date(timeIntervalSince1970: value)
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        let mode = self.node.text("mode") ?? "date"
        self.picker.isEnabled = self.isActive
        self.picker.datePickerMode = mode == "time" ? .time : .date
        self.picker.preferredDatePickerStyle = mode == "calendar" ? .inline : .wheels
        self.picker.overrideUserInterfaceStyle = self.palette.isDark ? .dark : .light
        self.picker.tintColor = self.palette.accent
        if mode == "time" {
            self.picker.locale = Locale(identifier: self.node.flag("full") ? "en_GB" : "en_US")
        }
        let least = self.date("min")
        let most = self.date("max")
        self.picker.minimumDate = least
        self.picker.maximumDate = most.flatMap { most in least.map { most >= $0 } ?? true ? most : nil }
        if let value = self.date("value"), value != self.picker.date {
            self.picker.setDate(value, animated: changed != nil && self.window != nil)
        }
    }

    @objc private func changed() {
        let value = Int64(self.picker.date.timeIntervalSince1970)
        let _ = self.node.merge(["value": NSNumber(value: value)])
        self.send("picked", ["value": value])
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let padding = self.node.padding
        let limit = max(200.0, (width.limit ?? 320.0) - padding.horizontal)
        let fitted = self.picker.sizeThatFits(CGSize(width: limit, height: 1000.0))
        return CGSize(width: min(limit, max(280.0, fitted.width)) + padding.horizontal, height: max(self.node.text("mode") == "calendar" ? 330.0 : 180.0, fitted.height) + padding.vertical)
    }

    override func arrange() {
        let padding = self.node.padding
        self.picker.frame = CGRect(x: padding.left, y: padding.top, width: max(0.0, self.bounds.width - padding.horizontal), height: max(0.0, self.bounds.height - padding.vertical))
    }
}

final class AyuGramPluginColorElement: AyuGramPluginElement, UIColorPickerViewControllerDelegate {
    private let rim = CAShapeLayer()
    private let well = CAShapeLayer()

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.rim.fillColor = UIColor.clear.cgColor
        self.rim.lineWidth = 3.0
        self.layer.addSublayer(self.rim)
        self.layer.addSublayer(self.well)
        self.isAccessibilityElement = true
        self.accessibilityTraits = .button
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isInteractive: Bool {
        return true
    }

    private var color: UIColor {
        return self.node.color("value") ?? .white
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.rim.strokeColor = self.palette.separator.cgColor
        self.well.fillColor = self.color.cgColor
        CATransaction.commit()
    }

    override func pressed() {
        guard self.isActive, let context = self.canvas?.runtime?.manager?.context else {
            return
        }
        let picker = UIColorPickerViewController()
        picker.selectedColor = self.color
        picker.supportsAlpha = self.node.flag("translucent")
        picker.delegate = self
        picker.overrideUserInterfaceStyle = self.palette.isDark ? .dark : .light
        context.sharedContext.applicationBindings.presentNativeController(picker)
    }

    private static func value(_ color: UIColor, keepsAlpha: Bool) -> Int64 {
        var red: CGFloat = 0.0
        var green: CGFloat = 0.0
        var blue: CGFloat = 0.0
        var alpha: CGFloat = 1.0
        let _ = color.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
        let byte: (CGFloat) -> Int64 = { Int64((max(0.0, min(1.0, $0)) * 255.0).rounded()) }
        return (keepsAlpha ? byte(alpha) : 255) << 24 | byte(red) << 16 | byte(green) << 8 | byte(blue)
    }

    func colorPickerViewController(_ viewController: UIColorPickerViewController, didSelect color: UIColor, continuously: Bool) {
        let value = AyuGramPluginColorElement.value(color, keepsAlpha: self.node.flag("translucent"))
        guard value != (self.node.props["value"] as? NSNumber).map({ $0.int64Value & 0xffffffff }) else {
            return
        }
        self.apply(self.node.merge(["value": NSNumber(value: value)]))
        self.send("picked", ["value": value])
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        return CGSize(width: 44.0, height: 44.0)
    }

    override func arrange() {
        let side = max(0.0, min(self.bounds.width, self.bounds.height))
        let area = CGRect(x: (self.bounds.width - side) / 2.0, y: (self.bounds.height - side) / 2.0, width: side, height: side)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.rim.path = UIBezierPath(ovalIn: area.insetBy(dx: min(side / 2.0, 3.5), dy: min(side / 2.0, 3.5))).cgPath
        self.well.path = UIBezierPath(ovalIn: area.insetBy(dx: min(side / 2.0, 7.0), dy: min(side / 2.0, 7.0))).cgPath
        CATransaction.commit()
    }
}
