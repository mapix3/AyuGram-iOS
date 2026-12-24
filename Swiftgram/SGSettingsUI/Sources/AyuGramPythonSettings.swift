import Foundation
import UIKit
import AsyncDisplayKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import ItemListUI
import PresentationDataUtils
import PromptUI
import SGSimpleSettings
import SGStrings

struct AyuGramPythonMask {
    let pattern: String

    func accepts(_ text: String) -> Bool {
        guard !text.isEmpty, !self.pattern.isEmpty, let expression = try? NSRegularExpression(pattern: "\\A(?:" + self.pattern + ")\\z") else {
            return true
        }
        var isAccepted = false
        expression.enumerateMatches(in: text, options: [.reportCompletion], range: NSRange(location: 0, length: (text as NSString).length), using: { match, flags, _ in
            if match != nil || flags.contains(.hitEnd) {
                isAccepted = true
            }
        })
        return isAccepted
    }

    var isNumeric: Bool {
        return !self.pattern.isEmpty && self.accepts("1") && !["a", "Я", "-", ".", ",", " ", "+"].contains(where: { self.accepts($0) || self.accepts("1" + $0) })
    }
}

final class AyuGramPluginInlineItem: ListViewItem, ItemListItem {
    let presentationData: ItemListPresentationData
    let inline: AyuGramPluginInline
    let sectionId: ItemListSectionId
    var isAlwaysPlain: Bool { true }

    init(presentationData: ItemListPresentationData, inline: AyuGramPluginInline, sectionId: ItemListSectionId) {
        self.presentationData = presentationData
        self.inline = inline
        self.sectionId = sectionId
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramPluginInlineNode()
            let layout = node.update(self, params: params)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramPluginInlineNode else {
                return
            }
            completion(node.update(self, params: params), { _ in })
        }
    }
}

private final class AyuGramPluginInlineNode: ListViewItemNode {
    private let block = UIView()
    private var inline: AyuGramPluginInline?

    init() {
        super.init(layerBacked: false)
        self.block.clipsToBounds = true
        self.block.layer.cornerCurve = .continuous
        self.view.addSubview(self.block)
    }

    func update(_ item: AyuGramPluginInlineItem, params: ListViewItemLayoutParams) -> ListViewItemNodeLayout {
        if self.inline !== item.inline {
            if let canvas = self.inline?.canvas, canvas.superview === self.block {
                canvas.removeFromSuperview()
            }
            self.inline = item.inline
        }
        if item.inline.canvas.superview !== self.block {
            self.block.addSubview(item.inline.canvas)
        }
        let width = max(80.0, params.width - params.leftInset - params.rightInset)
        let height = item.inline.height(width)
        self.block.backgroundColor = item.presentationData.theme.list.itemBlocksBackgroundColor
        self.block.layer.cornerRadius = AyuLegacyUI.isEnabled ? 11.0 : 26.0
        self.block.isHidden = height <= 0.0
        self.block.frame = CGRect(x: params.leftInset, y: 5.0, width: width, height: height)
        item.inline.place(CGRect(x: 0.0, y: 0.0, width: width, height: height))
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: height > 0.0 ? height + 10.0 : 0.0), insets: .zero)
    }
}

private final class AyuGramPythonSettingIcons {
    private let runtime: () -> AyuGramPythonRuntime?
    private var images: [NSDictionary: UIImage] = [:]
    private var loading = Set<NSDictionary>()
    var changed: (() -> Void)?

    init(runtime: @escaping () -> AyuGramPythonRuntime?) {
        self.runtime = runtime
    }

    private static let colors = [AyuGramRowColor.blue, AyuGramRowColor.purple, AyuGramRowColor.teal, AyuGramRowColor.green, AyuGramRowColor.orange, AyuGramRowColor.indigo, AyuGramRowColor.pink, AyuGramRowColor.gray]

