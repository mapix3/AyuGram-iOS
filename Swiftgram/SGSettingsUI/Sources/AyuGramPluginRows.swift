import Foundation
import UIKit
import Display
import TelegramCore
import AccountContext
import TelegramPresentationData
import AyuGramEffects

public protocol AyuGramPluginRowsHost: ViewController {
    func ayuPluginRowsChanged()
}

public struct AyuGramPluginNativeRow {
    private static let keys = [
        "phone": "phoneRow",
        "username": "usernameRow",
        "groupLink": "usernameRow",
        "topicLink": "usernameRow",
        "birthday": "birthdayRow",
        "bio": "userInfoRow",
        "description": "channelInfoRow",
        "note": "noteRow",
        "businessHours": "bizHoursRow",
        "location": "bizLocationRow",
        "personalChannel": "channelRow",
        "action.addToContacts": "addToContactsRow",
        "action.unblock": "unblockRow",
        "action.block": "blockRow",
        "action.restartBot": "restartBotRow",
        "action.report": "reportRow",
        "action.encryptionKey": "settingsKeyRow",
        "action.deleteReaction": "deleteReactionRow",
        "action.banAndReportReaction": "reportReactionRow",
        "addToGroup": "addToGroupButtonRow",
        "inviteToBot": "inviteToBotRow",
        "balanceTon": "botTonBalanceRow",
        "balanceStars": "botStarsBalanceRow",
        "peerBalance": "channelBalanceRow",
        "permission_emojiStatus": "botPermissionEmojiStatus",
        "permission_location": "botPermissionLocation",
        "permission_biometry": "botPermissionBiometry",
        "affiliate": "affiliateRow",
        "botSettings": "settingsRow",
        "groupSettings": "settingsRow",
        "channelSettings": "settingsRow",
        "channelAdmins": "administratorsRow",
        "channelSubscribers": "subscribersRow",
        "memberRequests": "subscribersRequestsRow",
        "recentActions": "recentActionsRow",
        "addMembers": "addMemberRow",
        "addAccount": "addAccountRow",
        "myProfile": "myProfileRow",
        "wallet": "walletRow",
        "proxy": "proxyRow",
        "ayuGram": "ayuGramRow",
        "savedMessages": "savedMessagesRow",
        "recentCalls": "callsRow",
        "contacts": "contactsRow",
        "devices": "devicesRow",
        "chatFolders": "filtersRow",
        "notifications": "notificationRow",
        "privacy": "privacyRow",
        "dataAndStorage": "dataRow",
        "appearance": "chatRow",
        "powerSaving": "liteModeRow",
        "language": "languageRow",
        "premium": "premiumRow",
        "stars": "starsRow",
        "ton": "tonRow",
        "business": "businessRow",
        "sendGift": "premiumGiftingRow",
        "passport": "passportRow",
        "watch": "watchRow",
        "support": "questionRow",
        "faq": "faqRow",
        "tips": "tipsRow"
    ]

    let key: String?
    let title: String

    public init(_ id: String?, _ title: String) {
        self.key = id.flatMap { AyuGramPluginNativeRow.keys[$0] }
        self.title = title
    }
}

public struct AyuGramPluginRowColors: Equatable {
    let text: UIColor
    let secondary: UIColor
    let accent: UIColor
    let destructive: UIColor
    let separator: UIColor

    public init(text: UIColor, secondary: UIColor, accent: UIColor, destructive: UIColor, separator: UIColor) {
        self.text = text
        self.secondary = secondary
        self.accent = accent
        self.destructive = destructive
        self.separator = separator
    }
}

public struct AyuGramPluginRowSection {
    public enum Piece {
        case native(Int)
        case part(AyuGramPluginRowPart)
    }

    public let id: String
    public let source: Int?
    public let pieces: [Piece]
    public let notes: [AyuGramPluginRowPart]
}

public class AyuGramPluginRowPart {
    public let id: String
    public let isPlain: Bool
    public let view = UIView()
    private var measured: (width: CGFloat, height: CGFloat)?
    private var placed: CGSize?
    private var palette: AyuGramPluginPalette
    private var colors: AyuGramPluginRowColors?

