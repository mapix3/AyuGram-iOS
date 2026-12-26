import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

extension NSNumber {
    var pluginLength: CGFloat {
        let value = self.doubleValue
        return value.isFinite ? CGFloat(max(-10_000_000.0, min(10_000_000.0, value))) : 0.0
    }
}

enum AyuGramPluginSpan: Equatable {
    case exact(CGFloat)
    case atMost(CGFloat)
    case free

    var limit: CGFloat? {
        switch self {
        case let .exact(value), let .atMost(value):
            return value
        case .free:
            return nil
        }
    }

    var isExact: Bool {
        if case .exact = self {
            return true
        }
        return false
    }

    func resolved(_ value: CGFloat) -> CGFloat {
        switch self {
        case let .exact(size):
            return size
        case let .atMost(size):
            return min(value, size)
        case .free:
            return value
        }
    }

    func reduced(_ value: CGFloat) -> AyuGramPluginSpan {
        switch self {
        case let .exact(size):
            return .exact(max(0.0, size - value))
        case let .atMost(size):
            return .atMost(max(0.0, size - value))
        case .free:
            return .free
        }
    }

    func child(_ dimension: CGFloat, used: CGFloat) -> AyuGramPluginSpan {
        if dimension >= 0.0 {
            return .exact(dimension)
        }
        let rest = self.reduced(used)
        if dimension == AyuGramPluginPlacement.match {
            return rest
        }
        return rest.limit.map { .atMost($0) } ?? .free
    }
}

struct AyuGramPluginInsets: Equatable {
    var left: CGFloat = 0.0
    var top: CGFloat = 0.0
    var right: CGFloat = 0.0
    var bottom: CGFloat = 0.0

    init() {
    }

    init(_ values: [Any]?) {
        let numbers = (values ?? []).map { ($0 as? NSNumber)?.pluginLength ?? 0.0 }
        guard numbers.count == 4 else {
            return
        }
        self.left = numbers[0]
        self.top = numbers[1]
        self.right = numbers[2]
        self.bottom = numbers[3]
    }

    var horizontal: CGFloat {
        return self.left + self.right
    }

    var vertical: CGFloat {
        return self.top + self.bottom
    }
}

struct AyuGramPluginPlacement {
    static let match: CGFloat = -1.0
    static let wrap: CGFloat = -2.0

    var width: CGFloat
    var height: CGFloat
    var margins = AyuGramPluginInsets()
    var weight: CGFloat = 0.0
    var gravity = 0
    var rules: [Int: Int] = [:]

    init(width: CGFloat, height: CGFloat) {
        self.width = width
        self.height = height
    }

    init(_ value: [String: Any]) {
        let number: (String) -> CGFloat? = { (value[$0] as? NSNumber)?.pluginLength }
        self.width = max(AyuGramPluginPlacement.wrap, number("w") ?? AyuGramPluginPlacement.wrap)
        self.height = max(AyuGramPluginPlacement.wrap, number("h") ?? AyuGramPluginPlacement.wrap)
        self.margins = AyuGramPluginInsets(value["margins"] as? [Any])
        self.weight = max(0.0, number("weight") ?? 0.0)
        self.gravity = (value["gravity"] as? NSNumber)?.intValue ?? 0
        for (key, anchor) in value["rules"] as? [String: Any] ?? [:] {
            if let key = Int(key), let anchor = (anchor as? NSNumber)?.intValue {
                self.rules[key] = anchor
            }
        }
    }
}

enum AyuGramPluginGravity {
    static func horizontal(_ gravity: Int) -> Int {
        return gravity & 7
    }

    static func vertical(_ gravity: Int) -> Int {
        return gravity & 112
    }

    static func offset(horizontal gravity: Int, size: CGFloat, available: CGFloat) -> CGFloat {
        switch AyuGramPluginGravity.horizontal(gravity) {
        case 1:
            return (available - size) / 2.0
        case 5:
            return available - size
        default:
            return 0.0
        }
    }