    func image(_ value: Any?, isRed: Bool) -> UIImage? {
        guard let value = value as? [String: Any], !value.isEmpty else {
            return nil
        }
        if let name = value.text("icon") {
            let key = ["icon": name, "red": isRed] as NSDictionary
            if let known = self.images[key] {
                return known
            }
            let index = name.unicodeScalars.reduce(0, { ($0 &* 31 &+ Int($1.value)) & 0xffff }) % AyuGramPythonSettingIcons.colors.count
            let image = ayuGramRowIcon(AyuGramPluginIcons.symbol(for: name), color: isRed ? AyuGramRowColor.red : AyuGramPythonSettingIcons.colors[index])
            self.keep(image, for: key)
            return image
        }
        let key = value as NSDictionary
        if let known = self.images[key] {
            return known
        }
        if self.loading.insert(key).inserted {
            AyuGramPluginPictures.load(value, runtime: self.runtime(), size: 20.0, completion: { [weak self] picture in
                guard let self, let picture else {
                    return
                }
                self.keep(AyuGramPythonSettingIcons.fitted(picture.image), for: key)
                self.changed?()
            })
        }
        return self.images[key]
    }

    private func keep(_ image: UIImage?, for key: NSDictionary) {
        if self.images.count >= 400 {
            self.images.removeAll()
            self.loading.removeAll()
        }
        self.images[key] = image
    }

    private static func fitted(_ image: UIImage) -> UIImage {
        let size = CGSize(width: 29.0, height: 29.0)
        return UIGraphicsImageRenderer(size: size).image { _ in
            UIBezierPath(roundedRect: CGRect(origin: CGPoint(), size: size), cornerRadius: 7.0).addClip()
            let scale = max(size.width / max(1.0, image.size.width), size.height / max(1.0, image.size.height))
            let fitted = CGSize(width: image.size.width * scale, height: image.size.height * scale)
            image.draw(in: CGRect(x: (size.width - fitted.width) / 2.0, y: (size.height - fitted.height) / 2.0, width: fitted.width, height: fitted.height))
        }
    }
}

private struct AyuGramPythonSettingRow: Equatable {
    enum Kind: Equatable {
        case header
        case footer
        case toggle(Bool)
        case selector([String], Int)
        case input(String)
        case field(String, limit: Int, mask: String, isMultiline: Bool)
        case text(isAccent: Bool, isRed: Bool, opens: Bool, isClickable: Bool)
        case action(String)
        case custom(revision: Int)
    }

    let id: Int
    let section: Int32
    let index: Int
    let key: String
    let title: String
    let detail: String?
    let icon: UIImage?
    let isHoldable: Bool
    let kind: Kind
    let inline: AyuGramPluginInline?

    static func ==(lhs: AyuGramPythonSettingRow, rhs: AyuGramPythonSettingRow) -> Bool {
        return lhs.id == rhs.id && lhs.section == rhs.section && lhs.index == rhs.index && lhs.key == rhs.key && lhs.title == rhs.title && lhs.detail == rhs.detail && lhs.icon === rhs.icon && lhs.isHoldable == rhs.isHoldable && lhs.kind == rhs.kind && lhs.inline === rhs.inline
    }
}

private final class AyuGramPythonSettingsArguments {
    let toggle: (AyuGramPythonSettingRow, Bool) -> Void
    let select: (AyuGramPythonSettingRow, [String], Int) -> Void
    let input: (AyuGramPythonSettingRow, String) -> Void
    let edited: (AyuGramPythonSettingRow, String) -> Void
    let open: (AyuGramPythonSettingRow, Bool) -> Void
    let hold: (AyuGramPythonSettingRow) -> Void
    let action: (String) -> Void

    init(toggle: @escaping (AyuGramPythonSettingRow, Bool) -> Void, select: @escaping (AyuGramPythonSettingRow, [String], Int) -> Void, input: @escaping (AyuGramPythonSettingRow, String) -> Void, edited: @escaping (AyuGramPythonSettingRow, String) -> Void, open: @escaping (AyuGramPythonSettingRow, Bool) -> Void, hold: @escaping (AyuGramPythonSettingRow) -> Void, action: @escaping (String) -> Void) {
        self.toggle = toggle
        self.select = select
        self.input = input
        self.edited = edited
        self.open = open
        self.hold = hold
        self.action = action
    }
}

