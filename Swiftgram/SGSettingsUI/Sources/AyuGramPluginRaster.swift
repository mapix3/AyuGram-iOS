import Foundation

typealias AyuGramPluginPoint = SIMD2<Double>

struct AyuGramPluginMatrix: Equatable {
    var a: Double
    var b: Double
    var c: Double
    var d: Double
    var x: Double
    var y: Double

    static let identity = AyuGramPluginMatrix()

    init(a: Double = 1.0, b: Double = 0.0, c: Double = 0.0, d: Double = 1.0, x: Double = 0.0, y: Double = 0.0) {
        self.a = a
        self.b = b
        self.c = c
        self.d = d
        self.x = x
        self.y = y
    }

    init?(_ values: [Double]) {
        guard values.count >= 6, values.allSatisfy({ $0.isFinite }) else {
            return nil
        }
        self.init(a: values[0], b: values[1], c: values[2], d: values[3], x: values[4], y: values[5])
    }

    func times(_ other: AyuGramPluginMatrix) -> AyuGramPluginMatrix {
        return AyuGramPluginMatrix(
            a: self.a * other.a + self.c * other.b,
            b: self.b * other.a + self.d * other.b,
            c: self.a * other.c + self.c * other.d,
            d: self.b * other.c + self.d * other.d,
            x: self.a * other.x + self.c * other.y + self.x,
            y: self.b * other.x + self.d * other.y + self.y
        )
    }

    func map(_ point: AyuGramPluginPoint) -> AyuGramPluginPoint {
        return AyuGramPluginPoint(self.a * point.x + self.c * point.y + self.x, self.b * point.x + self.d * point.y + self.y)
    }

    func turn(_ point: AyuGramPluginPoint) -> AyuGramPluginPoint {
        return AyuGramPluginPoint(self.a * point.x + self.c * point.y, self.b * point.x + self.d * point.y)
    }

    var inverted: AyuGramPluginMatrix? {
        let size = self.a * self.d - self.b * self.c
        guard abs(size) > 1e-12, size.isFinite else {
            return nil
        }
        return AyuGramPluginMatrix(
            a: self.d / size,
            b: -self.b / size,
            c: -self.c / size,
            d: self.a / size,
            x: (self.c * self.y - self.d * self.x) / size,
            y: (self.b * self.x - self.a * self.y) / size
        )
    }

    var scale: Double {
        return abs(self.a * self.d - self.b * self.c).squareRoot()
    }

    var reach: Double {
        return max((self.a * self.a + self.b * self.b).squareRoot(), (self.c * self.c + self.d * self.d).squareRoot())
    }

    var isAligned: Bool {
        return (self.b == 0.0 && self.c == 0.0) || (self.a == 0.0 && self.d == 0.0)
    }
}

struct AyuGramPluginBounds: Equatable {
    var left: Int
    var top: Int
    var right: Int
    var bottom: Int

    static let empty = AyuGramPluginBounds(left: 0, top: 0, right: 0, bottom: 0)

    var width: Int {
        return max(0, self.right - self.left)
    }

    var height: Int {
        return max(0, self.bottom - self.top)
    }

    var isEmpty: Bool {
        return self.right <= self.left || self.bottom <= self.top
    }

    static func whole(_ value: Double) -> Int {
        guard !value.isNaN else {
            return 0
        }
        return Int(max(-1_000_000.0, min(1_000_000.0, value)))
    }

    init(left: Int, top: Int, right: Int, bottom: Int) {
        self.left = left
        self.top = top
        self.right = right
        self.bottom = bottom
    }

    init(around low: AyuGramPluginPoint, _ high: AyuGramPluginPoint) {
        self.init(
            left: AyuGramPluginBounds.whole((low.x + 1e-6).rounded(.down)),
            top: AyuGramPluginBounds.whole((low.y + 1e-6).rounded(.down)),
            right: AyuGramPluginBounds.whole((high.x - 1e-6).rounded(.up)),
            bottom: AyuGramPluginBounds.whole((high.y - 1e-6).rounded(.up))
        )
    }

    func intersection(_ other: AyuGramPluginBounds) -> AyuGramPluginBounds {
        let result = AyuGramPluginBounds(left: max(self.left, other.left), top: max(self.top, other.top), right: min(self.right, other.right), bottom: min(self.bottom, other.bottom))
        return result.isEmpty ? .empty : result
    }