    static func offset(vertical gravity: Int, size: CGFloat, available: CGFloat) -> CGFloat {
        switch AyuGramPluginGravity.vertical(gravity) {
        case 16:
            return (available - size) / 2.0
        case 80:
            return available - size
        default:
            return 0.0
        }
    }
}

final class AyuGramPluginNode {
    static let containers: Set<String> = ["frame", "relative", "linear", "scroll", "list", "pager"]

    let id: Int64
    private(set) var kind: String
    private(set) var props: [String: Any]
    private(set) var placement: AyuGramPluginPlacement?
    private(set) var children: [AyuGramPluginNode] = []
    private(set) weak var parent: AyuGramPluginNode?
    private(set) var revision = 0
    var frame = CGRect()
    var contentSize = CGSize()

    init?(_ value: [String: Any], depth: Int = 0) {
        guard depth < 60, let id = (value["id"] as? NSNumber)?.int64Value, let kind = value["kind"] as? String else {
            return nil
        }
        self.id = id
        self.kind = kind
        self.props = value["props"] as? [String: Any] ?? [:]
        self.placement = (value["layout"] as? [String: Any]).map { AyuGramPluginPlacement($0) }
        self.children = (value["children"] as? [[String: Any]] ?? []).compactMap { AyuGramPluginNode($0, depth: depth + 1) }
        for child in self.children {
            child.parent = self
        }
    }

    var isContainer: Bool {
        return AyuGramPluginNode.containers.contains(self.kind)
    }

    func number(_ name: String) -> CGFloat? {
        return (self.props[name] as? NSNumber)?.pluginLength
    }

    func integer(_ name: String) -> Int? {
        return (self.props[name] as? NSNumber)?.intValue
    }

    func flag(_ name: String) -> Bool {
        return (self.props[name] as? NSNumber)?.boolValue ?? false
    }

    func text(_ name: String) -> String? {
        return (self.props[name] as? String).flatMap { $0.isEmpty ? nil : $0 }
    }

    func numbers(_ name: String, _ count: Int) -> [CGFloat]? {
        guard let values = self.props[name] as? [Any], values.count == count else {
            return nil
        }
        let numbers = values.compactMap { ($0 as? NSNumber)?.pluginLength }
        return numbers.count == count ? numbers : nil
    }

    var padding: AyuGramPluginInsets {
        return AyuGramPluginInsets(self.props["padding"] as? [Any])
    }

    var isGone: Bool {
        return self.integer("visible") == 8
    }

    var isHidden: Bool {
        return (self.integer("visible") ?? 0) != 0
    }

    func merge(_ props: [String: Any]) -> Set<String> {
        var changed = Set<String>()
        for (name, value) in props {
            if value is NSNull {
                if self.props.removeValue(forKey: name) != nil {
                    changed.insert(name)
                }
            } else if let current = self.props[name] as? NSObject, let updated = value as? NSObject, current == updated {
                continue
            } else {
                self.props[name] = value
                changed.insert(name)
            }
        }
        return changed
    }

    func replace(with node: AyuGramPluginNode, reusing known: [Int64: AyuGramPluginNode]) {
        if self.kind != node.kind || !(self.props as NSDictionary).isEqual(to: node.props) {
            self.kind = node.kind
            self.props = node.props
            self.revision += 1
        }
        self.placement = node.placement
        self.children = node.children.map { child in
            guard let current = known[child.id], current !== self else {
                return child.adopted(known)
            }
            current.replace(with: child, reusing: known)
            return current
        }
        for child in self.children {
            child.parent = self
        }
    }

    private func adopted(_ known: [Int64: AyuGramPluginNode]) -> AyuGramPluginNode {
        self.children = self.children.map { child in
            guard let current = known[child.id] else {
                return child.adopted(known)
            }
            current.replace(with: child, reusing: known)
            return current
        }
        for child in self.children {
            child.parent = self
        }
        return self
    }