    public var separatorInset: CGFloat {
        return 16.0
    }

    fileprivate init(id: String, isPlain: Bool, palette: AyuGramPluginPalette) {
        self.id = id
        self.isPlain = isPlain
        self.palette = palette
        self.view.clipsToBounds = true
    }

    fileprivate func measure(_ width: CGFloat) -> CGFloat {
        return 0.0
    }

    fileprivate func arrange(_ size: CGSize) {
    }

    fileprivate func paint(_ palette: AyuGramPluginPalette) {
    }

    fileprivate func close() {
        self.view.removeFromSuperview()
    }

    fileprivate func invalidate() -> Bool {
        let before = self.measured
        self.measured = nil
        guard let before else {
            return true
        }
        guard abs(self.height(before.width) - before.height) < 0.5 else {
            self.placed = nil
            return true
        }
        if let placed = self.placed {
            self.arrange(placed)
        }
        return false
    }

    public func height(_ width: CGFloat) -> CGFloat {
        if let measured = self.measured, measured.width == width {
            return measured.height
        }
        let height = max(0.0, min(1200.0, self.measure(width).rounded(.up)))
        self.measured = (width, height)
        self.placed = nil
        return height
    }

    public func place(_ frame: CGRect) {
        if self.view.frame != frame {
            self.view.frame = frame
        }
        if self.placed != frame.size {
            self.placed = frame.size
            self.arrange(frame.size)
        }
    }

    public func tint(_ colors: AyuGramPluginRowColors?) {
        guard self.colors != colors else {
            return
        }
        self.colors = colors
        self.repaint()
    }

    fileprivate func repaint(_ palette: AyuGramPluginPalette) {
        self.palette = palette
        self.repaint()
    }

    fileprivate func repaint() {
        self.paint(self.colors.map { self.palette.tinted($0) } ?? self.palette)
    }
}

private final class AyuGramPluginInlinePart: AyuGramPluginRowPart {
    let inline: AyuGramPluginInline
    var changed: (() -> Void)?

    init(inline: AyuGramPluginInline, isPlain: Bool) {
        self.inline = inline
        super.init(id: "ayu.rows.\(inline.surface)", isPlain: isPlain, palette: inline.canvas.palette)
        inline.canvas.isRow = true
        self.view.addSubview(inline.canvas)
        inline.resized = { [weak self] in
            if let self, self.invalidate() {
                self.changed?()
            }
        }
    }

    override func measure(_ width: CGFloat) -> CGFloat {
        return self.inline.height(width)
    }

    override func arrange(_ size: CGSize) {
        self.inline.place(CGRect(origin: CGPoint(), size: size))
    }

    override func paint(_ palette: AyuGramPluginPalette) {
        self.inline.canvas.repaint(palette)
    }

    override func close() {
        super.close()
        self.changed = nil
        self.inline.canvas.close()
    }
}