    func union(_ other: AyuGramPluginBounds) -> AyuGramPluginBounds {
        if self.isEmpty {
            return other
        }
        if other.isEmpty {
            return self
        }
        return AyuGramPluginBounds(left: min(self.left, other.left), top: min(self.top, other.top), right: max(self.right, other.right), bottom: max(self.bottom, other.bottom))
    }

    func grown(_ value: Int) -> AyuGramPluginBounds {
        return AyuGramPluginBounds(left: self.left - value, top: self.top - value, right: self.right + value, bottom: self.bottom + value)
    }

    func moved(_ x: Int, _ y: Int) -> AyuGramPluginBounds {
        return AyuGramPluginBounds(left: self.left + x, top: self.top + y, right: self.right + x, bottom: self.bottom + y)
    }
}

struct AyuGramPluginContour {
    var points: [AyuGramPluginPoint] = []
    var corners: [Bool] = []
    var isClosed = false

    mutating func add(_ point: AyuGramPluginPoint, isCorner: Bool) {
        self.points.append(point)
        self.corners.append(isCorner)
    }
}

enum AyuGramPluginPathItem {
    case move(AyuGramPluginPoint)
    case line(AyuGramPluginPoint)
    case quad(AyuGramPluginPoint, AyuGramPluginPoint)
    case cubic(AyuGramPluginPoint, AyuGramPluginPoint, AyuGramPluginPoint)
    case close
    case rect(AyuGramPluginPoint, AyuGramPluginPoint)
    case oval(AyuGramPluginPoint, AyuGramPluginPoint)
    case rounded(AyuGramPluginPoint, AyuGramPluginPoint, AyuGramPluginPoint)

    func moved(_ by: AyuGramPluginPoint) -> AyuGramPluginPathItem {
        switch self {
        case let .move(point):
            return .move(point + by)
        case let .line(point):
            return .line(point + by)
        case let .quad(one, point):
            return .quad(one + by, point + by)
        case let .cubic(one, two, point):
            return .cubic(one + by, two + by, point + by)
        case .close:
            return .close
        case let .rect(low, high):
            return .rect(low + by, high + by)
        case let .oval(low, high):
            return .oval(low + by, high + by)
        case let .rounded(low, high, radii):
            return .rounded(low + by, high + by, radii)
        }
    }

    var flat: [Any] {
        let numbers: ([AyuGramPluginPoint]) -> [Any] = { points in
            return points.flatMap { [$0.x, $0.y] }
        }
        switch self {
        case let .move(point):
            return ["M"] + numbers([point])
        case let .line(point):
            return ["L"] + numbers([point])
        case let .quad(one, point):
            return ["Q"] + numbers([one, point])
        case let .cubic(one, two, point):
            return ["C"] + numbers([one, two, point])
        case .close:
            return ["Z"]
        case let .rect(low, high):
            return ["R"] + numbers([low, high])
        case let .oval(low, high):
            return ["O"] + numbers([low, high])
        case let .rounded(low, high, radii):
            return ["U"] + numbers([low, high, radii])
        }
    }
}

struct AyuGramPluginShape {
    final class Part {
        let rule: String
        let first: AyuGramPluginShape
        let isFirstOdd: Bool
        let second: AyuGramPluginShape
        let isSecondOdd: Bool

        init(rule: String, first: AyuGramPluginShape, isFirstOdd: Bool, second: AyuGramPluginShape, isSecondOdd: Bool) {
            self.rule = rule
            self.first = first
            self.isFirstOdd = isFirstOdd
            self.second = second
            self.isSecondOdd = isSecondOdd
        }
    }

    var items: [AyuGramPluginPathItem] = []
    var parts: [Part] = []

    static func steps(_ radius: Double) -> Double {
        guard radius > 0.1 else {
            return .pi
        }
        return max(0.01, 2.0 * acos(1.0 - 0.1 / radius))
    }

    private static func arc(_ contour: inout AyuGramPluginContour, _ center: AyuGramPluginPoint, _ radii: AyuGramPluginPoint, from: Double, by: Double, reach: Double, isFull: Bool) {
        let count = max(isFull ? 8 : 2, Int((abs(by) / AyuGramPluginShape.steps(max(radii.x, radii.y) * reach)).rounded(.up)))
        for step in 0 ... (isFull ? count - 1 : count) {
            let angle = from + by * Double(step) / Double(count)
            contour.add(center + radii * AyuGramPluginPoint(cos(angle), sin(angle)), isCorner: false)
        }
    }