private struct AyuGramPythonSettingsEntry: ItemListNodeEntry {
    let row: AyuGramPythonSettingRow

    var section: ItemListSectionId {
        return self.row.section
    }

    var stableId: Int {
        return self.row.id
    }

    static func < (lhs: AyuGramPythonSettingsEntry, rhs: AyuGramPythonSettingsEntry) -> Bool {
        return lhs.row.id < rhs.row.id
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let args = arguments as! AyuGramPythonSettingsArguments
        let row = self.row
        let hold: (() -> Void)? = row.isHoldable ? { args.hold(row) } : nil
        switch row.kind {
        case .header:
            return ItemListSectionHeaderItem(presentationData: presentationData, text: row.title, sectionId: self.section)
        case .footer:
            return ItemListTextItem(presentationData: presentationData, text: .plain(row.title), sectionId: self.section)
        case let .toggle(value):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: row.icon, title: row.title, text: row.detail, value: value, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { updated in
                args.toggle(row, updated)
            }, longTapAction: hold)
        case let .selector(items, index):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: row.icon, title: row.title, label: index >= 0 && index < items.count ? items[index] : "", additionalDetailLabel: row.detail, sectionId: self.section, style: .blocks, disclosureStyle: .optionArrows, action: {
                args.select(row, items, index)
            }, longTapAction: hold)
        case let .input(value):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: row.icon, title: row.title, label: value.replacingOccurrences(of: "\n", with: " "), additionalDetailLabel: row.detail, sectionId: self.section, style: .blocks, action: {
                args.input(row, value)
            }, longTapAction: hold)
        case let .field(value, limit, mask, isMultiline):
            let mask = AyuGramPythonMask(pattern: mask)
            let accepts: (String) -> Bool = { text in
                return (limit <= 0 || text.utf16.count <= limit) && mask.accepts(text)
            }
            if isMultiline {
                return ItemListMultilineInputItem(presentationData: presentationData, systemStyle: .glass, text: value, placeholder: row.title, maxLength: limit > 0 ? ItemListMultilineInputItemTextLimit(value: limit, display: limit <= 1000) : nil, sectionId: self.section, style: .blocks, textUpdated: { text in
                    args.edited(row, text)
                }, shouldUpdateText: accepts)
            }
            return ItemListSingleLineInputItem(presentationData: presentationData, systemStyle: .glass, title: NSAttributedString(string: ""), text: value, placeholder: row.title, type: mask.isNumeric ? .number : .regular(capitalization: false, autocorrection: false), clearType: .onFocus, maxLength: limit, sectionId: self.section, textUpdated: { text in
                args.edited(row, text)
            }, shouldUpdateText: accepts, action: {})
        case let .text(isAccent, isRed, opens, isClickable):
            let action: (() -> Void)? = opens || isClickable ? { args.open(row, opens) } : nil
            let red = isRed ? NSAttributedString(string: row.title, font: Font.regular(presentationData.fontSize.itemListBaseFontSize), textColor: presentationData.theme.list.itemDestructiveColor) : nil
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: row.icon, title: row.title, attributedTitle: red, titleColor: isAccent ? .accent : .primary, label: row.detail ?? "", labelStyle: .multilineDetailText, sectionId: self.section, style: .blocks, disclosureStyle: opens ? .arrow : .none, action: action, longTapAction: hold)
        case let .action(id):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: row.icon, title: row.title, titleColor: .accent, label: row.detail ?? "", labelStyle: .multilineDetailText, sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
                args.action(id)
            })
        case .custom:
            guard let inline = row.inline else {
                return ItemListTextItem(presentationData: presentationData, text: .plain(""), sectionId: self.section)
            }
            return AyuGramPluginInlineItem(presentationData: presentationData, inline: inline, sectionId: self.section)
        }
    }
}