private final class AyuGramPluginMenuRow: UIControl {
    private let icon = UIImageView()
    private let title = UILabel()
    private let subtitle = UILabel()
    private let badge = UIImageView(image: UIImage(systemName: "puzzlepiece.extension.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 11.0, weight: .semibold)))
    private var highlight = UIColor.clear
    var pressed: (() -> Void)?

    init() {
        super.init(frame: CGRect())
        self.icon.contentMode = .center
        self.badge.contentMode = .center
        self.title.numberOfLines = 2
        self.subtitle.numberOfLines = 2
        for view in [self.icon, self.title, self.subtitle, self.badge] {
            view.isUserInteractionEnabled = false
            self.addSubview(view)
        }
        self.isAccessibilityElement = true
        self.accessibilityTraits = .button
        self.addTarget(self, action: #selector(self.tapped), for: .touchUpInside)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isHighlighted: Bool {
        didSet {
            self.backgroundColor = self.isHighlighted ? self.highlight : .clear
        }
    }

    @objc private func tapped() {
        self.pressed?()
    }

    func apply(_ item: AyuGramPluginMenuItem, name: String) {
        self.icon.image = ayuGramRowIcon(item.icon.map { AyuGramPluginIcons.symbol(for: $0) } ?? "puzzlepiece.extension", color: AyuGramRowColor.indigo)
        self.title.text = item.title
        self.subtitle.text = item.subtitle ?? name
        self.accessibilityLabel = item.title
        self.accessibilityValue = [item.subtitle, name].compactMap { $0 }.joined(separator: ", ")
    }

    func paint(_ palette: AyuGramPluginPalette, fontSize: CGFloat) {
        self.title.font = UIFont.systemFont(ofSize: fontSize)
        self.subtitle.font = UIFont.systemFont(ofSize: floor(fontSize * 14.0 / 17.0))
        self.title.textColor = palette.text
        self.subtitle.textColor = palette.secondary
        self.badge.tintColor = palette.secondary
        self.highlight = palette.text.withAlphaComponent(0.08)
    }

    private func fit(_ width: CGFloat) -> (title: CGFloat, subtitle: CGFloat) {
        let limit = CGSize(width: max(1.0, width - 59.0 - 40.0), height: 200.0)
        return (self.title.sizeThatFits(limit).height.rounded(.up), self.subtitle.sizeThatFits(limit).height.rounded(.up))
    }

    func height(_ width: CGFloat) -> CGFloat {
        let sizes = self.fit(width)
        return max(52.0, sizes.title + 2.0 + sizes.subtitle + 18.0)
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let size = self.bounds.size
        let sizes = self.fit(size.width)
        let top = floor((size.height - sizes.title - 2.0 - sizes.subtitle) / 2.0)
        let width = max(1.0, size.width - 59.0 - 40.0)
        self.icon.frame = CGRect(x: 16.0, y: floor((size.height - 29.0) / 2.0), width: 29.0, height: 29.0)
        self.title.frame = CGRect(x: 59.0, y: top, width: width, height: sizes.title)
        self.subtitle.frame = CGRect(x: 59.0, y: top + sizes.title + 2.0, width: width, height: sizes.subtitle)
        self.badge.frame = CGRect(x: size.width - 16.0 - 18.0, y: floor((size.height - 18.0) / 2.0), width: 18.0, height: 18.0)
    }
}

private final class AyuGramPluginMenuPart: AyuGramPluginRowPart {
    private let row = AyuGramPluginMenuRow()
    private(set) var item: AyuGramPluginMenuItem

    override var separatorInset: CGFloat {
        return 59.0
    }

    init(id: String, item: AyuGramPluginMenuItem, palette: AyuGramPluginPalette) {
        self.item = item
        super.init(id: id, isPlain: false, palette: palette)
        self.view.addSubview(self.row)
        self.row.pressed = { [weak self] in
            if let self {
                AyuGramPluginManager.shared.menuTapped(self.item, payload: [:])
            }
        }
        self.update(item)
    }

    func update(_ item: AyuGramPluginMenuItem) {
        self.item = item
        self.row.apply(item, name: AyuGramPluginManager.shared.runtime(item.pluginId)?.info.name ?? "")
        self.repaint()
    }

    override func measure(_ width: CGFloat) -> CGFloat {
        return self.row.height(width)
    }

    override func arrange(_ size: CGSize) {
        self.row.frame = CGRect(origin: CGPoint(), size: size)
        self.row.setNeedsLayout()
    }

    override func paint(_ palette: AyuGramPluginPalette) {
        let fontSize = AyuGramPluginManager.shared.context?.sharedContext.currentPresentationData.with { $0.listsFontSize.itemListBaseFontSize } ?? 17.0
        self.row.paint(palette, fontSize: fontSize)
        let _ = self.invalidate()
    }
}

private final class AyuGramPluginListStack: AyuGramListRowsContent {
    private static let limit: CGFloat = 400.0

    let view = UIView()
    private(set) var parts: [AyuGramPluginInlinePart] = []

    init() {
        self.view.clipsToBounds = true
    }

    func set(_ parts: [AyuGramPluginInlinePart]) {
        let kept = Set(parts.map { ObjectIdentifier($0) })
        for part in self.parts where !kept.contains(ObjectIdentifier(part)) && part.view.superview === self.view {
            part.view.removeFromSuperview()
        }
        self.parts = parts
        for part in parts where part.view.superview !== self.view {
            self.view.addSubview(part.view)
        }
    }

    func height(_ width: CGFloat) -> CGFloat {
        return min(AyuGramPluginListStack.limit, self.parts.reduce(0.0) { $0 + $1.height(width) })
    }

    func place(_ frame: CGRect) {
        self.view.frame = frame
        var offset: CGFloat = 0.0
        for part in self.parts {
            let height = part.height(frame.width)
            part.place(CGRect(x: 0.0, y: offset, width: frame.width, height: height))
            offset += height
        }
    }
}

public final class AyuGramPluginRows {
    static let shared = AyuGramPluginRows()

    private static let limit = 40
    private static let menuLimit = 5

    private final class Reader {
        weak var runtime: AyuGramPythonRuntime?

        init(_ runtime: AyuGramPythonRuntime) {
            self.runtime = runtime
        }
    }

    private final class Owner {
        let runtime: AyuGramPythonRuntime
        var cards: [AyuGramPluginRowCard<AyuGramPluginInlinePart>] = []

        init(_ runtime: AyuGramPythonRuntime) {
            self.runtime = runtime
        }

        var parts: [AyuGramPluginInlinePart] {
            return self.cards.flatMap { $0.parts }
        }
    }

    private final class Shelf {
        let isList: Bool
        weak var controller: ViewController?
        var owners: [Owner] = []

        init(controller: ViewController, isList: Bool) {
            self.controller = controller
            self.isList = isList
        }

        var parts: [AyuGramPluginInlinePart] {
            return self.owners.flatMap { $0.parts }
        }
    }

    private var readers: [Reader] = []
    private var shelves: [Int64: Shelf] = [:]
    private let hosts = NSHashTable<UIViewController>.weakObjects()
    private let settings = NSHashTable<UIViewController>.weakObjects()
    private let pending = NSHashTable<UIViewController>.weakObjects()
    private var menu: [String: AyuGramPluginMenuPart] = [:]
    private var isPlanned = false
    private let list = AyuGramPluginListStack()

    public static func merged(_ host: AyuGramPluginRowsHost, isSettings: Bool, width: CGFloat, colors: AyuGramPluginRowColors? = nil, _ rows: () -> [[AyuGramPluginNativeRow]]) -> [AyuGramPluginRowSection]? {
        return AyuGramPluginRows.shared.merge(host, isSettings: isSettings, width: width, colors: colors, rows)
    }

    private func merge(_ host: AyuGramPluginRowsHost, isSettings: Bool, width: CGFloat, colors: AyuGramPluginRowColors?, _ rows: () -> [[AyuGramPluginNativeRow]]) -> [AyuGramPluginRowSection]? {
        self.hosts.add(host)
        if isSettings {
            self.settings.add(host)
        }
        let menu = isSettings ? self.menuParts() : []
        guard !self.readers.isEmpty || !menu.isEmpty else {
            return nil
        }
        let native = rows()
        guard native.contains(where: { !$0.isEmpty }) else {
            return nil
        }
        if !self.readers.isEmpty {
            let known = native.map { section in
                section.compactMap { row in row.key.map { [$0, String(row.title.prefix(120))] } }
            }
            AyuGramPluginOverlays.shared.note(known.filter { !$0.isEmpty }, on: host)
        }
        var cards: [AyuGramPluginRowCard<AyuGramPluginRowPart>] = []
        if !menu.isEmpty {
            cards.append(AyuGramPluginRowCard(anchor: "ayuGramRow", place: .below, parts: menu))
        }
        for (_, shelf) in self.shelves.sorted(by: { $0.key < $1.key }) where shelf.controller === host && !shelf.isList {
            for owner in shelf.owners {
                cards += owner.cards.map { AyuGramPluginRowCard(anchor: $0.anchor, place: $0.place, parts: $0.parts) }
            }
        }
        cards = cards.compactMap { card in
            var card = card
            card.parts = card.parts.filter { part in
                part.tint(colors)
                guard part.height(width) >= 1.0 else {
                    part.view.removeFromSuperview()
                    return false
                }
                return true
            }
            return card.parts.isEmpty ? nil : card
        }
        guard !cards.isEmpty else {
            return nil
        }
        let plan = AyuGramPluginRowPlan(native: native.map { $0.map { $0.key } }, cards: cards, isPlain: { $0.isPlain })
        return plan.sections.map { section in
            let pieces = section.pieces.map { piece -> AyuGramPluginRowSection.Piece in
                switch piece {
                case let .native(index):
                    return .native(index)
                case let .part(part):
                    return .part(part)
                }
            }
            var id = section.notes.first?.id ?? ""
            for case let .part(part) in section.pieces.reversed() {
                id = part.id
            }
            return AyuGramPluginRowSection(id: "section." + id, source: section.source, pieces: pieces, notes: section.notes)
        }
    }

    private func menuParts() -> [AyuGramPluginRowPart] {
        guard let context = AyuGramPluginManager.shared.context else {
            return []
        }
        var counts: [String: Int] = [:]
        var alive: [String: AyuGramPluginMenuPart] = [:]
        var parts: [AyuGramPluginRowPart] = []
        for item in AyuGramPluginManager.shared.menuItems(location: "settings") {
            counts[item.pluginId, default: 0] += 1
            guard counts[item.pluginId, default: 0] <= AyuGramPluginRows.menuLimit else {
                continue
            }
            let id = "ayu.menu." + item.pluginId + "\n" + item.itemId
            let part: AyuGramPluginMenuPart
            if let known = self.menu[id] {
                part = known
                if known.item != item {
                    known.update(item)
                }
            } else {
                part = AyuGramPluginMenuPart(id: id, item: item, palette: AyuGramPluginPalette(theme: context.sharedContext.currentPresentationData.with { $0.theme }))
            }
            alive[id] = part
            parts.append(part)
        }
        for (id, part) in self.menu where alive[id] == nil {
            part.close()
        }
        self.menu = alive
        return parts
    }

    private func refresh(_ hosts: [UIViewController]) {
        for host in hosts {
            self.pending.add(host)
        }
        guard !self.isPlanned else {
            return
        }
        self.isPlanned = true
        DispatchQueue.main.async {
            self.isPlanned = false
            let hosts = self.pending.allObjects
            for host in hosts {
                self.pending.remove(host)
            }
            for case let host as AyuGramPluginRowsHost in hosts where host.isViewLoaded {
                host.ayuPluginRowsChanged()
            }
        }
    }

    func menuChanged() {
        DispatchQueue.main.async {
            self.refresh(self.settings.allObjects)
        }
    }

    func read(_ runtime: AyuGramPythonRuntime) {
        self.readers.removeAll(where: { $0.runtime == nil })
        guard !self.readers.contains(where: { $0.runtime === runtime }) else {
            return
        }
        self.readers.append(Reader(runtime))
        if self.readers.count == 1 {
            self.refresh(self.hosts.allObjects)
        }
    }

    func arrange(_ runtime: AyuGramPythonRuntime, _ options: [String: Any]) {
        let screen = options.number("screen") ?? 0
        let given = options["cards"] as? [[String: Any]] ?? []
        let entries = given.flatMap { $0["parts"] as? [[String: Any]] ?? [] }
        guard runtime.isRunning, let context = runtime.manager?.context, let token = AyuGramPluginOverlays.shared.token(screen), let controller = token.controller else {
            self.refuse(runtime, entries.filter { $0["view"] != nil })
            return
        }
        if token.kind == .dialogs {
            guard let list = controller as? ChatListController, case .chatList(.root) = list.location else {
                return
            }
        } else if !(controller is AyuGramPluginRowsHost) {
            self.refuse(runtime, entries.filter { $0["view"] != nil })
            return
        }
        let shelf = self.shelves[screen] ?? Shelf(controller: controller, isList: token.kind == .dialogs)
        self.shelves[screen] = shelf
        let owner = shelf.owners.first(where: { $0.runtime === runtime }) ?? Owner(runtime)
        if !shelf.owners.contains(where: { $0 === owner }) {
            shelf.owners.append(owner)
        }
        let palette = AyuGramPluginPalette(theme: context.sharedContext.currentPresentationData.with { $0.theme })
        var known = Dictionary(owner.parts.map { ($0.inline.surface, $0) }, uniquingKeysWith: { first, _ in first })
        var refused: [[String: Any]] = []
        var count = 0
        owner.cards = given.compactMap { value in
            guard let place = value.text("place").flatMap({ AyuGramPluginRowPlace(rawValue: $0) }) else {
                return nil
            }
            var parts: [AyuGramPluginInlinePart] = []
            for entry in value["parts"] as? [[String: Any]] ?? [] {
                guard let surface = entry.number("surface") else {
                    continue
                }
                count += 1
                if let part = known.removeValue(forKey: surface) {
                    parts.append(part)
                    continue
                }
                guard count <= AyuGramPluginRows.limit, let tree = entry["view"] as? [String: Any], let inline = AyuGramPluginInline(runtime: runtime, surface: surface, tree: tree, palette: palette) else {
                    refused.append(entry)
                    continue
                }
                AyuGramPluginScreens.shared.register(inline)
                let part = AyuGramPluginInlinePart(inline: inline, isPlain: entry.flag("plain"))
                part.changed = { [weak self, weak shelf] in
                    if let self, let shelf {
                        self.changed(shelf)
                    }
                }
                parts.append(part)
            }
            return AyuGramPluginRowCard(anchor: value.text("anchor") ?? "", place: place, parts: parts)
        }
        for part in known.values {
            part.close()
        }
        if !refused.isEmpty {
            for part in owner.parts {
                part.close()
            }
            owner.cards = []
        }
        if owner.parts.isEmpty {
            shelf.owners.removeAll(where: { $0 === owner })
        }
        self.changed(shelf)
        self.refuse(runtime, refused)
    }

    private func refuse(_ runtime: AyuGramPythonRuntime, _ entries: [[String: Any]]) {
        for entry in entries {
            if let surface = entry.number("surface") {
                runtime.view(surface: surface, view: 0, name: "dismiss")
            }
        }
    }

    private func changed(_ shelf: Shelf) {
        if shelf.isList {
            self.listChanged()
        } else if let host = shelf.controller {
            self.refresh([host])
        }
    }

    private func listChanged() {
        let shelf = self.shelves.filter { $0.value.isList && $0.value.controller != nil && !$0.value.parts.isEmpty }.max(by: { $0.key < $1.key })?.value
        self.list.set(shelf?.parts ?? [])
        if let list = shelf?.controller as? ChatListController {
            AyuGramListRows.shared.update(self.list, account: list.context.account.id.int64)
        } else if AyuGramListRows.shared.content != nil {
            AyuGramListRows.shared.update(nil, account: 0)
        }
    }

    func close(_ runtime: AyuGramPluginRuntime) {
        self.readers.removeAll(where: { $0.runtime == nil || $0.runtime === runtime })
        for shelf in Array(self.shelves.values) {
            let gone = shelf.owners.filter { $0.runtime === runtime }
            guard !gone.isEmpty else {
                continue
            }
            shelf.owners.removeAll(where: { $0.runtime === runtime })
            for part in gone.flatMap({ $0.parts }) {
                part.close()
            }
            self.changed(shelf)
        }
    }

    func gone(_ screen: Int64) {
        guard let shelf = self.shelves.removeValue(forKey: screen) else {
            return
        }
        for part in shelf.parts {
            part.close()
        }
        if shelf.isList {
            self.listChanged()
        }
    }

    func repaint(_ palette: AyuGramPluginPalette) {
        for part in self.shelves.values.flatMap({ $0.parts }) {
            part.repaint(palette)
        }
        for part in self.menu.values {
            part.repaint(palette)
        }
    }
}