    func contours(reach: Double) -> [AyuGramPluginContour] {
        var result: [AyuGramPluginContour] = []
        var current = AyuGramPluginContour()
        var isOpen = false
        let tolerance = 0.1 / max(reach, 1e-6)

        func finish() {
            if isOpen, current.points.count > 1 {
                result.append(current)
            }
            isOpen = false
        }
        func begin(_ point: AyuGramPluginPoint) {
            finish()
            current = AyuGramPluginContour()
            current.add(point, isCorner: true)
            isOpen = true
        }
        func ready() -> AyuGramPluginPoint {
            if !isOpen {
                begin(current.points.first ?? AyuGramPluginPoint(0.0, 0.0))
            }
            return current.points[current.points.count - 1]
        }
        func count(_ bend: Double) -> Int {
            return max(1, min(400, AyuGramPluginBounds.whole((bend / tolerance).squareRoot().rounded(.up))))
        }
        func size(_ value: AyuGramPluginPoint) -> Double {
            return (value * value).sum().squareRoot()
        }
        for item in self.items {
            switch item {
            case let .move(point):
                begin(point)
            case let .line(point):
                _ = ready()
                current.add(point, isCorner: true)
            case let .quad(control, end):
                let start = ready()
                let total = count(0.25 * size(start - 2.0 * control + end))
                for step in 1 ... total {
                    let share = Double(step) / Double(total)
                    let rest = 1.0 - share
                    current.add(step == total ? end : start * (rest * rest) + control * (2.0 * rest * share) + end * (share * share), isCorner: step == total)
                }
            case let .cubic(first, second, end):
                let start = ready()
                let total = count(0.75 * max(size(start - 2.0 * first + second), size(first - 2.0 * second + end)))
                for step in 1 ... total {
                    let share = Double(step) / Double(total)
                    let rest = 1.0 - share
                    let near = start * (rest * rest * rest) + first * (3.0 * rest * rest * share)
                    let far = second * (3.0 * rest * share * share) + end * (share * share * share)
                    current.add(step == total ? end : near + far, isCorner: step == total)
                }
            case .close:
                if isOpen {
                    let start = current.points[0]
                    current.isClosed = true
                    finish()
                    current = AyuGramPluginContour()
                    current.add(start, isCorner: true)
                }
            case let .rect(low, high):
                finish()
                result.append(AyuGramPluginContour(points: [low, AyuGramPluginPoint(high.x, low.y), high, AyuGramPluginPoint(low.x, high.y)], corners: [true, true, true, true], isClosed: true))
                current = AyuGramPluginContour(points: [low], corners: [true], isClosed: false)
            case let .oval(low, high):
                finish()
                var contour = AyuGramPluginContour()
                contour.isClosed = true
                AyuGramPluginShape.arc(&contour, (low + high) / 2.0, (high - low) / 2.0, from: 0.0, by: 2.0 * .pi, reach: reach, isFull: true)
                result.append(contour)
                current = AyuGramPluginContour(points: [AyuGramPluginPoint(high.x, (low.y + high.y) / 2.0)], corners: [true], isClosed: false)
            case let .rounded(low, high, wanted):
                finish()
                let radii = AyuGramPluginPoint(min(abs(wanted.x), abs(high.x - low.x) / 2.0), min(abs(wanted.y), abs(high.y - low.y) / 2.0))
                var contour = AyuGramPluginContour()
                contour.isClosed = true
                if radii.x <= 0.0 || radii.y <= 0.0 {
                    contour.points = [low, AyuGramPluginPoint(high.x, low.y), high, AyuGramPluginPoint(low.x, high.y)]
                    contour.corners = [true, true, true, true]
                } else {
                    let near = low + radii
                    let far = high - radii
                    AyuGramPluginShape.arc(&contour, far, radii, from: 0.0, by: .pi / 2.0, reach: reach, isFull: false)
                    AyuGramPluginShape.arc(&contour, AyuGramPluginPoint(near.x, far.y), radii, from: .pi / 2.0, by: .pi / 2.0, reach: reach, isFull: false)
                    AyuGramPluginShape.arc(&contour, near, radii, from: .pi, by: .pi / 2.0, reach: reach, isFull: false)
                    AyuGramPluginShape.arc(&contour, AyuGramPluginPoint(far.x, near.y), radii, from: .pi * 1.5, by: .pi / 2.0, reach: reach, isFull: false)
                }
                result.append(contour)
                current = AyuGramPluginContour(points: [low], corners: [true], isClosed: false)
            }
        }
        finish()
        return result
    }
}