private final class AyuGramPythonSettingsModel {
    let pluginId: String
    let path: [Int]
    let state = ValuePromise<Int>(0, ignoreRepeated: false)
    private let context: AccountContext
    private let icons: AyuGramPythonSettingIcons
    private var counter = 0
    private var schema: [[String: Any]]?
    private var isLoaded = false
    private var inline: [Int64: AyuGramPluginInline] = [:]
    private var revisions: [Int64: Int] = [:]
    private var drafts: [String: String] = [:]
    private var saving: [String: DispatchWorkItem] = [:]
    private var request = 0
    private var requested = 0.0
    private var isScheduled = false
    private var observers: [NSObjectProtocol] = []

    init(context: AccountContext, pluginId: String, path: [Int]) {
        self.context = context
        self.pluginId = pluginId
        self.path = path
        self.icons = AyuGramPythonSettingIcons(runtime: {
            return AyuGramPluginManager.shared.runtime(pluginId) as? AyuGramPythonRuntime
        })
        self.icons.changed = { [weak self] in
            self?.changed()
        }
        self.observers = [
            NotificationCenter.default.addObserver(forName: AyuGramPluginManager.settingsDidChange, object: nil, queue: .main, using: { [weak self] notification in
                if notification.userInfo?["id"] as? String == pluginId {
                    self?.scheduleRefresh()
                }
            }),
            NotificationCenter.default.addObserver(forName: AyuGramPluginManager.didChange, object: nil, queue: .main, using: { [weak self] _ in
                self?.scheduleRefresh()
            })
        ]
        self.refresh()
    }

    deinit {
        for observer in self.observers {
            NotificationCenter.default.removeObserver(observer)
        }
        let hosts = self.inline
        let pluginId = self.pluginId
        guard !hosts.isEmpty else {
            return
        }
        DispatchQueue.main.async {
            for inline in hosts.values {
                inline.canvas.close()
            }
            AyuGramPluginManager.shared.pythonSettingsClosed(pluginId, surfaces: Array(hosts.keys))
        }
    }

    private func changed() {
        self.counter += 1
        self.state.set(self.counter)
    }

    private func scheduleRefresh() {
        guard !self.isScheduled else {
            return
        }
        self.isScheduled = true
        DispatchQueue.main.asyncAfter(deadline: .now() + max(0.05, 0.5 - (CACurrentMediaTime() - self.requested)), execute: { [weak self] in
            self?.isScheduled = false
            self?.refresh()
        })
    }

    func refresh() {
        self.request += 1
        self.requested = CACurrentMediaTime()
        let request = self.request
        AyuGramPluginManager.shared.pythonSettings(self.pluginId, path: self.path, completion: { [weak self] schema in
            guard let self, self.request == request else {
                return
            }
            self.schema = schema
            self.isLoaded = true
            self.rebuild()
            self.changed()
        })
    }

    private func rebuild() {
        for inline in self.inline.values {
            inline.canvas.close()
        }
        self.inline.removeAll()
        self.revisions.removeAll()
        guard let runtime = AyuGramPluginManager.shared.runtime(self.pluginId) as? AyuGramPythonRuntime else {
            return
        }
        let palette = AyuGramPluginPalette(theme: self.context.sharedContext.currentPresentationData.with { $0.theme })
        for item in self.schema ?? [] {
            guard let surface = item.number("surface"), let tree = item["view"] as? [String: Any], let inline = AyuGramPluginInline(runtime: runtime, surface: surface, tree: tree, palette: palette) else {
                continue
            }
            inline.resized = { [weak self] in
                self?.revisions[surface, default: 0] += 1
                self?.changed()
            }
            self.inline[surface] = inline
            AyuGramPluginScreens.shared.register(inline)
        }
    }

    func repaint(_ theme: PresentationTheme) {
        for inline in self.inline.values {
            inline.canvas.repaint(AyuGramPluginPalette(theme: theme))
        }
    }