    func relocate(_ value: [String: Any]?) {
        self.placement = value.map { AyuGramPluginPlacement($0) }
    }

    func walk(_ body: (AyuGramPluginNode) -> Void) {
        body(self)
        for child in self.children {
            child.walk(body)
        }
    }
}

final class AyuGramPluginLayout {
    typealias Measure = (AyuGramPluginNode, AyuGramPluginSpan, AyuGramPluginSpan) -> CGSize

    private let measure: Measure

    init(measure: @escaping Measure) {
        self.measure = measure
    }

    func fit(_ node: AyuGramPluginNode, width: AyuGramPluginSpan, height: AyuGramPluginSpan) -> CGSize {
        let measured = node.numbers("measured", 2) ?? [-1.0, -1.0]
        return self.fit(node, width, height, exactWidth: measured[0] >= 0.0 ? measured[0] : nil, exactHeight: measured[1] >= 0.0 ? measured[1] : nil)
    }

    private func fit(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, exactWidth: CGFloat?, exactHeight: CGFloat?) -> CGSize {
        let width = exactWidth.map { AyuGramPluginSpan.exact($0) } ?? width
        let height = exactHeight.map { AyuGramPluginSpan.exact($0) } ?? height
        let minimum = CGSize(width: node.number("minWidth") ?? 0.0, height: node.number("minHeight") ?? 0.0)
        var size: CGSize
        switch node.kind {
        case "linear":
            size = self.linear(node, width, height, minimum)
        case "relative":
            size = self.relative(node, width, height, minimum)
        case "scroll", "list":
            size = self.scroll(node, width, height, minimum)
        case "frame":
            size = self.frame(node, width, height, minimum)
        case "pager":
            size = self.pager(node, width, height, minimum)
        default:
            let measured = self.measure(node, width, height)
            size = CGSize(width: width.resolved(max(minimum.width, measured.width)), height: height.resolved(max(minimum.height, measured.height)))
        }
        size.width = max(0.0, exactWidth ?? size.width.rounded(.up))
        size.height = max(0.0, exactHeight ?? size.height.rounded(.up))
        node.frame.size = size
        for child in node.children where !child.isGone {
            if let place = child.numbers("place", 4) {
                let _ = self.fit(child, width, height, exactWidth: max(0.0, place[2]), exactHeight: max(0.0, place[3]))
                child.frame.origin = CGPoint(x: place[0], y: place[1])
            }
        }
        return size
    }

    private func placement(_ child: AyuGramPluginNode, in parent: AyuGramPluginNode) -> AyuGramPluginPlacement {
        if let placement = child.placement {
            return placement
        }
        switch parent.kind {
        case "linear":
            return AyuGramPluginPlacement(width: parent.flag("vertical") ? AyuGramPluginPlacement.match : AyuGramPluginPlacement.wrap, height: AyuGramPluginPlacement.wrap)
        case "list":
            return AyuGramPluginPlacement(width: AyuGramPluginPlacement.match, height: AyuGramPluginPlacement.wrap)
        case "scroll":
            return AyuGramPluginPlacement(width: parent.flag("vertical") ? AyuGramPluginPlacement.match : AyuGramPluginPlacement.wrap, height: AyuGramPluginPlacement.wrap)
        case "relative":
            return AyuGramPluginPlacement(width: AyuGramPluginPlacement.wrap, height: AyuGramPluginPlacement.wrap)
        case "pager":
            return AyuGramPluginPlacement(width: AyuGramPluginPlacement.match, height: AyuGramPluginPlacement.match)
        default:
            return AyuGramPluginPlacement(width: AyuGramPluginPlacement.match, height: child.isContainer ? AyuGramPluginPlacement.match : AyuGramPluginPlacement.wrap)
        }
    }

    private func place(_ child: AyuGramPluginNode, _ x: CGFloat, _ y: CGFloat) {
        child.frame.origin = CGPoint(x: x.rounded(), y: y.rounded())
    }