struct AyuGramPluginPen {
    enum Cap {
        case butt
        case round
        case square
    }

    enum Join {
        case miter
        case round
        case bevel
    }

    var half: Double
    var cap: Cap = .butt
    var join: Join = .miter
    var limit = 4.0
    var dash: [Double] = []
    var phase = 0.0

    private func normal(_ direction: AyuGramPluginPoint) -> AyuGramPluginPoint {
        return AyuGramPluginPoint(direction.y, -direction.x) * self.half
    }

    private func arc(_ center: AyuGramPluginPoint, _ from: AyuGramPluginPoint, _ angle: Double, _ step: Double, into result: inout [AyuGramPluginPoint]) {
        let count = max(1, min(720, Int((angle / step).rounded(.up))))
        guard count > 1 else {
            return
        }
        for index in 1 ..< count {
            let turned = angle * Double(index) / Double(count)
            let (sine, cosine) = (sin(turned), cos(turned))
            result.append(center + AyuGramPluginPoint(from.x * cosine - from.y * sine, from.x * sine + from.y * cosine))
        }
    }

    private func turn(_ point: AyuGramPluginPoint, _ enter: AyuGramPluginPoint, _ leave: AyuGramPluginPoint, room: Double, isCorner: Bool, step: Double, into result: inout [AyuGramPluginPoint]) {
        let (first, second) = (self.normal(enter), self.normal(leave))
        let cross = enter.x * leave.y - enter.y * leave.x
        let dot = (enter * leave).sum()
        if abs(cross) < 1e-9 && dot > 0.0 {
            result.append(point + second)
            return
        }
        if cross > 0.0 || abs(cross) < 1e-9 {
            switch isCorner ? self.join : .round {
            case .round:
                result.append(point + first)
                self.arc(point, first, abs(cross) < 1e-9 ? .pi : atan2(cross, dot), step, into: &result)
                result.append(point + second)
            case .miter:
                if dot > -0.999999, (2.0 / (1.0 + dot)).squareRoot() <= self.limit {
                    result.append(point + (first + second) / (1.0 + dot))
                } else {
                    result.append(point + first)
                    result.append(point + second)
                }
            case .bevel:
                result.append(point + first)
                result.append(point + second)
            }
        } else if dot > -0.9, self.half * abs(cross) / (1.0 + dot) <= room {
            result.append(point + (first + second) / (1.0 + dot))
        } else {
            result.append(point + first)
            result.append(point)
            result.append(point + second)
        }
    }

    private func side(_ points: [AyuGramPluginPoint], _ corners: [Bool], isClosed: Bool, step: Double, into result: inout [AyuGramPluginPoint]) {
        let count = points.count
        var directions: [AyuGramPluginPoint] = []
        var lengths: [Double] = []
        for index in 0 ..< (isClosed ? count : count - 1) {
            let delta = points[(index + 1) % count] - points[index]
            let length = (delta * delta).sum().squareRoot()
            directions.append(delta / length)
            lengths.append(length)
        }
        if !isClosed {
            result.append(points[0] + self.normal(directions[0]))
        }
        for index in (isClosed ? 0 : 1) ..< (isClosed ? count : count - 1) {
            let before = (index + count - 1) % count
            self.turn(points[index], directions[before], directions[index], room: min(lengths[before], lengths[index]), isCorner: corners[index], step: step, into: &result)
        }
        if !isClosed {
            result.append(points[count - 1] + self.normal(directions[count - 2]))
        }
    }

    private func cap(_ point: AyuGramPluginPoint, _ direction: AyuGramPluginPoint, step: Double, into result: inout [AyuGramPluginPoint]) {
        let normal = self.normal(direction)
        switch self.cap {
        case .butt:
            break
        case .round:
            self.arc(point, normal, .pi, step, into: &result)
        case .square:
            result.append(point + normal + direction * self.half)
            result.append(point - normal + direction * self.half)
        }
    }