    func change(_ key: String, _ value: Any, isRefreshing: Bool = true) {
        AyuGramPluginManager.shared.pythonSettingChanged(self.pluginId, key: key, value: value, completion: { [weak self] in
            if isRefreshing {
                self?.refresh()
            }
        })
    }

    func edit(_ key: String, _ text: String) {
        self.drafts[key] = text
        self.saving[key]?.cancel()
        let item = DispatchWorkItem(block: { [weak self] in
            self?.save(key)
        })
        self.saving[key] = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6, execute: item)
    }

    private func save(_ key: String) {
        guard self.saving.removeValue(forKey: key) != nil, let text = self.drafts[key] else {
            return
        }
        self.change(key, text, isRefreshing: false)
    }

    func saveAll() {
        for (key, item) in self.saving {
            item.cancel()
            self.save(key)
        }
    }

    private static func string(_ item: [String: Any]) -> String {
        for field in ["value", "default"] {
            if let text = item[field] as? String {
                return text
            }
            if let number = item[field] as? NSNumber {
                return number.stringValue
            }
        }
        return ""
    }

    func rows(locale: String) -> [AyuGramPythonSettingRow] {
        var rows: [AyuGramPythonSettingRow] = []
        var section: Int32 = 0
        var hasRows = false
        var hasActions = false
        let add: (Int, String, String, String?, UIImage?, Bool, AyuGramPythonSettingRow.Kind, AyuGramPluginInline?) -> Void = { index, key, title, detail, icon, isHoldable, kind, inline in
            rows.append(AyuGramPythonSettingRow(id: rows.count + 1, section: section, index: index, key: key, title: title, detail: detail, icon: icon, isHoldable: isHoldable, kind: kind, inline: inline))
        }
        for item in self.schema ?? [] {
            let title = item.text("text") ?? ""
            let detail = item.text("subtext").flatMap { $0.isEmpty ? nil : $0 }
            let key = item.text("key") ?? ""
            let index = item.number("index").map { Int($0) } ?? -1
            let isRed = item.flag("red")
            let icon = self.icons.image(item["icon"], isRed: isRed)
            let isHoldable = item.flag("holdable")
            switch item.text("type")?.lowercased() ?? "" {
            case "header":
                if hasRows {
                    section += 1
                    hasRows = false
                }
                add(index, key, title.uppercased(), nil, nil, false, .header, nil)
            case "divider":
                if !title.isEmpty {
                    add(index, key, title, nil, nil, false, .footer, nil)
                }
                section += 1
                hasRows = false
            case "switch":
                add(index, key, title, detail, icon, isHoldable, .toggle(item["value"] is NSNumber ? item.flag("value") : item.flag("default")), nil)
                hasRows = true
            case "selector":
                add(index, key, title, detail, icon, isHoldable, .selector(item["items"] as? [String] ?? [], Int(item.number("value") ?? item.number("default") ?? 0)), nil)
                hasRows = true
            case "input":
                add(index, key, title.isEmpty ? item.text("hint") ?? key : title, detail, icon, isHoldable, .input(AyuGramPythonSettingsModel.string(item)), nil)
                hasRows = true
            case "edit_text":
                add(index, key, item.text("hint") ?? title, nil, nil, false, .field(self.drafts[key] ?? AyuGramPythonSettingsModel.string(item), limit: Int(item.number("max_length") ?? 256), mask: item.text("mask") ?? "", isMultiline: item.flag("multiline")), nil)
                hasRows = true
            case "text":
                add(index, key, title, detail, icon, isHoldable, .text(isAccent: item.flag("accent"), isRed: isRed, opens: item.flag("sub"), isClickable: item.flag("clickable")), nil)
                hasRows = true
            case "custom":
                if let surface = item.number("surface"), let inline = self.inline[surface] {
                    add(index, key, title, nil, nil, false, .custom(revision: self.revisions[surface] ?? 0), inline)
                    hasRows = true
                }
                if item.flag("sub") || (item.flag("clickable") && item["surface"] == nil) {
                    add(index, key, title.isEmpty ? i18n("Ayu.Py.Custom", locale) : title, detail, icon, isHoldable, .text(isAccent: false, isRed: isRed, opens: item.flag("sub"), isClickable: item.flag("clickable")), nil)
                    hasRows = true
                }
            case "action":
                if !hasActions {
                    hasActions = true
                    if hasRows {
                        section += 1
                    }
                    add(-1, "", i18n("Ayu.Py.Actions", locale).uppercased(), nil, nil, false, .header, nil)
                }
                add(-1, "", title, detail, icon, false, .action(item.text("id") ?? ""), nil)
                hasRows = true
            default:
                break
            }
        }
        if rows.isEmpty, self.isLoaded {
            add(-1, "", i18n(self.schema == nil ? "Ayu.Py.SettingsUnavailable" : "Ayu.Py.SettingsEmpty", locale), nil, nil, false, .footer, nil)
        }
        return rows
    }
}