    private func frame(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, _ minimum: CGSize) -> CGSize {
        let padding = node.padding
        var content = CGSize()
        var stretched: [(AyuGramPluginNode, AyuGramPluginPlacement)] = []
        let children = node.children.filter { !$0.isGone }
        for child in children {
            let placement = self.placement(child, in: node)
            let size = self.fit(child, width: width.child(placement.width, used: padding.horizontal + placement.margins.horizontal), height: height.child(placement.height, used: padding.vertical + placement.margins.vertical))
            content.width = max(content.width, size.width + placement.margins.horizontal)
            content.height = max(content.height, size.height + placement.margins.vertical)
            if (placement.width == AyuGramPluginPlacement.match && !width.isExact) || (placement.height == AyuGramPluginPlacement.match && !height.isExact) {
                stretched.append((child, placement))
            }
        }
        let size = CGSize(width: width.resolved(max(minimum.width, content.width + padding.horizontal)), height: height.resolved(max(minimum.height, content.height + padding.vertical)))
        for (child, placement) in stretched {
            let _ = self.fit(child, width: AyuGramPluginSpan.exact(size.width).child(placement.width, used: padding.horizontal + placement.margins.horizontal), height: AyuGramPluginSpan.exact(size.height).child(placement.height, used: padding.vertical + placement.margins.vertical))
        }
        for child in children {
            let placement = self.placement(child, in: node)
            let available = CGSize(width: size.width - padding.horizontal - placement.margins.horizontal, height: size.height - padding.vertical - placement.margins.vertical)
            self.place(child, padding.left + placement.margins.left + AyuGramPluginGravity.offset(horizontal: placement.gravity, size: child.frame.width, available: available.width), padding.top + placement.margins.top + AyuGramPluginGravity.offset(vertical: placement.gravity, size: child.frame.height, available: available.height))
        }
        node.contentSize = size
        return size
    }