    private func dashed(_ contour: AyuGramPluginContour) -> [AyuGramPluginContour] {
        let intervals = Array(self.dash.prefix(self.dash.count & ~1))
        let total = intervals.reduce(0.0, +)
        guard intervals.count > 1, total > 0.0, intervals.allSatisfy({ $0 >= 0.0 }) else {
            return [contour]
        }
        var points = contour.points
        var corners = contour.corners
        if contour.isClosed {
            points.append(points[0])
            corners.append(true)
        }
        var length = 0.0
        for (one, two) in zip(points, points.dropFirst()) {
            length += ((two - one) * (two - one)).sum().squareRoot()
        }
        guard length / total < 20000.0 else {
            return [contour]
        }
        var rest = self.phase.truncatingRemainder(dividingBy: total)
        if rest < 0.0 {
            rest += total
        }
        var index = 0
        while rest >= intervals[index], index < intervals.count - 1 {
            rest -= intervals[index]
            index += 1
        }
        var left = max(0.0, intervals[index] - rest)
        var result: [AyuGramPluginContour] = []
        var current = AyuGramPluginContour()
        if index % 2 == 0 {
            current.add(points[0], isCorner: true)
        }
        for number in 1 ..< points.count {
            let (one, two) = (points[number - 1], points[number])
            let size = ((two - one) * (two - one)).sum().squareRoot()
            var done = 0.0
            while size - done > left {
                done += left
                let point = one + (two - one) * (done / size)
                if index % 2 == 0 {
                    current.add(point, isCorner: true)
                    result.append(current)
                    current = AyuGramPluginContour()
                }
                index = (index + 1) % intervals.count
                left = intervals[index]
                if index % 2 == 0 {
                    current.add(point, isCorner: true)
                }
            }
            left -= size - done
            if index % 2 == 0 {
                current.add(two, isCorner: corners[number])
            }
        }
        if index % 2 == 0, current.points.count > 1 {
            result.append(current)
        }
        return result
    }

    func outlines(of contours: [AyuGramPluginContour], reach: Double) -> [[AyuGramPluginPoint]] {
        var result: [[AyuGramPluginPoint]] = []
        let step = AyuGramPluginShape.steps(self.half * reach)
        for source in contours {
            for contour in self.dash.isEmpty ? [source] : self.dashed(source) {
                var points: [AyuGramPluginPoint] = []
                var corners: [Bool] = []
                for (point, isCorner) in zip(contour.points, contour.corners) {
                    if let last = points.last, ((point - last) * (point - last)).sum() < 1e-12 {
                        corners[corners.count - 1] = corners[corners.count - 1] || isCorner
                    } else {
                        points.append(point)
                        corners.append(isCorner)
                    }
                }
                if contour.isClosed, points.count > 1, ((points[0] - points[points.count - 1]) * (points[0] - points[points.count - 1])).sum() < 1e-12 {
                    corners[0] = corners[0] || corners[corners.count - 1]
                    points.removeLast()
                    corners.removeLast()
                }
                guard points.count > 1 else {
                    guard let point = points.first else {
                        continue
                    }
                    var outline: [AyuGramPluginPoint] = []
                    if self.cap == .round {
                        let from = AyuGramPluginPoint(self.half, 0.0)
                        outline.append(point + from)
                        self.arc(point, from, 2.0 * .pi, min(step, .pi / 4.0), into: &outline)
                    } else if self.cap == .square {
                        let half = self.half
                        outline = [AyuGramPluginPoint(-half, -half), AyuGramPluginPoint(half, -half), AyuGramPluginPoint(half, half), AyuGramPluginPoint(-half, half)].map { point + $0 }
                    }
                    if !outline.isEmpty {
                        result.append(outline)
                    }
                    continue
                }
                var outline: [AyuGramPluginPoint] = []
                self.side(points, corners, isClosed: contour.isClosed, step: step, into: &outline)
                let (back, turned) = (Array(points.reversed()), Array(corners.reversed()))
                if contour.isClosed {
                    result.append(outline)
                    outline = []
                    self.side(back, turned, isClosed: true, step: step, into: &outline)
                } else {
                    let (one, two) = (points[points.count - 1] - points[points.count - 2], points[0] - points[1])
                    self.cap(points[points.count - 1], one / (one * one).sum().squareRoot(), step: step, into: &outline)
                    self.side(back, turned, isClosed: false, step: step, into: &outline)
                    self.cap(points[0], two / (two * two).sum().squareRoot(), step: step, into: &outline)
                }
                result.append(outline)
            }
        }
        return result
    }
}