public func ayuGramPythonSettingsController(context: AccountContext, pluginId: String, title: String, path: [Int] = []) -> ViewController {
    let model = AyuGramPythonSettingsModel(context: context, pluginId: pluginId, path: path)
    var presentImpl: ((ViewController) -> Void)?
    var pushImpl: ((ViewController) -> Void)?
    let arguments = AyuGramPythonSettingsArguments(toggle: { row, value in
        model.change(row.key, value)
    }, select: { row, items, current in
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let sheet = ActionSheetController(presentationData: presentationData)
        var buttons: [ActionSheetItem] = [ActionSheetTextItem(title: row.title)]
        for (index, item) in items.enumerated() {
            buttons.append(ActionSheetButtonItem(title: (index == current ? "✓ " : "") + item, color: .accent, action: { [weak sheet] in
                sheet?.dismissAnimated()
                model.change(row.key, index)
            }))
        }
        sheet.setItemGroups([
            ActionSheetItemGroup(items: buttons),
            ActionSheetItemGroup(items: [ActionSheetButtonItem(title: presentationData.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
        ])
        presentImpl?(sheet)
    }, input: { row, value in
        presentImpl?(promptController(context: context, text: row.title, value: value, placeholder: row.detail ?? "", characterLimit: 4000, apply: { updated in
            if let updated {
                model.change(row.key, updated)
            }
        }))
    }, edited: { row, text in
        model.edit(row.key, text)
    }, open: { row, opens in
        if opens {
            pushImpl?(ayuGramPythonSettingsController(context: context, pluginId: pluginId, title: row.title.isEmpty ? title : row.title, path: path + [row.index]))
        } else {
            AyuGramPluginManager.shared.pythonSettingClicked(pluginId, path: path + [row.index], completion: { [weak model] in
                model?.refresh()
            })
        }
    }, hold: { row in
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        AyuGramPluginManager.shared.pythonSettingClicked(pluginId, path: path + [row.index], held: true, completion: { [weak model] in
            model?.refresh()
        })
    }, action: { id in
        AyuGramPluginManager.shared.pythonAction(pluginId, id: id)
    })
    let theme = Atomic<PresentationTheme?>(value: nil)
    let signal = combineLatest(queue: .mainQueue(), context.sharedContext.presentationData, model.state.get())
    |> map { presentationData, _ -> (ItemListControllerState, (ItemListNodeState, Any)) in
        if let previous = theme.swap(presentationData.theme), previous !== presentationData.theme {
            model.repaint(presentationData.theme)
        }
        let entries = model.rows(locale: presentationData.strings.baseLanguageCode).map { AyuGramPythonSettingsEntry(row: $0) }
        let state = ItemListControllerState(presentationData: ItemListPresentationData(presentationData), title: .text(title), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: presentationData.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(presentationData), entries: entries, style: .blocks), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    controller.didAppear = { isFirst in
        if !isFirst {
            model.refresh()
        }
    }
    controller.willDisappear = { _ in
        model.saveAll()
    }
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    pushImpl = { [weak controller] next in
        (controller?.navigationController as? NavigationController)?.pushViewController(next)
    }
    return controller
}