    private func linear(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, _ minimum: CGSize) -> CGSize {
        let isVertical = node.flag("vertical")
        let padding = node.padding
        let gravity = node.integer("gravity") ?? 0
        let main = isVertical ? height : width
        let cross = isVertical ? width : height
        let mainPadding = isVertical ? padding.vertical : padding.horizontal
        let crossPadding = isVertical ? padding.horizontal : padding.vertical
        let entries = node.children.filter { !$0.isGone }.map { ($0, self.placement($0, in: node)) }
        let mainMargins: (AyuGramPluginPlacement) -> CGFloat = { isVertical ? $0.margins.vertical : $0.margins.horizontal }
        let crossMargins: (AyuGramPluginPlacement) -> CGFloat = { isVertical ? $0.margins.horizontal : $0.margins.vertical }
        let mainLength: (AyuGramPluginNode) -> CGFloat = { isVertical ? $0.frame.height : $0.frame.width }
        let crossLength: (AyuGramPluginNode) -> CGFloat = { isVertical ? $0.frame.width : $0.frame.height }
        let fit: (AyuGramPluginNode, AyuGramPluginSpan, AyuGramPluginSpan) -> Void = { child, main, cross in
            let _ = self.fit(child, width: isVertical ? cross : main, height: isVertical ? main : cross)
        }
        let crossSpan: (AyuGramPluginPlacement) -> AyuGramPluginSpan = { placement in
            return cross.child(isVertical ? placement.width : placement.height, used: crossPadding + crossMargins(placement))
        }
        let totalWeight = entries.reduce(0.0) { $0 + $1.1.weight }
        var total: CGFloat = 0.0
        var consumed: CGFloat = 0.0
        var skipped = false
        for (child, placement) in entries {
            let length = isVertical ? placement.height : placement.width
            let isExcess = length == 0.0 && placement.weight > 0.0
            if isExcess, main.isExact {
                total += mainMargins(placement)
                skipped = true
                continue
            }
            let used = totalWeight == 0.0 ? total : 0.0
            fit(child, main.child(isExcess ? AyuGramPluginPlacement.wrap : length, used: mainPadding + mainMargins(placement) + used), crossSpan(placement))
            if isExcess {
                consumed += mainLength(child)
            }
            total += mainLength(child) + mainMargins(placement)
        }
        total += mainPadding
        let mainSize = main.resolved(max(total, isVertical ? minimum.height : minimum.width))
        var rest = mainSize - total + consumed
        if skipped || (rest != 0.0 && totalWeight > 0.0) {
            var weights = node.number("weightSum").flatMap { $0 > 0.0 ? $0 : nil } ?? totalWeight
            for (child, placement) in entries where placement.weight > 0.0 {
                let share = weights > 0.0 ? rest * placement.weight / weights : 0.0
                rest -= share
                weights -= placement.weight
                let length = isVertical ? placement.height : placement.width
                fit(child, .exact(max(0.0, length == 0.0 ? share : mainLength(child) + share)), crossSpan(placement))
            }
        }
        var widest: CGFloat = 0.0
        for (child, placement) in entries {
            widest = max(widest, crossLength(child) + crossMargins(placement))
        }
        let crossSize = cross.resolved(max(widest + crossPadding, isVertical ? minimum.width : minimum.height))
        if !cross.isExact {
            for (child, placement) in entries where (isVertical ? placement.width : placement.height) == AyuGramPluginPlacement.match {
                fit(child, .exact(mainLength(child)), .exact(max(0.0, crossSize - crossPadding - crossMargins(placement))))
            }
        }
        let content = entries.reduce(mainPadding) { $0 + mainLength($1.0) + mainMargins($1.1) }
        let slack = mainSize - content
        var position = isVertical ? padding.top : padding.left
        position += isVertical ? AyuGramPluginGravity.offset(vertical: gravity, size: 0.0, available: slack) : AyuGramPluginGravity.offset(horizontal: gravity, size: 0.0, available: slack)
        for (child, placement) in entries {
            let available = crossSize - crossPadding - crossMargins(placement)
            if isVertical {
                position += placement.margins.top
                let own = AyuGramPluginGravity.horizontal(placement.gravity) != 0 ? placement.gravity : gravity
                self.place(child, padding.left + placement.margins.left + AyuGramPluginGravity.offset(horizontal: own, size: child.frame.width, available: available), position)
                position += child.frame.height + placement.margins.bottom
            } else {
                position += placement.margins.left
                let own = AyuGramPluginGravity.vertical(placement.gravity) != 0 ? placement.gravity : gravity
                self.place(child, position, padding.top + placement.margins.top + AyuGramPluginGravity.offset(vertical: own, size: child.frame.height, available: available))
                position += child.frame.width + placement.margins.right
            }
        }
        let size = isVertical ? CGSize(width: crossSize, height: mainSize) : CGSize(width: mainSize, height: crossSize)
        node.contentSize = size
        return size
    }