struct AyuGramPluginMask {
    var box: AyuGramPluginBounds
    var cover: [UInt8]?

    static let empty = AyuGramPluginMask(box: .empty, cover: nil)

    static func rectangle(_ low: AyuGramPluginPoint, _ high: AyuGramPluginPoint, limit: AyuGramPluginBounds) -> AyuGramPluginMask {
        let box = AyuGramPluginBounds(around: low, high).intersection(limit)
        guard !box.isEmpty else {
            return .empty
        }
        func shares(_ from: Int, _ to: Int, _ low: Double, _ high: Double) -> ([Double], Bool) {
            var isWhole = true
            let values = (from ..< to).map { index -> Double in
                let share = max(0.0, min(high, Double(index + 1)) - max(low, Double(index)))
                isWhole = isWhole && share > 0.998
                return share
            }
            return (values, isWhole)
        }
        let (across, isAcrossWhole) = shares(box.left, box.right, low.x, high.x)
        let (down, isDownWhole) = shares(box.top, box.bottom, low.y, high.y)
        if isAcrossWhole && isDownWhole {
            return AyuGramPluginMask(box: box, cover: nil)
        }
        var cover: [UInt8] = []
        cover.reserveCapacity(box.width * box.height)
        for row in down {
            for column in across {
                cover.append(UInt8(row * column * 255.0 + 0.5))
            }
        }
        return AyuGramPluginMask(box: box, cover: cover)
    }

    func cut(_ box: AyuGramPluginBounds) -> AyuGramPluginMask {
        let common = self.box.intersection(box)
        guard common != self.box, let cover = self.cover else {
            return AyuGramPluginMask(box: common, cover: common.isEmpty ? nil : self.cover)
        }
        guard !common.isEmpty else {
            return .empty
        }
        var result: [UInt8] = []
        result.reserveCapacity(common.width * common.height)
        for y in common.top ..< common.bottom {
            let start = (y - self.box.top) * self.box.width + common.left - self.box.left
            result.append(contentsOf: cover[start ..< start + common.width])
        }
        return AyuGramPluginMask(box: common, cover: result)
    }

    func intersection(_ other: AyuGramPluginMask) -> AyuGramPluginMask {
        let common = self.box.intersection(other.box)
        guard !common.isEmpty else {
            return .empty
        }
        var first = self.cut(common)
        let second = other.cut(common)
        guard let two = second.cover else {
            return first
        }
        guard var one = first.cover else {
            return second
        }
        for index in 0 ..< one.count {
            one[index] = UInt8((Int(one[index]) * Int(two[index]) + 127) / 255)
        }
        first.cover = one
        return first
    }

    func combined(_ other: AyuGramPluginMask, _ rule: String) -> AyuGramPluginMask {
        if rule == "intersect" || rule == "difference" {
            let box = rule == "intersect" ? self.box.intersection(other.box) : self.box
            guard !box.isEmpty else {
                return .empty
            }
            if rule == "difference" && self.box.intersection(other.box).isEmpty {
                return self
            }
            return self.merged(other, box, rule)
        }
        return self.merged(other, self.box.union(other.box), rule)
    }

    private func spread(_ box: AyuGramPluginBounds) -> [UInt8] {
        if box == self.box, let cover = self.cover {
            return cover
        }
        var result = [UInt8](repeating: 0, count: box.width * box.height)
        let common = self.box.intersection(box)
        for y in common.top ..< common.bottom {
            let target = (y - box.top) * box.width - box.left
            let source = (y - self.box.top) * self.box.width - self.box.left
            for x in common.left ..< common.right {
                result[target + x] = self.cover.map { $0[source + x] } ?? 255
            }
        }
        return result
    }

    private func merged(_ other: AyuGramPluginMask, _ box: AyuGramPluginBounds, _ rule: String) -> AyuGramPluginMask {
        guard !box.isEmpty else {
            return .empty
        }
        var one = self.spread(box)
        let two = other.spread(box)
        switch rule {
        case "difference":
            for index in 0 ..< one.count {
                one[index] = min(one[index], 255 - two[index])
            }
        case "intersect":
            for index in 0 ..< one.count {
                one[index] = min(one[index], two[index])
            }
        case "xor":
            for index in 0 ..< one.count {
                one[index] = one[index] > two[index] ? one[index] - two[index] : two[index] - one[index]
            }
        default:
            for index in 0 ..< one.count {
                one[index] = max(one[index], two[index])
            }
        }
        return AyuGramPluginMask(box: box, cover: one)
    }

