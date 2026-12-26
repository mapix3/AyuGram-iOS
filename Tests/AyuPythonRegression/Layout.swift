import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

@main
enum AyuGramPluginLayoutTests {
    static var checks = 0
    static var identifiers: Int64 = 0

    static func expect(_ condition: Bool, _ text: String) {
        checks += 1
        if !condition {
            print("FAILED: " + text)
            exit(1)
        }
    }

    static func view(_ kind: String, _ props: [String: Any] = [:], _ layout: [String: Any]? = nil, _ children: [[String: Any]] = []) -> [String: Any] {
        identifiers += 1
        var result: [String: Any] = ["id": NSNumber(value: identifiers), "kind": kind, "props": props.mapValues(boxed), "children": children]
        if let layout {
            result["layout"] = layout.mapValues(boxed)
        }
        return result
    }

    static func boxed(_ value: Any) -> Any {
        switch value {
        case let value as Bool:
            return NSNumber(value: value)
        case let value as Int:
            return NSNumber(value: value)
        case let value as Double:
            return NSNumber(value: value)
        case let value as [Int]:
            return value.map { NSNumber(value: $0) }
        case let value as [Double]:
            return value.map { NSNumber(value: $0) }
        case let value as [String: Int]:
            return value.mapValues { NSNumber(value: $0) }
        default:
            return value
        }
    }

    static func leaf(_ width: Int, _ height: Int, _ layout: [String: Any]? = nil, _ props: [String: Any] = [:]) -> [String: Any] {
        return view("text", props.merging(["tw": width, "th": height], uniquingKeysWith: { $1 }), layout)
    }