    private func scroll(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, _ minimum: CGSize) -> CGSize {
        let isVertical = node.flag("vertical")
        let padding = node.padding
        let columns = max(1, min(12, node.integer("columns") ?? 1))
        let entries = node.children.filter { !$0.isGone }.map { ($0, self.placement($0, in: node)) }
        let inner = isVertical ? width.reduced(padding.horizontal) : height.reduced(padding.vertical)
        let cell: AyuGramPluginSpan
        if columns > 1, let limit = inner.limit {
            cell = .exact((limit / CGFloat(columns)).rounded(.down))
        } else {
            cell = inner
        }
        let grid: () -> CGSize = {
            var content = CGSize(width: inner.limit ?? 0.0, height: 0.0)
            let side = cell.limit ?? 0.0
            var column = 0
            var row: CGFloat = 0.0
            for (child, placement) in entries {
                let span = max(1, min(columns, child.integer("span") ?? 1))
                if column + span > columns {
                    content.height += row
                    column = 0
                    row = 0.0
                }
                let size = self.fit(child, width: AyuGramPluginSpan.exact(side * CGFloat(span)).child(placement.width, used: placement.margins.horizontal), height: placement.height >= 0.0 ? .exact(placement.height) : .free)
                self.place(child, padding.left + placement.margins.left + CGFloat(column) * side, padding.top + content.height + placement.margins.top)
                row = max(row, size.height + placement.margins.vertical)
                column += span
            }
            content.height += row
            return CGSize(width: content.width + padding.horizontal, height: content.height + padding.vertical)
        }
        let stack: () -> CGSize = {
            var content = CGSize()
            for (child, placement) in entries {
                if isVertical {
                    let size = self.fit(child, width: cell.child(placement.width, used: placement.margins.horizontal), height: placement.height >= 0.0 ? .exact(placement.height) : .free)
                    let outer = CGSize(width: size.width + placement.margins.horizontal, height: size.height + placement.margins.vertical)
                    self.place(child, padding.left + placement.margins.left + AyuGramPluginGravity.offset(horizontal: placement.gravity, size: outer.width, available: cell.limit ?? outer.width), padding.top + content.height + placement.margins.top)
                    content.width = max(content.width, outer.width)
                    content.height += outer.height
                } else {
                    let size = self.fit(child, width: placement.width >= 0.0 ? .exact(placement.width) : .free, height: cell.child(placement.height, used: placement.margins.vertical))
                    self.place(child, padding.left + content.width + placement.margins.left, padding.top + placement.margins.top)
                    content.width += size.width + placement.margins.horizontal
                    content.height = max(content.height, size.height + placement.margins.vertical)
                }
            }
            return CGSize(width: content.width + padding.horizontal, height: content.height + padding.vertical)
        }
        var content = isVertical && columns > 1 && cell.isExact ? grid() : stack()
        let size = CGSize(width: width.resolved(max(minimum.width, content.width)), height: height.resolved(max(minimum.height, content.height)))
        if node.kind == "scroll", node.flag("fill"), let (child, placement) = entries.first {
            if isVertical, content.height < size.height {
                let _ = self.fit(child, width: cell.child(placement.width, used: placement.margins.horizontal), height: .exact(max(0.0, size.height - padding.vertical - placement.margins.vertical)))
                content.height = size.height
            } else if !isVertical, content.width < size.width {
                let _ = self.fit(child, width: .exact(max(0.0, size.width - padding.horizontal - placement.margins.horizontal)), height: cell.child(placement.height, used: placement.margins.vertical))
                content.width = size.width
            }
        }
        if !inner.isExact {
            for (child, placement) in entries where columns == 1 {
                if isVertical, placement.width == AyuGramPluginPlacement.match {
                    let _ = self.fit(child, width: .exact(max(0.0, size.width - padding.horizontal - placement.margins.horizontal)), height: .exact(child.frame.height))
                } else if !isVertical, placement.height == AyuGramPluginPlacement.match {
                    let _ = self.fit(child, width: .exact(child.frame.width), height: .exact(max(0.0, size.height - padding.vertical - placement.margins.vertical)))
                }
            }
        }
        node.contentSize = content
        return size
    }

    private func pager(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, _ minimum: CGSize) -> CGSize {
        let isVertical = node.flag("vertical")
        let padding = node.padding
        let entries = node.children.filter { !$0.isGone }.map { ($0, self.placement($0, in: node)) }
        var size = CGSize(width: width.limit ?? 0.0, height: height.limit ?? 0.0)
        if !width.isExact || !height.isExact {
            var content = CGSize()
            for (child, placement) in entries {
                let fitted = self.fit(child, width: width.child(placement.width, used: padding.horizontal + placement.margins.horizontal), height: height.child(placement.height, used: padding.vertical + placement.margins.vertical))
                content.width = max(content.width, fitted.width + placement.margins.horizontal)
                content.height = max(content.height, fitted.height + placement.margins.vertical)
            }
            size = CGSize(width: width.resolved(max(minimum.width, content.width + padding.horizontal)), height: height.resolved(max(minimum.height, content.height + padding.vertical)))
        }
        for (index, (child, placement)) in entries.enumerated() {
            let _ = self.fit(child, width: .exact(max(0.0, size.width - padding.horizontal - placement.margins.horizontal)), height: .exact(max(0.0, size.height - padding.vertical - placement.margins.vertical)))
            let shift = CGFloat(index) * (isVertical ? size.height : size.width)
            self.place(child, padding.left + placement.margins.left + (isVertical ? 0.0 : shift), padding.top + placement.margins.top + (isVertical ? shift : 0.0))
        }
        let count = CGFloat(max(1, entries.count))
        node.contentSize = CGSize(width: isVertical ? size.width : size.width * count, height: isVertical ? size.height * count : size.height)
        return size
    }