    func blurred(_ sigma: Double, limit: AyuGramPluginBounds) -> AyuGramPluginMask {
        guard sigma > 0.05, !self.box.isEmpty else {
            return self
        }
        let margin = min(3000, Int((sigma * 3.0).rounded(.up)) + 1)
        let box = self.box.grown(margin).intersection(limit.grown(margin))
        guard !box.isEmpty else {
            return .empty
        }
        let (width, height) = (box.width, box.height)
        var values = self.spread(box).map { Float($0) }
        values = AyuGramPluginMask.swept(values, width: width, height: height, sigma: sigma)
        values = AyuGramPluginMask.swept(values, width: height, height: width, sigma: sigma)
        return AyuGramPluginMask(box: box, cover: values.map { UInt8(max(0.0, min(255.0, $0 + 0.5))) })
    }

    private static func boxes(_ sigma: Double) -> [Int] {
        let square = 12.0 * sigma * sigma
        var lower = Int((square / 3.0 + 1.0).squareRoot())
        lower -= lower % 2 == 0 ? 1 : 0
        let size = Double(lower)
        let count = Int(((square - 3.0 * size * size - 12.0 * size - 9.0) / (-4.0 * size - 4.0)).rounded())
        return (0 ..< 3).map { ($0 < count ? lower - 1 : lower + 1) / 2 }
    }

    private static func swept(_ values: [Float], width: Int, height: Int, sigma: Double) -> [Float] {
        let isShort = sigma < 3.0
        let halves = isShort ? [] : AyuGramPluginMask.boxes(sigma)
        let reach = Int((sigma * 3.0).rounded(.up))
        var weights: [Float] = isShort ? (-reach ... reach).map { Float(exp(-Double($0 * $0) / (2.0 * sigma * sigma))) } : []
        let total = weights.reduce(0.0, +)
        weights = weights.map { $0 / total }
        var result = [Float](repeating: 0.0, count: values.count)
        var line = [Float](repeating: 0.0, count: width)
        var next = [Float](repeating: 0.0, count: width)
        for y in 0 ..< height {
            for x in 0 ..< width {
                line[x] = values[y * width + x]
            }
            if isShort {
                for x in 0 ..< width {
                    var sum: Float = 0.0
                    for index in max(0, x - reach) ... min(width - 1, x + reach) {
                        sum += line[index] * weights[index - x + reach]
                    }
                    next[x] = sum
                }
                swap(&line, &next)
            }
            for half in halves {
                let share = 1.0 / Float(2 * half + 1)
                var sum: Float = 0.0
                for x in 0 ..< min(half, width) {
                    sum += line[x]
                }
                for x in 0 ..< width {
                    if x + half < width {
                        sum += line[x + half]
                    }
                    if x > half {
                        sum -= line[x - half - 1]
                    }
                    next[x] = sum * share
                }
                swap(&line, &next)
            }
            for x in 0 ..< width {
                result[x * height + y] = line[x]
            }
        }
        return result
    }
}

final class AyuGramPluginAccumulator {
    private var cells: [Float] = []