    static func solve(_ value: [String: Any], _ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> AyuGramPluginNode {
        guard let node = AyuGramPluginNode(value) else {
            print("FAILED: node")
            exit(1)
        }
        let layout = AyuGramPluginLayout(measure: { node, width, _ in
            let natural = node.number("tw") ?? 0.0
            let line = node.number("th") ?? 0.0
            guard let limit = width.limit, limit > 0.0, natural > limit else {
                return CGSize(width: natural, height: line)
            }
            return CGSize(width: limit, height: line * (natural / limit).rounded(.up))
        })
        _ = layout.fit(node, width: width, height: height)
        return node
    }

    static func same(_ node: AyuGramPluginNode, _ x: Double, _ y: Double, _ width: Double, _ height: Double, _ text: String) {
        expect(node.frame == CGRect(x: x, y: y, width: width, height: height), text + " " + String(describing: node.frame))
    }

    static func main() {
        var root = solve(view("linear", ["vertical": true, "padding": [10, 5, 10, 5]], nil, [
            leaf(50, 20),
            leaf(300, 20, ["w": -2, "h": -2, "gravity": 1]),
            leaf(40, 30, ["w": 40, "h": 30, "gravity": 5, "margins": [0, 8, 4, 0]])
        ]), .exact(200.0), .free)
        expect(root.frame.size == CGSize(width: 200.0, height: 5.0 + 20.0 + 40.0 + 38.0 + 5.0), "vertical size")
        same(root.children[0], 10.0, 5.0, 180.0, 20.0, "a child without parameters fills the width")
        same(root.children[1], 10.0, 25.0, 180.0, 40.0, "wrapping text")
        same(root.children[2], 146.0, 73.0, 40.0, 30.0, "right gravity with margins")

        root = solve(view("linear", ["vertical": false], nil, [
            leaf(30, 20, ["w": -2, "h": -2]),
            leaf(10, 20, ["w": 0, "h": -2, "weight": 1.0]),
            leaf(10, 40, ["w": 0, "h": -2, "weight": 3.0]),
            leaf(30, 20, ["w": 30, "h": -1])
        ]), .exact(260.0), .free)
        expect(root.frame.size == CGSize(width: 260.0, height: 40.0), "horizontal size")
        same(root.children[1], 30.0, 0.0, 50.0, 20.0, "first weight")
        same(root.children[2], 80.0, 0.0, 150.0, 40.0, "second weight")
        same(root.children[3], 230.0, 0.0, 30.0, 40.0, "matching the height")

        root = solve(view("linear", ["vertical": true, "gravity": 17], nil, [leaf(50, 20, ["w": -2, "h": -2])]), .exact(100.0), .exact(100.0))
        same(root.children[0], 25.0, 40.0, 50.0, 20.0, "centre gravity")

        root = solve(view("frame", ["padding": [4, 4, 4, 4]], nil, [
            leaf(20, 20, ["w": -1, "h": -1]),
            leaf(50, 60, ["w": -2, "h": -2, "gravity": 85, "margins": [0, 0, 6, 6]])
        ]), .atMost(300.0), .atMost(300.0))
        expect(root.frame.size == CGSize(width: 64.0, height: 74.0), "a frame wraps the largest child")
        same(root.children[0], 4.0, 4.0, 56.0, 66.0, "a matching child is stretched afterwards")
        same(root.children[1], 4.0, 4.0, 50.0, 60.0, "bottom right gravity")

        root = solve(view("scroll", ["vertical": true, "fill": true], nil, [
            view("linear", ["vertical": true], ["w": -1, "h": -2], [leaf(10, 30), leaf(10, 10, ["w": -1, "h": 0, "weight": 1.0])])
        ]), .exact(100.0), .exact(200.0))
        same(root.children[0], 0.0, 0.0, 100.0, 200.0, "fillViewport")
        same(root.children[0].children[1], 0.0, 30.0, 100.0, 170.0, "a weight inside of a filled scroll")

        root = solve(view("scroll", ["vertical": true], nil, [
            view("linear", ["vertical": true], ["w": -1, "h": -2], (0 ..< 20).map { _ in leaf(10, 30) })
        ]), .exact(100.0), .atMost(200.0))
        expect(root.frame.height == 200.0 && root.contentSize.height == 600.0, "scrolling content")

        root = solve(view("list", ["vertical": true, "columns": 3], nil, (0 ..< 7).map { leaf(10, 10 + $0, ["w": -1, "h": -2]) }), .exact(300.0), .atMost(1000.0))
        same(root.children[4], 100.0, 12.0, 100.0, 14.0, "a grid cell")
        same(root.children[6], 0.0, 27.0, 100.0, 16.0, "the last grid row")
        expect(root.contentSize.height == 43.0, "the grid height")

        root = solve(view("list", ["vertical": true, "columns": 4, "padding": [10, 0, 10, 0]], nil, [
            leaf(10, 10, ["w": -1, "h": -2]),
            leaf(10, 20, ["w": -1, "h": -2], ["span": 2]),
            leaf(10, 30, ["w": -1, "h": -2, "margins": [4, 3, 4, 3]], ["span": 2]),
            leaf(10, 10, ["w": 30, "h": 12], ["span": 9]),
            leaf(10, 10, ["w": -1, "h": -2])
        ]), .exact(220.0), .atMost(1000.0))
        same(root.children[0], 10.0, 0.0, 50.0, 10.0, "a cell of a grid with padding")
        same(root.children[1], 60.0, 0.0, 100.0, 20.0, "a cell over two columns")
        same(root.children[2], 14.0, 23.0, 92.0, 30.0, "a wide cell moves to the next row")
        same(root.children[3], 10.0, 56.0, 30.0, 12.0, "a span is limited by the columns")
        same(root.children[4], 10.0, 68.0, 50.0, 10.0, "a full row is left at once")
        expect(root.contentSize.height == 78.0, "the height of a grid with spans")

        root = solve(view("pager", ["vertical": false], nil, [
            leaf(50, 20, ["w": -1, "h": -1]),
            leaf(50, 20, ["w": -1, "h": -1], ["visible": 8]),
            view("linear", ["vertical": true], ["w": -1, "h": -1, "margins": [10, 5, 20, 15]], [leaf(10, 10)])
        ]), .exact(300.0), .exact(200.0))
        same(root.children[0], 0.0, 0.0, 300.0, 200.0, "a page fills the pager")
        same(root.children[2], 310.0, 5.0, 270.0, 180.0, "the next page keeps its margins")
        same(root.children[2].children[0], 0.0, 0.0, 270.0, 10.0, "a page is a normal container")
        expect(root.contentSize == CGSize(width: 600.0, height: 200.0), "pages stand side by side")

        root = solve(view("pager", ["vertical": true, "padding": [5, 5, 5, 5]], nil, [
            leaf(50, 20, ["w": -1, "h": -2]),
            leaf(50, 60, ["w": -1, "h": -2])
        ]), .exact(100.0), .free)
        expect(root.frame.size == CGSize(width: 100.0, height: 70.0), "a pager wraps the highest page")
        same(root.children[1], 5.0, 75.0, 90.0, 60.0, "vertical pages stand below each other")
        expect(root.contentSize == CGSize(width: 100.0, height: 140.0), "the height of vertical pages")

        root = solve(view("linear", ["vertical": true], nil, [view("pager", [:], nil, []), leaf(10, 10)]), .exact(100.0), .exact(50.0))
        expect(root.children[0].contentSize.width == 100.0, "an empty pager has one page")

        root = solve(view("relative", [:], nil, [
            leaf(40, 40, ["w": 40, "h": 40, "rules": ["9": -1, "15": -1]], ["androidId": 7]),
            leaf(30, 20, ["w": -2, "h": -2, "rules": ["11": -1, "15": -1]], ["androidId": 8]),
            leaf(500, 20, ["w": -1, "h": -2, "rules": ["1": 7, "0": 8], "margins": [8, 0, 8, 0]], ["androidId": 9]),
            leaf(60, 10, ["w": -2, "h": -2, "rules": ["3": 9, "5": 9]])
        ]), .exact(286.0), .exact(100.0))
        same(root.children[0], 0.0, 30.0, 40.0, 40.0, "aligned to the left, centred vertically")
        same(root.children[1], 256.0, 40.0, 30.0, 20.0, "aligned to the right")
        same(root.children[2], 48.0, 0.0, 200.0, 60.0, "between two anchors")
        same(root.children[3], 48.0, 60.0, 60.0, 10.0, "below an anchor")

        root = solve(view("relative", [:], nil, [
            leaf(50, 20, ["w": -2, "h": -2, "rules": ["12": -1, "14": -1]]),
            leaf(80, 60, ["w": -2, "h": -2])
        ]), .atMost(300.0), .atMost(300.0))
        expect(root.frame.size == CGSize(width: 80.0, height: 60.0), "a relative layout wraps its children")
        same(root.children[0], 15.0, 40.0, 50.0, 20.0, "bottom and centre after wrapping")

        root = solve(view("linear", ["vertical": true], nil, [
            leaf(50, 20, nil, ["visible": 8]),
            leaf(50, 20, nil, ["visible": 4]),
            leaf(50, 20, nil, ["minHeight": 48])
        ]), .exact(100.0), .free)
        expect(root.frame.height == 68.0, "gone, invisible and minimum height")

        root = solve(view("linear", ["vertical": true], nil, [
            view("frame", ["measured": [-1.0, 130.5]], nil, [
                leaf(20, 10, nil, ["place": [10.5, 0.0, 60.25, 40.0]]),
                leaf(20, 10, ["w": -2, "h": -2, "gravity": 85])
            ]),
            leaf(300, 20, nil, ["measured": [80.25, -1.0]]),
            leaf(10, 10)
        ]), .exact(200.0), .free)
        same(root.children[0], 0.0, 0.0, 200.0, 130.5, "a measured height is kept exactly")
        same(root.children[0].children[0], 10.5, 0.0, 60.25, 40.0, "a placed child gets its own frame")
        expect(root.children[0].children[1].frame.maxX == 200.0 && root.children[0].children[1].frame.maxY >= 130.0, "children are arranged inside of the measured size")
        same(root.children[1], 0.0, 131.0, 80.25, 80.0, "a measured width changes the height of a text")
        expect(root.children[2].frame.minY == 211.0, "views follow a measured view")

        root = solve(view("frame", ["measured": [50.0, 40.0]], nil, [
            view("linear", ["vertical": false, "place": [5.0, 5.0, 30.0, 20.0]], nil, [leaf(10, 10, ["w": 0, "h": -2, "weight": 1.0]), leaf(10, 10, ["w": 0, "h": -2, "weight": 1.0])]),
            leaf(10, 10, nil, ["visible": 8, "place": [1.0, 1.0, 9.0, 9.0]])
        ]), .exact(300.0), .exact(300.0))
        expect(root.frame.size == CGSize(width: 50.0, height: 40.0), "a measured root")
        same(root.children[0], 5.0, 5.0, 30.0, 20.0, "a placed container")
        same(root.children[0].children[1], 15.0, 0.0, 15.0, 10.0, "children of a placed container share its size")

        root = solve(view("frame", ["padding": [1.0e300, 0.0, 0.0, 0.0], "measured": [1.0e308, 1.0e308]], ["w": 1.0e308, "h": 5], [
            leaf(10, 10, ["w": 1.0e308, "h": 1.0e308, "margins": [1.0e308, 1.0e308, 1.0e308, 1.0e308]], ["place": [-1.0e308, 1.0e308, 1.0e308, 1.0e308]])
        ]), .exact(100.0), .free)
        root.walk { item in
            expect(item.frame.width.isFinite && item.frame.height.isFinite && abs(item.frame.midX) < 1.0e9 && abs(item.frame.midY) < 1.0e9, "huge numbers are bounded")
        }

        let tree = view("linear", ["vertical": true], nil, [leaf(10, 10), leaf(10, 20)])
        let node = solve(tree, .exact(100.0), .free)
        let first = node.children[0]
        expect(node.children[0].merge(["th": NSNumber(value: 50), "tw": NSNumber(value: 10), "hint": NSNull()]) == ["th"], "only changed values are reported")
        var known: [Int64: AyuGramPluginNode] = [:]
        node.walk { known[$0.id] = $0 }
        var moved = tree
        moved["children"] = [leaf(5, 5), (tree["children"] as! [[String: Any]])[0]]
        node.replace(with: AyuGramPluginNode(moved)!, reusing: known)
        expect(node.children.count == 2 && node.children[1] === first && first.parent === node, "views are kept when the tree changes")

        var nested = leaf(1, 1)
        for _ in 0 ..< 200 {
            nested = view("frame", [:], nil, [nested])
        }
        var depth = 0
        AyuGramPluginNode(nested)?.walk { _ in depth += 1 }
        expect(depth == 60, "very deep trees are cut")

        var generator = SystemRandomNumberGenerator()
        for _ in 0 ..< 400 {
            func build(_ level: Int) -> [String: Any] {
                let sizes = [-1, -2, 0, 10, 80, 400]
                var layout: [String: Any] = ["w": sizes.randomElement(using: &generator)!, "h": sizes.randomElement(using: &generator)!, "gravity": [0, 1, 5, 16, 17, 80, 85, 119].randomElement(using: &generator)!]
                if Bool.random(using: &generator) {
                    layout["weight"] = 1.0
                }
                layout["rules"] = [String(Int.random(in: 0 ... 21, using: &generator)): [-1, 1, 2, 3].randomElement(using: &generator)!]
                guard level < 4 else {
                    return leaf(Int.random(in: 0 ... 500, using: &generator), 16, layout, ["androidId": Int.random(in: 1 ... 3, using: &generator)])
                }
                let kind = ["linear", "frame", "relative", "scroll", "list", "pager", "text"].randomElement(using: &generator)!
                return view(kind, ["vertical": Bool.random(using: &generator), "columns": Int.random(in: 0 ... 4, using: &generator), "span": Int.random(in: 0 ... 5, using: &generator), "androidId": Int.random(in: 1 ... 3, using: &generator), "fill": Bool.random(using: &generator)], layout, (0 ..< Int.random(in: 0 ... 4, using: &generator)).map { _ in build(level + 1) })
            }
            let node = solve(build(0), .exact(320.0), Bool.random(using: &generator) ? .atMost(500.0) : .exact(500.0))
            var isValid = node.frame.width == 320.0 && node.frame.height <= 500.0
            node.walk { item in
                isValid = isValid && item.frame.width >= 0.0 && item.frame.height >= 0.0 && item.frame.origin.x.isFinite && item.frame.origin.y.isFinite && item.frame.width.isFinite && item.frame.height.isFinite
            }
            expect(isValid, "random trees stay finite")
        }
        print("ok, " + String(checks) + " checks")
    }
}