    private struct Edges {
        var start: CGFloat?
        var end: CGFloat?
    }

    private func ordered(_ children: [AyuGramPluginNode], _ anchors: [Int: AyuGramPluginNode], _ rules: Set<Int>) -> [AyuGramPluginNode] {
        var result: [AyuGramPluginNode] = []
        var visited = Set<Int64>()
        func visit(_ child: AyuGramPluginNode) {
            guard visited.insert(child.id).inserted else {
                return
            }
            for (rule, anchor) in child.placement?.rules ?? [:] where rules.contains(rule) {
                if let target = anchors[anchor] {
                    visit(target)
                }
            }
            result.append(child)
        }
        for child in children {
            visit(child)
        }
        return result
    }

    private func relative(_ node: AyuGramPluginNode, _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan, _ minimum: CGSize) -> CGSize {
        let padding = node.padding
        let children = node.children.filter { !$0.isGone }
        var anchors: [Int: AyuGramPluginNode] = [:]
        for child in children {
            if let id = child.integer("androidId"), id > 0 {
                anchors[id] = child
            }
        }
        var horizontal: [Int64: Edges] = [:]
        var vertical: [Int64: Edges] = [:]
        let has: (AyuGramPluginPlacement, Int) -> Bool = { ($0.rules[$1] ?? 0) != 0 }
        let solve: (CGFloat?, CGFloat?) -> Void = { fullWidth, fullHeight in
            horizontal.removeAll()
            vertical.removeAll()
            for child in self.ordered(children, anchors, [0, 1, 5, 7, 16, 17, 18, 19]) {
                let placement = self.placement(child, in: node)
                var edges = Edges()
                for rule in [0, 16] {
                    if let id = placement.rules[rule], let anchor = anchors[id], let start = horizontal[anchor.id]?.start {
                        edges.end = start - (anchor.placement?.margins.left ?? 0.0) - placement.margins.right
                    }
                }
                for rule in [1, 17] {
                    if let id = placement.rules[rule], let anchor = anchors[id], let end = horizontal[anchor.id]?.end {
                        edges.start = end + (anchor.placement?.margins.right ?? 0.0) + placement.margins.left
                    }
                }
                for rule in [5, 18] {
                    if let id = placement.rules[rule], let anchor = anchors[id], let start = horizontal[anchor.id]?.start {
                        edges.start = start + placement.margins.left
                    }
                }
                for rule in [7, 19] {
                    if let id = placement.rules[rule], let anchor = anchors[id], let end = horizontal[anchor.id]?.end {
                        edges.end = end - placement.margins.right
                    }
                }
                if has(placement, 9) || has(placement, 20) {
                    edges.start = padding.left + placement.margins.left
                }
                if has(placement, 11) || has(placement, 21), let fullWidth {
                    edges.end = fullWidth - padding.right - placement.margins.right
                }
                let span: AyuGramPluginSpan
                if let start = edges.start, let end = edges.end {
                    span = .exact(max(0.0, end - start))
                } else {
                    let used = (edges.start ?? padding.left + placement.margins.left) + (edges.end.flatMap { end in fullWidth.map { $0 - end } } ?? padding.right + placement.margins.right)
                    span = (fullWidth.map { .exact($0) } ?? width).child(placement.width, used: used)
                }
                let size = self.fit(child, width: span, height: height.child(placement.height, used: padding.vertical + placement.margins.vertical))
                if let start = edges.start, edges.end == nil {
                    edges.end = start + size.width
                } else if let end = edges.end, edges.start == nil {
                    edges.start = end - size.width
                } else if edges.start == nil {
                    if has(placement, 13) || has(placement, 14), let fullWidth {
                        edges.start = padding.left + (fullWidth - padding.horizontal - size.width) / 2.0
                    } else {
                        edges.start = padding.left + placement.margins.left
                    }
                    edges.end = (edges.start ?? 0.0) + size.width
                }
                horizontal[child.id] = edges
            }
            for child in self.ordered(children, anchors, [2, 3, 4, 6, 8]) {
                let placement = self.placement(child, in: node)
                let sides = horizontal[child.id] ?? Edges()
                var edges = Edges()
                if let id = placement.rules[2], let anchor = anchors[id], let start = vertical[anchor.id]?.start {
                    edges.end = start - (anchor.placement?.margins.top ?? 0.0) - placement.margins.bottom
                }
                if let id = placement.rules[3], let anchor = anchors[id], let end = vertical[anchor.id]?.end {
                    edges.start = end + (anchor.placement?.margins.bottom ?? 0.0) + placement.margins.top
                }
                for rule in [4, 6] {
                    if let id = placement.rules[rule], let anchor = anchors[id], let start = vertical[anchor.id]?.start {
                        edges.start = start + placement.margins.top
                    }
                }
                if let id = placement.rules[8], let anchor = anchors[id], let end = vertical[anchor.id]?.end {
                    edges.end = end - placement.margins.bottom
                }
                if has(placement, 10) {
                    edges.start = padding.top + placement.margins.top
                }
                if has(placement, 12), let fullHeight {
                    edges.end = fullHeight - padding.bottom - placement.margins.bottom
                }
                let span: AyuGramPluginSpan
                if let start = edges.start, let end = edges.end {
                    span = .exact(max(0.0, end - start))
                } else {
                    let used = (edges.start ?? padding.top + placement.margins.top) + (edges.end.flatMap { end in fullHeight.map { $0 - end } } ?? padding.bottom + placement.margins.bottom)
                    span = (fullHeight.map { .exact($0) } ?? height).child(placement.height, used: used)
                }
                let size = self.fit(child, width: .exact(max(0.0, (sides.end ?? 0.0) - (sides.start ?? 0.0))), height: span)
                if let start = edges.start, edges.end == nil {
                    edges.end = start + size.height
                } else if let end = edges.end, edges.start == nil {
                    edges.start = end - size.height
                } else if edges.start == nil {
                    if has(placement, 13) || has(placement, 15), let fullHeight {
                        edges.start = padding.top + (fullHeight - padding.vertical - size.height) / 2.0
                    } else {
                        edges.start = padding.top + placement.margins.top
                    }
                    edges.end = (edges.start ?? 0.0) + size.height
                }
                vertical[child.id] = edges
            }
        }
        let exactWidth = width.isExact ? width.limit : nil
        let exactHeight = height.isExact ? height.limit : nil
        solve(exactWidth, exactHeight)
        var size = CGSize(width: minimum.width, height: minimum.height)
        for child in children {
            let margins = child.placement?.margins ?? AyuGramPluginInsets()
            size.width = max(size.width, (horizontal[child.id]?.end ?? 0.0) + margins.right + padding.right)
            size.height = max(size.height, (vertical[child.id]?.end ?? 0.0) + margins.bottom + padding.bottom)
        }
        size = CGSize(width: width.resolved(size.width), height: height.resolved(size.height))
        if exactWidth == nil || exactHeight == nil {
            solve(size.width, size.height)
        }
        for child in children {
            self.place(child, horizontal[child.id]?.start ?? 0.0, vertical[child.id]?.start ?? 0.0)
        }
        node.contentSize = size
        return size
    }
}