    func mask(_ polygons: [[AyuGramPluginPoint]], isOdd: Bool, limit: AyuGramPluginBounds) -> AyuGramPluginMask {
        var low = AyuGramPluginPoint(repeating: .infinity)
        var high = AyuGramPluginPoint(repeating: -.infinity)
        for polygon in polygons {
            for point in polygon {
                low = pointwiseMin(low, point)
                high = pointwiseMax(high, point)
            }
        }
        guard low.x.isFinite, low.y.isFinite, high.x.isFinite, high.y.isFinite else {
            return .empty
        }
        let box = AyuGramPluginBounds(around: low, high).intersection(limit)
        guard !box.isEmpty else {
            return .empty
        }
        let (width, height) = (box.width, box.height)
        let stride = width + 2
        let size = stride * height
        if self.cells.count < size {
            self.cells = [Float](repeating: 0.0, count: size)
        }
        var cover = [UInt8](repeating: 0, count: width * height)
        let origin = AyuGramPluginPoint(Double(box.left), Double(box.top))
        self.cells.withUnsafeMutableBufferPointer { cells in
            for polygon in polygons where polygon.count > 1 {
                var before = polygon[polygon.count - 1] - origin
                for point in polygon {
                    let here = point - origin
                    if before.y < here.y {
                        AyuGramPluginAccumulator.edge(cells, stride, Double(width), Double(height), before, here, 1.0)
                    } else if before.y > here.y {
                        AyuGramPluginAccumulator.edge(cells, stride, Double(width), Double(height), here, before, -1.0)
                    }
                    before = here
                }
            }
            cover.withUnsafeMutableBufferPointer { cover in
                for y in 0 ..< height {
                    var sum: Float = 0.0
                    let row = y * stride
                    let target = y * width
                    for x in 0 ..< width {
                        sum += cells[row + x]
                        cells[row + x] = 0.0
                        var value = abs(sum)
                        if isOdd {
                            value -= 2.0 * (value * 0.5).rounded(.down)
                            value = value > 1.0 ? 2.0 - value : value
                        }
                        cover[target + x] = UInt8(min(value, 1.0) * 255.0 + 0.5)
                    }
                    cells[row + width] = 0.0
                    cells[row + width + 1] = 0.0
                }
            }
        }
        return AyuGramPluginMask(box: box, cover: cover)
    }

    private static func edge(_ cells: UnsafeMutableBufferPointer<Float>, _ stride: Int, _ width: Double, _ height: Double, _ from: AyuGramPluginPoint, _ to: AyuGramPluginPoint, _ sign: Float) {
        guard to.y > 0.0, from.y < height else {
            return
        }
        let slope = (to.x - from.x) / (to.y - from.y)
        let top = max(0.0, from.y)
        let bottom = min(height, to.y)
        let place: (Double) -> Double = { from.x + ($0 - from.y) * slope }
        var levels = [top, bottom]
        for side in [0.0, width] where slope != 0.0 {
            let level = from.y + (side - from.x) / slope
            if level > top && level < bottom {
                levels.append(level)
            }
        }
        if levels.count > 2 {
            levels.sort()
        }
        for index in 1 ..< levels.count {
            let (one, two) = (levels[index - 1], levels[index])
            guard two - one > 1e-9 else {
                continue
            }
            let middle = place((one + two) / 2.0)
            if middle <= 0.0 {
                AyuGramPluginAccumulator.rows(cells, stride, 0.0, one, 0.0, two, sign)
            } else if middle < width {
                AyuGramPluginAccumulator.rows(cells, stride, max(0.0, min(width, place(one))), one, max(0.0, min(width, place(two))), two, sign)
            }
        }
    }

    private static func rows(_ cells: UnsafeMutableBufferPointer<Float>, _ stride: Int, _ x0: Double, _ y0: Double, _ x1: Double, _ y1: Double, _ sign: Float) {
        let slope = (x1 - x0) / (y1 - y0)
        let (low, high) = x0 < x1 ? (x0, x1) : (x1, x0)
        var x = x0
        var row = Int(y0)
        let last = Int(y1.rounded(.up))
        while row < last {
            let size = min(Double(row + 1), y1) - max(Double(row), y0)
            let next = row + 1 >= last ? x1 : max(low, min(high, x + slope * size))
            let cover = Float(size) * sign
            let (left, right) = x < next ? (x, next) : (next, x)
            let first = left.rounded(.down)
            let end = right.rounded(.up)
            let start = row * stride + Int(first)
            if end <= first + 1.0 {
                let part = Float(0.5 * (left + right) - first)
                cells[start] += cover * (1.0 - part)
                cells[start + 1] += cover * part
            } else {
                let share = 1.0 / (right - left)
                let inside = left - first
                let near = Float(0.5 * share * (1.0 - inside) * (1.0 - inside))
                let rest = right - end + 1.0
                let far = Float(0.5 * share * rest * rest)
                let count = Int(end - first)
                cells[start] += cover * near
                if count == 2 {
                    cells[start + 1] += cover * (1.0 - near - far)
                } else {
                    let second = Float(share * (1.5 - inside))
                    cells[start + 1] += cover * (second - near)
                    for index in 2 ..< count - 1 {
                        cells[start + index] += cover * Float(share)
                    }
                    cells[start + count - 1] += cover * (1.0 - second - Float(Double(count - 3) * share) - far)
                }
                cells[start + count] += cover * far
            }
            x = next
            row += 1
        }
    }
}
