import Foundation

struct AyuGramPluginPixels {
    let width: Int
    let height: Int
    var data: [UInt32]

    init(width: Int, height: Int, data: [UInt32]? = nil) {
        self.width = width
        self.height = height
        self.data = data ?? [UInt32](repeating: 0, count: width * height)
    }

    init(width: Int, height: Int, straight bytes: [UInt8]) {
        let count = min(width * height, bytes.count / 4)
        var data = [UInt32](repeating: 0, count: width * height)
        bytes.withUnsafeBufferPointer { bytes in
            for index in 0 ..< count {
                let at = index * 4
                let alpha = UInt32(bytes[at + 3])
                let color = UInt32(bytes[at]) | UInt32(bytes[at + 1]) << 8 | UInt32(bytes[at + 2]) << 16
                data[index] = alpha == 255 ? color | 0xff000000 : AyuGramPluginTint.scaled(color, alpha) | alpha << 24
            }
        }
        self.init(width: width, height: height, data: data)
    }

    func straight() -> [UInt8] {
        var result = [UInt8](repeating: 0, count: self.data.count * 4)
        result.withUnsafeMutableBufferPointer { result in
            for (index, color) in self.data.enumerated() {
                let alpha = color >> 24
                guard alpha != 0 else {
                    continue
                }
                let at = index * 4
                for (side, shift) in [UInt32(0), 8, 16].enumerated() {
                    let value = color >> shift & 255
                    result[at + side] = UInt8(alpha == 255 ? value : min(255, (value * 255 + alpha / 2) / alpha))
                }
                result[at + 3] = UInt8(alpha)
            }
        }
        return result
    }
}

enum AyuGramPluginTint {
    @inline(__always)
    static func scaled(_ color: UInt32, _ share: UInt32) -> UInt32 {
        let near = (color & 0x00ff00ff) &* share &+ 0x00800080
        let far = (color >> 8 & 0x00ff00ff) &* share &+ 0x00800080
        return (near &+ (near >> 8 & 0x00ff00ff)) >> 8 & 0x00ff00ff | (far &+ (far >> 8 & 0x00ff00ff)) & 0xff00ff00
    }

    @inline(__always)
    static func between(_ one: UInt32, _ two: UInt32, _ share: UInt32) -> UInt32 {
        let rest = 256 - share
        let near = ((one & 0x00ff00ff) &* rest &+ (two & 0x00ff00ff) &* share) >> 8 & 0x00ff00ff
        let far = ((one >> 8 & 0x00ff00ff) &* rest &+ (two >> 8 & 0x00ff00ff) &* share) & 0xff00ff00
        return near | far
    }

    @inline(__always)
    static func added(_ one: UInt32, _ two: UInt32) -> UInt32 {
        var result: UInt32 = 0
        for shift in [UInt32(0), 8, 16, 24] {
            result |= min(255, (one >> shift & 255) + (two >> shift & 255)) << shift
        }
        return result
    }

    static func premultiplied(_ argb: UInt32) -> UInt32 {
        let alpha = argb >> 24
        return AyuGramPluginTint.scaled(argb >> 16 & 255 | argb & 0xff00 | (argb & 255) << 16, alpha) | alpha << 24
    }

    @inline(__always)
    static func floats(_ color: UInt32) -> SIMD4<Float> {
        return SIMD4<Float>(Float(color & 255), Float(color >> 8 & 255), Float(color >> 16 & 255), Float(color >> 24)) / 255.0
    }

    @inline(__always)
    static func packed(_ color: SIMD4<Float>) -> UInt32 {
        let limited = pointwiseMax(SIMD4<Float>(repeating: 0.0), pointwiseMin(SIMD4<Float>(repeating: 1.0), color)) * 255.0 + 0.5
        return UInt32(limited.x) | UInt32(limited.y) << 8 | UInt32(limited.z) << 16 | UInt32(limited.w) << 24
    }
}

enum AyuGramPluginBlend: String {
    case clear = "CLEAR"
    case source = "SRC"
    case target = "DST"
    case over = "SRC_OVER"
    case under = "DST_OVER"
    case sourceIn = "SRC_IN"
    case targetIn = "DST_IN"
    case sourceOut = "SRC_OUT"
    case targetOut = "DST_OUT"
    case sourceTop = "SRC_ATOP"
    case targetTop = "DST_ATOP"
    case xor = "XOR"
    case plus = "PLUS"
    case modulate = "MODULATE"
    case screen = "SCREEN"
    case overlay = "OVERLAY"
    case darken = "DARKEN"
    case lighten = "LIGHTEN"
    case dodge = "COLOR_DODGE"
    case burn = "COLOR_BURN"
    case hardLight = "HARD_LIGHT"
    case softLight = "SOFT_LIGHT"
    case difference = "DIFFERENCE"
    case exclusion = "EXCLUSION"
    case multiply = "MULTIPLY"
    case hue = "HUE"
    case saturation = "SATURATION"
    case color = "COLOR"
    case luminosity = "LUMINOSITY"

    init(_ value: Any?) {
        self = (value as? String).flatMap { AyuGramPluginBlend(rawValue: $0) } ?? .over
    }

    @inline(__always)
    func mixed(_ source: UInt32, _ target: UInt32) -> UInt32 {
        let one = source >> 24
        let two = target >> 24
        switch self {
        case .over:
            return source &+ AyuGramPluginTint.scaled(target, 255 - one)
        case .clear:
            return 0
        case .source:
            return source
        case .target:
            return target
        case .under:
            return target &+ AyuGramPluginTint.scaled(source, 255 - two)
        case .sourceIn:
            return AyuGramPluginTint.scaled(source, two)
        case .targetIn:
            return AyuGramPluginTint.scaled(target, one)
        case .sourceOut:
            return AyuGramPluginTint.scaled(source, 255 - two)
        case .targetOut:
            return AyuGramPluginTint.scaled(target, 255 - one)
        case .sourceTop:
            return AyuGramPluginTint.added(AyuGramPluginTint.scaled(source, two), AyuGramPluginTint.scaled(target, 255 - one))
        case .targetTop:
            return AyuGramPluginTint.added(AyuGramPluginTint.scaled(source, 255 - two), AyuGramPluginTint.scaled(target, one))
        case .xor:
            return AyuGramPluginTint.added(AyuGramPluginTint.scaled(source, 255 - two), AyuGramPluginTint.scaled(target, 255 - one))
        case .plus:
            return AyuGramPluginTint.added(source, target)
        case .modulate:
            return AyuGramPluginTint.packed(AyuGramPluginTint.floats(source) * AyuGramPluginTint.floats(target))
        default:
            return AyuGramPluginTint.packed(self.blended(AyuGramPluginTint.floats(source), AyuGramPluginTint.floats(target)))
        }
    }

    private static func light(_ color: SIMD4<Float>) -> Float {
        return color.x * 0.3 + color.y * 0.59 + color.z * 0.11
    }

    private static func depth(_ color: SIMD4<Float>) -> Float {
        return max(color.x, color.y, color.z) - min(color.x, color.y, color.z)
    }

    private static func saturated(_ color: SIMD4<Float>, _ value: Float) -> SIMD4<Float> {
        let low = min(color.x, color.y, color.z)
        let size = max(color.x, color.y, color.z) - low
        return size > 0.0 ? (color - low) * (value / size) : SIMD4<Float>(repeating: 0.0)
    }

    private static func lit(_ color: SIMD4<Float>, _ value: Float, _ alpha: Float) -> SIMD4<Float> {
        var result = color + (value - AyuGramPluginBlend.light(color))
        let light = AyuGramPluginBlend.light(result)
        let low = min(result.x, result.y, result.z)
        let high = max(result.x, result.y, result.z)
        if low < 0.0, light != low {
            result = light + (result - light) * (light / (light - low))
        }
        if high > alpha, high != light {
            result = light + (result - light) * ((alpha - light) / (high - light))
        }
        return result
    }

    private func blended(_ source: SIMD4<Float>, _ target: SIMD4<Float>) -> SIMD4<Float> {
        let (sa, da) = (source.w, target.w)
        let alpha = sa + da - sa * da
        let rest = source * (1.0 - da) + target * (1.0 - sa)
        var result = SIMD4<Float>(repeating: 0.0)
        switch self {
        case .hue:
            result = rest + AyuGramPluginBlend.lit(AyuGramPluginBlend.saturated(source * sa, AyuGramPluginBlend.depth(target) * sa), AyuGramPluginBlend.light(target) * sa, sa * da)
        case .saturation:
            result = rest + AyuGramPluginBlend.lit(AyuGramPluginBlend.saturated(target * sa, AyuGramPluginBlend.depth(source) * da), AyuGramPluginBlend.light(target) * sa, sa * da)
        case .color:
            result = rest + AyuGramPluginBlend.lit(source * da, AyuGramPluginBlend.light(target) * sa, sa * da)
        case .luminosity:
            result = rest + AyuGramPluginBlend.lit(target * sa, AyuGramPluginBlend.light(source) * da, sa * da)
        default:
            for side in 0 ..< 3 {
                result[side] = self.channel(source[side], target[side], sa, da, rest[side])
            }
        }
        result.w = alpha
        return result
    }

    private func channel(_ s: Float, _ d: Float, _ sa: Float, _ da: Float, _ rest: Float) -> Float {
        switch self {
        case .screen:
            return s + d - s * d
        case .multiply:
            return rest + s * d
        case .darken:
            return s + d - max(s * da, d * sa)
        case .lighten:
            return s + d - min(s * da, d * sa)
        case .difference:
            return s + d - 2.0 * min(s * da, d * sa)
        case .exclusion:
            return s + d - 2.0 * s * d
        case .hardLight:
            return rest + (2.0 * s <= sa ? 2.0 * s * d : sa * da - 2.0 * (da - d) * (sa - s))
        case .overlay:
            return rest + (2.0 * d <= da ? 2.0 * s * d : sa * da - 2.0 * (da - d) * (sa - s))
        case .dodge:
            if d <= 0.0 {
                return s * (1.0 - da)
            }
            return s >= sa ? s + d * (1.0 - sa) : sa * min(da, d * sa / (sa - s)) + rest
        case .burn:
            if d >= da {
                return d + s * (1.0 - da)
            }
            return s <= 0.0 ? d * (1.0 - sa) : sa * (da - min(da, (da - d) * sa / s)) + rest
        case .softLight:
            let m = da > 0.0 ? d / da : 0.0
            if 2.0 * s <= sa {
                return rest + d * (sa + (2.0 * s - sa) * (1.0 - m))
            }
            let lifted = 4.0 * d <= da ? (16.0 * m * m + 4.0 * m) * (m - 1.0) + 7.0 * m : m.squareRoot() - m
            return rest + d * sa + da * (2.0 * s - sa) * lifted
        default:
            return s
        }
    }

    func apply(_ target: UnsafeMutablePointer<UInt32>, _ source: UnsafePointer<UInt32>, _ cover: UnsafePointer<UInt8>?, _ count: Int) {
        if self == .over {
            for index in 0 ..< count {
                var color = source[index]
                if let cover {
                    let share = UInt32(cover[index])
                    if share == 0 {
                        continue
                    }
                    if share != 255 {
                        color = AyuGramPluginTint.scaled(color, share)
                    }
                }
                let alpha = color >> 24
                if alpha == 255 {
                    target[index] = color
                } else if color != 0 {
                    target[index] = color &+ AyuGramPluginTint.scaled(target[index], 255 - alpha)
                }
            }
            return
        }
        for index in 0 ..< count {
            let share = cover.map { UInt32($0[index]) } ?? 255
            guard share != 0 else {
                continue
            }
            let color = self.mixed(source[index], target[index])
            target[index] = share == 255 ? color : AyuGramPluginTint.scaled(color, share) &+ AyuGramPluginTint.scaled(target[index], 255 - share)
        }
    }
}

class AyuGramPluginShading {
    func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
    }
}

final class AyuGramPluginSolid: AyuGramPluginShading {
    private let color: UInt32

    init(_ color: UInt32) {
        self.color = color
    }

    override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
        row.update(repeating: self.color, count: count)
    }
}

enum AyuGramPluginTile: String {
    case clamp = "CLAMP"
    case `repeat` = "REPEAT"
    case mirror = "MIRROR"
    case decal = "DECAL"

    init(_ value: Any?) {
        self = (value as? String).flatMap { AyuGramPluginTile(rawValue: $0) } ?? .clamp
    }

    @inline(__always)
    func place(_ value: Double) -> Double? {
        switch self {
        case .clamp:
            return value > 0.0 ? min(value, 1.0) : 0.0
        case .repeat:
            return value.isFinite ? value - value.rounded(.down) : 0.0
        case .mirror:
            guard value.isFinite else {
                return 0.0
            }
            let turned = value - 2.0 * (value * 0.5).rounded(.down)
            return turned > 1.0 ? 2.0 - turned : turned
        case .decal:
            return value >= 0.0 && value <= 1.0 ? value : nil
        }
    }

    @inline(__always)
    func cell(_ value: Int, _ size: Int) -> Int? {
        switch self {
        case .clamp:
            return max(0, min(size - 1, value))
        case .repeat:
            let rest = value % size
            return rest < 0 ? rest + size : rest
        case .mirror:
            var rest = value % (2 * size)
            rest += rest < 0 ? 2 * size : 0
            return rest < size ? rest : 2 * size - 1 - rest
        case .decal:
            return value >= 0 && value < size ? value : nil
        }
    }
}

final class AyuGramPluginGradient: AyuGramPluginShading {
    private enum Kind {
        case linear
        case radial
        case circles
        case sweep
    }

    private static let size = 1024
    private let kind: Kind
    private let points: [Double]
    private let back: AyuGramPluginMatrix
    private let tile: AyuGramPluginTile
    private var table: [UInt32]

    init?(_ value: [String: Any], matrix: AyuGramPluginMatrix) {
        let points = AyuGramPluginPaint.numbers(value["p"])
        let colors = AyuGramPluginPaint.numbers(value["c"]).map { AyuGramPluginTint.floats(AyuGramPluginTint.premultiplied(UInt32(truncatingIfNeeded: Int64($0)))) }
        var offsets = AyuGramPluginPaint.numbers(value["o"])
        guard let back = matrix.inverted, colors.count > 1 else {
            return nil
        }
        switch value["k"] as? String ?? "" {
        case "linear" where points.count >= 4:
            self.kind = .linear
        case "radial" where points.count >= 6:
            self.kind = .circles
        case "radial" where points.count >= 3:
            self.kind = .radial
        case "sweep" where points.count >= 2:
            self.kind = .sweep
        default:
            return nil
        }
        if offsets.count != colors.count {
            offsets = colors.indices.map { Double($0) / Double(colors.count - 1) }
        }
        self.points = points
        self.back = back
        self.tile = AyuGramPluginTile(value["t"])
        self.table = []
        self.table.reserveCapacity(AyuGramPluginGradient.size)
        var index = 1
        for step in 0 ..< AyuGramPluginGradient.size {
            let share = Double(step) / Double(AyuGramPluginGradient.size - 1)
            while index < offsets.count - 1, share > offsets[index] {
                index += 1
            }
            if share <= offsets[0] {
                self.table.append(AyuGramPluginTint.packed(colors[0]))
            } else if share >= offsets[offsets.count - 1] {
                self.table.append(AyuGramPluginTint.packed(colors[colors.count - 1]))
            } else {
                let room = offsets[index] - offsets[index - 1]
                let part = Float(room > 0.0 ? (share - offsets[index - 1]) / room : 1.0)
                self.table.append(AyuGramPluginTint.packed(colors[index - 1] + (colors[index] - colors[index - 1]) * part))
            }
        }
    }

    private func share(_ point: AyuGramPluginPoint) -> Double? {
        let places = self.points
        switch self.kind {
        case .linear:
            let size = AyuGramPluginPoint(places[2] - places[0], places[3] - places[1])
            let length = (size * size).sum()
            return length > 0.0 ? ((point.x - places[0]) * size.x + (point.y - places[1]) * size.y) / length : 1.0
        case .radial:
            let delta = AyuGramPluginPoint(point.x - places[0], point.y - places[1])
            return (delta * delta).sum().squareRoot() / places[2]
        case .sweep:
            let angle = atan2(point.y - places[1], point.x - places[0]) / (2.0 * .pi)
            return angle < 0.0 ? angle + 1.0 : angle
        case .circles:
            let from = AyuGramPluginPoint(places[0], places[1])
            let way = AyuGramPluginPoint(places[3], places[4]) - from
            let growth = places[5] - places[2]
            let delta = point - from
            let a = (way * way).sum() - growth * growth
            let b = (delta * way).sum() + places[2] * growth
            let c = (delta * delta).sum() - places[2] * places[2]
            if abs(a) < 1e-9 {
                guard abs(b) > 1e-12 else {
                    return nil
                }
                let found = c / (2.0 * b)
                return places[2] + found * growth >= 0.0 ? found : nil
            }
            let rest = b * b - a * c
            guard rest >= 0.0 else {
                return nil
            }
            let root = rest.squareRoot()
            let found = [(b + root) / a, (b - root) / a].filter { places[2] + $0 * growth >= 0.0 }
            return found.max()
        }
    }

    override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
        let start = self.back.map(AyuGramPluginPoint(Double(x) + 0.5, Double(y) + 0.5))
        let step = AyuGramPluginPoint(self.back.a, self.back.b)
        let last = Double(AyuGramPluginGradient.size - 1)
        self.table.withUnsafeBufferPointer { table in
            if self.kind == .linear {
                let from = self.share(start) ?? 0.0
                let change = (self.share(start + step) ?? 0.0) - from
                for index in 0 ..< count {
                    row[index] = self.tile.place(from + change * Double(index)).map { table[Int($0 * last + 0.5)] } ?? 0
                }
                return
            }
            for index in 0 ..< count {
                row[index] = self.share(start + step * Double(index)).flatMap { self.tile.place($0) }.map { table[Int($0 * last + 0.5)] } ?? 0
            }
        }
    }
}

final class AyuGramPluginPattern: AyuGramPluginShading {
    private let pixels: AyuGramPluginPixels
    private let back: AyuGramPluginMatrix
    private let across: AyuGramPluginTile
    private let down: AyuGramPluginTile
    private let window: AyuGramPluginBounds
    private let isNearest: Bool

    init?(_ pixels: AyuGramPluginPixels, matrix: AyuGramPluginMatrix, across: AyuGramPluginTile = .clamp, down: AyuGramPluginTile = .clamp, window: AyuGramPluginBounds? = nil, isNearest: Bool) {
        guard pixels.width > 0, pixels.height > 0, let back = matrix.inverted else {
            return nil
        }
        let whole = AyuGramPluginBounds(left: 0, top: 0, right: pixels.width, bottom: pixels.height)
        let window = (window ?? whole).intersection(whole)
        guard !window.isEmpty else {
            return nil
        }
        let density = min((back.a * back.a + back.b * back.b).squareRoot(), (back.c * back.c + back.d * back.d).squareRoot())
        if !isNearest, density >= 2.0 {
            var small = pixels
            var ratio = AyuGramPluginPoint(1.0, 1.0)
            var rest = density
            while rest >= 2.0, small.width > 1, small.height > 1 {
                let next = AyuGramPluginPattern.halved(small)
                ratio *= AyuGramPluginPoint(Double(next.width) / Double(small.width), Double(next.height) / Double(small.height))
                small = next
                rest /= 2.0
            }
            self.pixels = small
            self.back = AyuGramPluginMatrix(a: ratio.x, d: ratio.y).times(back)
            self.window = AyuGramPluginBounds(
                left: min(small.width - 1, Int(Double(window.left) * ratio.x)),
                top: min(small.height - 1, Int(Double(window.top) * ratio.y)),
                right: max(1, min(small.width, Int((Double(window.right) * ratio.x).rounded(.up)))),
                bottom: max(1, min(small.height, Int((Double(window.bottom) * ratio.y).rounded(.up))))
            )
        } else {
            self.pixels = pixels
            self.back = back
            self.window = window
        }
        self.across = across
        self.down = down
        self.isNearest = isNearest || (back.a == 1.0 && back.b == 0.0 && back.c == 0.0 && back.d == 1.0 && abs(back.x - back.x.rounded()) < 1e-6 && abs(back.y - back.y.rounded()) < 1e-6)
    }

    private static func halved(_ source: AyuGramPluginPixels) -> AyuGramPluginPixels {
        var result = AyuGramPluginPixels(width: (source.width + 1) / 2, height: (source.height + 1) / 2)
        source.data.withUnsafeBufferPointer { data in
            for y in 0 ..< result.height {
                let first = y * 2 * source.width
                let second = min(y * 2 + 1, source.height - 1) * source.width
                for x in 0 ..< result.width {
                    let left = x * 2
                    let right = min(left + 1, source.width - 1)
                    let colors = [data[first + left], data[first + right], data[second + left], data[second + right]]
                    var near: UInt32 = 0x00020002
                    var far: UInt32 = 0x00020002
                    for color in colors {
                        near += color & 0x00ff00ff
                        far += color >> 8 & 0x00ff00ff
                    }
                    result.data[y * result.width + x] = near >> 2 & 0x00ff00ff | (far >> 2 & 0x00ff00ff) << 8
                }
            }
        }
        return result
    }

    @inline(__always)
    private func color(_ data: UnsafeBufferPointer<UInt32>, _ x: Int, _ y: Int) -> UInt32 {
        guard let x = self.across.cell(x - self.window.left, self.window.width), let y = self.down.cell(y - self.window.top, self.window.height) else {
            return 0
        }
        return data[(y + self.window.top) * self.pixels.width + x + self.window.left]
    }

    override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
        let start = self.back.map(AyuGramPluginPoint(Double(x) + 0.5, Double(y) + 0.5))
        self.pixels.data.withUnsafeBufferPointer { data in
            if self.across == .clamp, self.down == .clamp {
                self.stretch(data, row, start, count)
                return
            }
            for index in 0 ..< count {
                let u = max(-1e8, min(1e8, start.x + self.back.a * Double(index)))
                let v = max(-1e8, min(1e8, start.y + self.back.b * Double(index)))
                if self.isNearest {
                    row[index] = self.color(data, Int((u + 1e-6).rounded(.down)), Int((v + 1e-6).rounded(.down)))
                    continue
                }
                let left = (u - 0.5).rounded(.down)
                let top = (v - 0.5).rounded(.down)
                let (partX, partY) = (UInt32((u - 0.5 - left) * 256.0), UInt32((v - 0.5 - top) * 256.0))
                let (column, line) = (Int(left), Int(top))
                let upper = AyuGramPluginTint.between(self.color(data, column, line), self.color(data, column + 1, line), partX)
                let lower = AyuGramPluginTint.between(self.color(data, column, line + 1), self.color(data, column + 1, line + 1), partX)
                row[index] = AyuGramPluginTint.between(upper, lower, partY)
            }
        }
    }
}

extension AyuGramPluginPattern {
    private func stretch(_ data: UnsafeBufferPointer<UInt32>, _ row: UnsafeMutablePointer<UInt32>, _ start: AyuGramPluginPoint, _ count: Int) {
        let shift = self.isNearest ? 1e-6 : -0.5
        let (stepX, stepY) = (self.back.a, self.back.b)
        let (left, right) = (self.window.left, self.window.right - 1)
        let (top, bottom) = (self.window.top, self.window.bottom - 1)
        let stride = self.pixels.width
        let (lowX, highX) = (Double(left) - 1.0, Double(right) + 1.0)
        let (lowY, highY) = (Double(top) - 1.0, Double(bottom) + 1.0)
        for index in 0 ..< count {
            let u = max(lowX, min(highX, start.x + stepX * Double(index) + shift))
            let v = max(lowY, min(highY, start.y + stepY * Double(index) + shift))
            let column = Int(u + 2.0) - 2
            let line = Int(v + 2.0) - 2
            let near = max(left, min(right, column))
            let upper = max(top, min(bottom, line)) * stride
            if self.isNearest {
                row[index] = data[upper + near]
                continue
            }
            let far = max(left, min(right, column + 1))
            let lower = max(top, min(bottom, line + 1)) * stride
            let partX = UInt32((u - Double(column)) * 256.0)
            let partY = UInt32((v - Double(line)) * 256.0)
            let one = AyuGramPluginTint.between(data[upper + near], data[upper + far], partX)
            let two = AyuGramPluginTint.between(data[lower + near], data[lower + far], partX)
            row[index] = AyuGramPluginTint.between(one, two, partY)
        }
    }
}

final class AyuGramPluginMixture: AyuGramPluginShading {
    private let first: AyuGramPluginShading
    private let second: AyuGramPluginShading
    private let mode: AyuGramPluginBlend
    private var line: [UInt32] = []

    init(_ first: AyuGramPluginShading, _ second: AyuGramPluginShading, _ mode: AyuGramPluginBlend) {
        self.first = first
        self.second = second
        self.mode = mode
    }

    override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
        if self.line.count < count {
            self.line = [UInt32](repeating: 0, count: count)
        }
        self.first.fill(row, x, y, count)
        self.line.withUnsafeMutableBufferPointer { line in
            guard let base = line.baseAddress else {
                return
            }
            self.second.fill(base, x, y, count)
            self.mode.apply(row, base, nil, count)
        }
    }
}

final class AyuGramPluginFiltered: AyuGramPluginShading {
    private let base: AyuGramPluginShading
    private let color: UInt32
    private let mode: AyuGramPluginBlend?
    private let columns: [SIMD4<Float>]
    private let alpha: UInt32

    init(_ base: AyuGramPluginShading, filter: [String: Any]?, alpha: Double) {
        self.base = base
        let m = AyuGramPluginPaint.numbers(filter?["m"]).map { Float($0) }
        self.columns = m.count < 20 ? [] : (0 ..< 5).map { side -> SIMD4<Float> in
            let column = SIMD4<Float>(m[side], m[side + 5], m[side + 10], m[side + 15])
            return side == 4 ? column / 255.0 : column
        }
        self.color = AyuGramPluginPaint.color(filter?["c"]).map { AyuGramPluginTint.premultiplied($0) } ?? 0
        self.mode = filter?["c"] == nil ? nil : AyuGramPluginBlend(filter?["b"])
        self.alpha = UInt32(max(0.0, min(1.0, alpha)) * 255.0 + 0.5)
    }

    override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
        self.base.fill(row, x, y, count)
        if let mode = self.mode {
            for index in 0 ..< count {
                row[index] = mode.mixed(self.color, row[index])
            }
        }
        if self.columns.count == 5 {
            let columns = self.columns
            for index in 0 ..< count {
                var color = AyuGramPluginTint.floats(row[index])
                let alpha = color.w
                if alpha > 0.0 {
                    color /= alpha
                }
                var result = columns[0] * color.x + columns[1] * color.y
                result += columns[2] * color.z + columns[3] * alpha
                result += columns[4]
                result = pointwiseMax(SIMD4<Float>(repeating: 0.0), pointwiseMin(SIMD4<Float>(repeating: 1.0), result))
                let opacity = result.w
                result *= opacity
                result.w = opacity
                row[index] = AyuGramPluginTint.packed(result)
            }
        }
        if self.alpha != 255 {
            for index in 0 ..< count {
                row[index] = AyuGramPluginTint.scaled(row[index], self.alpha)
            }
        }
    }
}

struct AyuGramPluginPaint {
    static func number(_ value: Any?) -> Double? {
        guard let number = (value as? NSNumber)?.doubleValue ?? (value as? Double) ?? (value as? Int).map({ Double($0) }), number.isFinite else {
            return nil
        }
        return max(-1e12, min(1e12, number))
    }

    static func numbers(_ value: Any?) -> [Double] {
        return (value as? [Any] ?? []).map { AyuGramPluginPaint.number($0) ?? 0.0 }
    }

    static func color(_ value: Any?) -> UInt32? {
        return AyuGramPluginPaint.number(value).map { UInt32(truncatingIfNeeded: Int64($0)) }
    }

    let values: [String: Any]

    init(_ value: Any?) {
        self.values = value as? [String: Any] ?? [:]
    }

    func number(_ name: String) -> Double? {
        return AyuGramPluginPaint.number(self.values[name])
    }

    var color: UInt32 {
        return AyuGramPluginPaint.color(self.values["c"]) ?? 0xff000000
    }

    var style: Int {
        return Int(self.number("s") ?? 0.0)
    }

    var mode: AyuGramPluginBlend {
        return AyuGramPluginBlend(self.values["b"])
    }

    var marks: Int {
        return Int(self.number("d") ?? 0.0)
    }

    func pen(_ width: Double) -> AyuGramPluginPen {
        var pen = AyuGramPluginPen(half: width / 2.0)
        switch self.values["k"] as? String ?? "" {
        case "round":
            pen.cap = .round
        case "square":
            pen.cap = .square
        default:
            break
        }
        switch self.values["j"] as? String ?? "" {
        case "round":
            pen.join = .round
        case "bevel":
            pen.join = .bevel
        default:
            break
        }
        pen.limit = max(1.0, self.number("m") ?? 4.0)
        if let dash = self.values["e"] as? [Any], dash.count >= 2 {
            pen.dash = AyuGramPluginPaint.numbers(dash[0])
            pen.phase = AyuGramPluginPaint.number(dash[1]) ?? 0.0
        }
        return pen
    }
}

struct AyuGramPluginPaintText {
    struct Picture {
        let pixels: AyuGramPluginPixels
        let low: AyuGramPluginPoint
        let high: AyuGramPluginPoint
    }

    let width: Double
    let shape: AyuGramPluginShape
    let pictures: [Picture]
}

protocol AyuGramPluginPaintSource: AnyObject {
    func paintImage(_ identifier: Int) -> AyuGramPluginPixels?
    func paintText(_ text: String, font: Int, spacing: Double, reach: Double) -> AyuGramPluginPaintText?
    func paintIcon(_ name: String, width: Int, height: Int) -> AyuGramPluginPixels?
}

final class AyuGramPluginPainter {
    private final class Surface {
        let box: AyuGramPluginBounds
        let data: UnsafeMutablePointer<UInt32>
        private let isOwner: Bool

        init(box: AyuGramPluginBounds) {
            self.box = box
            self.data = UnsafeMutablePointer<UInt32>.allocate(capacity: max(1, box.width * box.height))
            self.data.initialize(repeating: 0, count: max(1, box.width * box.height))
            self.isOwner = true
        }

        init(box: AyuGramPluginBounds, data: UnsafeMutablePointer<UInt32>) {
            self.box = box
            self.data = data
            self.isOwner = false
        }

        deinit {
            if self.isOwner {
                self.data.deallocate()
            }
        }
    }

    private final class Sheet: AyuGramPluginShading {
        private let surface: Surface

        init(_ surface: Surface) {
            self.surface = surface
        }

        override func fill(_ row: UnsafeMutablePointer<UInt32>, _ x: Int, _ y: Int, _ count: Int) {
            row.update(from: self.surface.data + (y - self.surface.box.top) * self.surface.box.width + x - self.surface.box.left, count: count)
        }
    }

    private struct Level {
        let matrix: AyuGramPluginMatrix
        let clip: AyuGramPluginMask
        let parent: Surface?
        let paint: AyuGramPluginPaint?
    }

    private static let limit = 100_000_000

    private var surface: Surface
    private var matrix: AyuGramPluginMatrix
    private var clip: AyuGramPluginMask
    private var levels: [Level] = []
    private var layered = 0
    private var row: [UInt32]
    private let base: AyuGramPluginMatrix
    private let source: AyuGramPluginPaintSource?
    private let accumulator = AyuGramPluginAccumulator()

    private init(surface: Surface, matrix: AyuGramPluginMatrix, source: AyuGramPluginPaintSource?) {
        self.surface = surface
        self.matrix = matrix
        self.base = matrix
        self.clip = AyuGramPluginMask(box: surface.box, cover: nil)
        self.row = [UInt32](repeating: 0, count: max(1, surface.box.width))
        self.source = source
    }

    static func draw(_ commands: [Any], on pixels: inout AyuGramPluginPixels, matrix: AyuGramPluginMatrix = .identity, source: AyuGramPluginPaintSource?) {
        let box = AyuGramPluginBounds(left: 0, top: 0, right: pixels.width, bottom: pixels.height)
        guard !box.isEmpty, pixels.data.count >= box.width * box.height else {
            return
        }
        pixels.data.withUnsafeMutableBufferPointer { buffer in
            guard let data = buffer.baseAddress else {
                return
            }
            AyuGramPluginPainter(surface: Surface(box: box, data: data), matrix: matrix, source: source).run(commands)
        }
    }

    static func references(_ commands: [Any]) -> [Int] {
        var result: [Int] = []
        func shader(_ value: Any?) {
            guard let value = value as? [String: Any] else {
                return
            }
            if let identifier = AyuGramPluginPaint.number(value["i"]) {
                result.append(Int(identifier))
            }
            shader(value["a"])
            shader(value["z"])
        }
        for command in commands {
            guard let command = command as? [Any], let name = command.first as? String else {
                continue
            }
            if name == "I", command.count > 1, let identifier = AyuGramPluginPaint.number(command[1]) {
                result.append(Int(identifier))
            } else if let paint = command.last as? [String: Any], let value = paint["g"] {
                shader(value)
            }
        }
        return result
    }

    static func shape(_ value: Any?) -> AyuGramPluginShape {
        var shape = AyuGramPluginShape()
        guard let list = value as? [Any] else {
            return shape
        }
        if list.first as? String == "B", list.count >= 6 {
            AyuGramPluginPainter.join(list, into: &shape)
            return shape
        }
        var index = 0
        var numbers: [Double] = []
        while index < list.count {
            if let nested = list[index] as? [Any] {
                if nested.first as? String == "B", nested.count >= 6 {
                    AyuGramPluginPainter.join(nested, into: &shape)
                }
                index += 1
                continue
            }
            guard let name = list[index] as? String else {
                index += 1
                continue
            }
            index += 1
            numbers.removeAll(keepingCapacity: true)
            while index < list.count, let number = AyuGramPluginPaint.number(list[index]) {
                numbers.append(number.isFinite ? max(-1e7, min(1e7, number)) : 0.0)
                index += 1
            }
            let point: (Int) -> AyuGramPluginPoint = { AyuGramPluginPoint(numbers[$0 * 2], numbers[$0 * 2 + 1]) }
            switch name {
            case "M" where numbers.count >= 2:
                shape.items.append(.move(point(0)))
            case "L" where numbers.count >= 2:
                shape.items.append(.line(point(0)))
            case "Q" where numbers.count >= 4:
                shape.items.append(.quad(point(0), point(1)))
            case "C" where numbers.count >= 6:
                shape.items.append(.cubic(point(0), point(1), point(2)))
            case "Z":
                shape.items.append(.close)
            case "R" where numbers.count >= 4:
                shape.items.append(.rect(point(0), point(1)))
            case "O" where numbers.count >= 4:
                shape.items.append(.oval(point(0), point(1)))
            case "U" where numbers.count >= 6:
                shape.items.append(.rounded(point(0), point(1), point(2)))
            default:
                break
            }
        }
        return shape
    }

    private static func flag(_ value: Any?) -> Bool {
        return (value as? NSNumber)?.boolValue ?? value as? Bool ?? false
    }

    private static func join(_ list: [Any], into shape: inout AyuGramPluginShape) {
        shape.parts.append(AyuGramPluginShape.Part(
            rule: list[1] as? String ?? "",
            first: AyuGramPluginPainter.shape(list[2]),
            isFirstOdd: AyuGramPluginPainter.flag(list[3]),
            second: AyuGramPluginPainter.shape(list[4]),
            isSecondOdd: AyuGramPluginPainter.flag(list[5])
        ))
    }

    private func run(_ commands: [Any]) {
        for command in commands {
            guard let command = command as? [Any], let name = command.first as? String else {
                continue
            }
            let value: (Int) -> Any? = { $0 < command.count ? command[$0] : nil }
            switch name {
            case "S":
                self.levels.append(Level(matrix: self.matrix, clip: self.clip, parent: nil, paint: nil))
            case "R":
                self.restore()
            case "L":
                self.layer(value(1), AyuGramPluginPaint(value(2)))
            case "M", "A":
                if let change = AyuGramPluginMatrix(command.dropFirst().map { AyuGramPluginPaint.number($0) ?? 0.0 }) {
                    self.matrix = (name == "A" ? self.base : self.matrix).times(change)
                }
            case "K":
                self.cut(AyuGramPluginPainter.shape(value(1)), isOdd: AyuGramPluginPainter.flag(value(2)), isOutside: AyuGramPluginPainter.flag(value(3)))
            case "F":
                let paint = AyuGramPluginPaint(value(1))
                self.fill(self.clip, self.shading(paint, self.matrix), paint.mode)
            case "P":
                self.shape(AyuGramPluginPainter.shape(value(1)), isOdd: AyuGramPluginPainter.flag(value(2)), AyuGramPluginPaint(value(3)), self.matrix)
            case "T":
                self.text(value(1) as? String ?? "", AyuGramPluginPoint(AyuGramPluginPaint.number(value(2)) ?? 0.0, AyuGramPluginPaint.number(value(3)) ?? 0.0), AyuGramPluginPaint(value(4)))
            case "I":
                self.image(Int(AyuGramPluginPaint.number(value(1)) ?? 0.0), AyuGramPluginPaint.numbers(value(2)), AyuGramPluginPaint.numbers(value(3)), AyuGramPluginPaint(value(4)))
            case "N":
                self.icon(value(1) as? String ?? "", AyuGramPluginPaint.numbers(value(2)), AyuGramPluginPaint.color(value(3)), AyuGramPluginPaint.number(value(4)) ?? 1.0)
            default:
                break
            }
        }
        while !self.levels.isEmpty {
            self.restore()
        }
    }

    private func restore() {
        guard let level = self.levels.popLast() else {
            return
        }
        self.matrix = level.matrix
        self.clip = level.clip
        guard let parent = level.parent, let paint = level.paint else {
            return
        }
        let content = self.surface
        self.layered -= content.box.width * content.box.height
        self.surface = parent
        self.compose(AyuGramPluginMask(box: content.box, cover: nil), Sheet(content), paint, self.matrix)
    }

    private func layer(_ value: Any?, _ paint: AyuGramPluginPaint) {
        var mask = self.clip
        let edges = AyuGramPluginPaint.numbers(value)
        if edges.count >= 4 {
            let shape = AyuGramPluginShape(items: [.rect(AyuGramPluginPoint(edges[0], edges[1]), AyuGramPluginPoint(edges[2], edges[3]))])
            mask = self.mask(shape, isOdd: false, nil, self.matrix, limit: self.clip.box)
        }
        let size = mask.box.width * mask.box.height
        guard self.layered + size <= AyuGramPluginPainter.limit, self.levels.count < 1000 else {
            self.levels.append(Level(matrix: self.matrix, clip: self.clip, parent: nil, paint: nil))
            return
        }
        self.layered += size
        self.levels.append(Level(matrix: self.matrix, clip: self.clip, parent: self.surface, paint: paint))
        self.surface = Surface(box: mask.box)
        self.clip = AyuGramPluginMask(box: mask.box, cover: nil)
    }

    private func cut(_ shape: AyuGramPluginShape, isOdd: Bool, isOutside: Bool) {
        if !isOutside, shape.parts.isEmpty, shape.items.count == 1, case let .rect(low, high) = shape.items[0], self.matrix.isAligned {
            let (one, two) = (self.matrix.map(low), self.matrix.map(high))
            let (near, far) = (pointwiseMin(one, two).rounded(.toNearestOrAwayFromZero), pointwiseMax(one, two).rounded(.toNearestOrAwayFromZero))
            self.clip = self.clip.cut(AyuGramPluginBounds(left: AyuGramPluginBounds.whole(near.x), top: AyuGramPluginBounds.whole(near.y), right: AyuGramPluginBounds.whole(far.x), bottom: AyuGramPluginBounds.whole(far.y)))
            return
        }
        let mask = self.mask(shape, isOdd: isOdd, nil, self.matrix, limit: self.clip.box)
        self.clip = isOutside ? self.clip.combined(mask, "difference") : self.clip.intersection(mask)
    }

    private func mask(_ shape: AyuGramPluginShape, isOdd: Bool, _ paint: AyuGramPluginPaint?, _ matrix: AyuGramPluginMatrix, limit: AyuGramPluginBounds) -> AyuGramPluginMask {
        let style = paint?.style ?? 0
        guard shape.parts.isEmpty else {
            var result = AyuGramPluginMask.empty
            for part in shape.parts {
                let first = self.mask(part.first, isOdd: part.isFirstOdd, nil, matrix, limit: limit)
                let second = self.mask(part.second, isOdd: part.isSecondOdd, nil, matrix, limit: limit)
                if style != 1 {
                    result = result.combined(first.combined(second, part.rule), "union")
                }
                if style != 0 {
                    let one = self.mask(part.first, isOdd: part.isFirstOdd, paint, matrix, limit: limit)
                    let two = self.mask(part.second, isOdd: part.isSecondOdd, paint, matrix, limit: limit)
                    let left = part.rule == "xor" ? one : one.combined(second, part.rule == "intersect" ? "intersect" : "difference")
                    let right = part.rule == "xor" ? two : two.combined(first, part.rule == "union" ? "difference" : "intersect")
                    result = result.combined(left.combined(right, "union"), "union")
                }
            }
            if !shape.items.isEmpty {
                result = result.combined(self.mask(AyuGramPluginShape(items: shape.items), isOdd: isOdd, paint, matrix, limit: limit), "union")
            }
            return result
        }
        if style == 0, shape.items.count == 1, case let .rect(low, high) = shape.items[0], matrix.isAligned {
            let (one, two) = (matrix.map(low), matrix.map(high))
            return AyuGramPluginMask.rectangle(pointwiseMin(one, two), pointwiseMax(one, two), limit: limit)
        }
        let reach = max(1e-6, matrix.reach)
        let contours = shape.contours(reach: reach)
        var result = AyuGramPluginMask.empty
        if style != 1 {
            result = self.accumulator.mask(contours.map { $0.points.map { matrix.map($0) } }, isOdd: isOdd, limit: limit)
        }
        if style != 0, let paint {
            let width = paint.number("w") ?? 0.0
            let outlines: [[AyuGramPluginPoint]]
            if width > 0.0 {
                outlines = paint.pen(width).outlines(of: contours, reach: reach).map { $0.map { matrix.map($0) } }
            } else {
                outlines = paint.pen(1.0).outlines(of: contours.map { AyuGramPluginContour(points: $0.points.map { matrix.map($0) }, corners: $0.corners, isClosed: $0.isClosed) }, reach: 1.0)
            }
            let line = self.accumulator.mask(outlines, isOdd: false, limit: limit)
            result = style == 1 ? line : result.combined(line, "union")
        }
        return result
    }

    private func fill(_ mask: AyuGramPluginMask, _ shading: AyuGramPluginShading, _ mode: AyuGramPluginBlend) {
        let region = mask.intersection(self.clip)
        let box = region.box.intersection(self.surface.box)
        guard !box.isEmpty else {
            return
        }
        let surface = self.surface
        if self.row.count < box.width {
            self.row = [UInt32](repeating: 0, count: box.width)
        }
        let isSolid = shading is AyuGramPluginSolid
        self.row.withUnsafeMutableBufferPointer { row in
            guard let row = row.baseAddress else {
                return
            }
            if isSolid {
                shading.fill(row, box.left, box.top, box.width)
            }
            for y in box.top ..< box.bottom {
                if !isSolid {
                    shading.fill(row, box.left, y, box.width)
                }
                let target = surface.data + (y - surface.box.top) * surface.box.width + box.left - surface.box.left
                if let cover = region.cover {
                    cover.withUnsafeBufferPointer { cover in
                        mode.apply(target, row, cover.baseAddress.map { $0 + (y - region.box.top) * region.box.width + box.left - region.box.left }, box.width)
                    }
                } else {
                    mode.apply(target, row, nil, box.width)
                }
            }
        }
    }

    private func shading(_ paint: AyuGramPluginPaint, _ matrix: AyuGramPluginMatrix) -> AyuGramPluginShading {
        guard let value = paint.values["g"] as? [String: Any] else {
            return AyuGramPluginSolid(AyuGramPluginTint.premultiplied(paint.color))
        }
        guard let shader = self.shader(value, matrix, isNearest: paint.values["n"] != nil) else {
            return AyuGramPluginSolid(0)
        }
        let filter = paint.values["f"] as? [String: Any]
        let alpha = Double(paint.color >> 24) / 255.0
        let isTinted = (value["k"] as? String == "bitmap" || value["k"] as? String == "compose") && alpha < 1.0
        return filter != nil || isTinted ? AyuGramPluginFiltered(shader, filter: filter, alpha: isTinted ? alpha : 1.0) : shader
    }

    private func shader(_ value: [String: Any], _ matrix: AyuGramPluginMatrix, isNearest: Bool) -> AyuGramPluginShading? {
        let full = AyuGramPluginMatrix(AyuGramPluginPaint.numbers(value["m"])).map { matrix.times($0) } ?? matrix
        switch value["k"] as? String ?? "" {
        case "compose":
            let first = (value["a"] as? [String: Any]).flatMap { self.shader($0, full, isNearest: isNearest) } ?? AyuGramPluginSolid(0)
            let second = (value["z"] as? [String: Any]).flatMap { self.shader($0, full, isNearest: isNearest) } ?? AyuGramPluginSolid(0)
            return AyuGramPluginMixture(first, second, AyuGramPluginBlend(value["b"]))
        case "bitmap":
            guard let pixels = AyuGramPluginPaint.number(value["i"]).flatMap({ self.source?.paintImage(Int($0)) }) else {
                return nil
            }
            return AyuGramPluginPattern(pixels, matrix: full, across: AyuGramPluginTile(value["t"]), down: AyuGramPluginTile(value["v"]), isNearest: isNearest)
        default:
            return AyuGramPluginGradient(value, matrix: full)
        }
    }

    private static func sigma(_ radius: Double) -> Double {
        return radius > 0.0 ? radius * 0.57735 + 0.5 : 0.0
    }

    private func shadow(_ paint: AyuGramPluginPaint, _ matrix: AyuGramPluginMatrix, _ silhouette: (AyuGramPluginBounds) -> AyuGramPluginMask) {
        guard let list = paint.values["h"] as? [Any], list.count >= 4, var color = AyuGramPluginPaint.color(list[3]) else {
            return
        }
        let numbers = AyuGramPluginPaint.numbers(list)
        let opacity = paint.values["c"] == nil ? UInt32(max(0.0, min(1.0, paint.number("a") ?? 1.0)) * 255.0 + 0.5) : paint.color >> 24
        if color >> 24 == 255 {
            color = color & 0xffffff | min(255, opacity) << 24
        }
        let sigma = AyuGramPluginPainter.sigma(numbers[0]) * matrix.scale
        let offset = matrix.turn(AyuGramPluginPoint(numbers[1], numbers[2]))
        let (x, y) = (AyuGramPluginBounds.whole(offset.x.rounded()), AyuGramPluginBounds.whole(offset.y.rounded()))
        let limit = self.clip.box.moved(-x, -y)
        let margin = min(3000, AyuGramPluginBounds.whole((sigma * 3.0).rounded(.up)) + 1)
        var mask = silhouette(limit.grown(margin)).blurred(sigma, limit: limit)
        mask.box = mask.box.moved(x, y)
        self.fill(mask, AyuGramPluginSolid(AyuGramPluginTint.premultiplied(color)), .over)
    }

    private func shape(_ shape: AyuGramPluginShape, isOdd: Bool, _ paint: AyuGramPluginPaint, _ matrix: AyuGramPluginMatrix, shader: AyuGramPluginMatrix? = nil) {
        guard !self.clip.box.isEmpty else {
            return
        }
        let outer = shader ?? matrix
        let silhouette: (AyuGramPluginBounds) -> AyuGramPluginMask = { self.mask(shape, isOdd: isOdd, paint, matrix, limit: $0) }
        self.shadow(paint, outer, silhouette)
        var mask: AyuGramPluginMask
        if let blur = paint.values["u"] as? [Any], let radius = AyuGramPluginPaint.number(blur.first) {
            let sigma = AyuGramPluginPainter.sigma(radius) * outer.scale
            let sharp = silhouette(self.clip.box.grown(min(3000, AyuGramPluginBounds.whole((sigma * 3.0).rounded(.up)) + 1)))
            mask = sharp.blurred(sigma, limit: self.clip.box)
            switch blur.last as? String ?? "" {
            case "solid":
                mask = mask.combined(sharp, "union")
            case "outer":
                mask = mask.combined(sharp, "difference")
            case "inner":
                mask = mask.intersection(sharp)
            default:
                break
            }
        } else {
            mask = silhouette(self.clip.box)
        }
        self.fill(mask, self.shading(paint, outer), paint.mode)
    }

    private func compose(_ mask: AyuGramPluginMask, _ shading: AyuGramPluginShading, _ paint: AyuGramPluginPaint, _ matrix: AyuGramPluginMatrix) {
        let filter = paint.values["f"] as? [String: Any]
        let alpha = paint.number("a") ?? 1.0
        self.shadow(paint, matrix, { limit in
            let box = mask.box.intersection(limit)
            guard !box.isEmpty else {
                return .empty
            }
            var cover = [UInt8](repeating: 0, count: box.width * box.height)
            var row = [UInt32](repeating: 0, count: box.width)
            for y in box.top ..< box.bottom {
                row.withUnsafeMutableBufferPointer { row in
                    if let base = row.baseAddress {
                        shading.fill(base, box.left, y, box.width)
                    }
                }
                for x in 0 ..< box.width {
                    cover[(y - box.top) * box.width + x] = UInt8(row[x] >> 24)
                }
            }
            return AyuGramPluginMask(box: box, cover: cover).intersection(mask)
        })
        self.fill(mask, filter != nil || alpha < 1.0 ? AyuGramPluginFiltered(shading, filter: filter, alpha: alpha) : shading, paint.mode)
    }

    private func picture(_ pixels: AyuGramPluginPixels, _ window: AyuGramPluginBounds, _ low: AyuGramPluginPoint, _ high: AyuGramPluginPoint, _ paint: AyuGramPluginPaint, _ matrix: AyuGramPluginMatrix) {
        guard !window.isEmpty, low.x != high.x, low.y != high.y else {
            return
        }
        let place = AyuGramPluginMatrix(a: (high.x - low.x) / Double(window.width), d: (high.y - low.y) / Double(window.height), x: low.x, y: low.y)
        let full = matrix.times(place).times(AyuGramPluginMatrix(x: -Double(window.left), y: -Double(window.top)))
        guard let shading = AyuGramPluginPattern(pixels, matrix: full, window: window, isNearest: paint.values["n"] != nil) else {
            return
        }
        self.compose(self.mask(AyuGramPluginShape(items: [.rect(low, high)]), isOdd: false, nil, matrix, limit: self.clip.box), shading, paint, matrix)
    }

    private func image(_ identifier: Int, _ source: [Double], _ target: [Double], _ paint: AyuGramPluginPaint) {
        guard target.count >= 4, !self.clip.box.isEmpty, let pixels = self.source?.paintImage(identifier) else {
            return
        }
        var window = AyuGramPluginBounds(left: 0, top: 0, right: pixels.width, bottom: pixels.height)
        if source.count >= 4 {
            window = AyuGramPluginBounds(around: AyuGramPluginPoint(source[0], source[1]), AyuGramPluginPoint(source[2], source[3]))
        }
        self.picture(pixels, window, AyuGramPluginPoint(target[0], target[1]), AyuGramPluginPoint(target[2], target[3]), paint, self.matrix)
    }

    private func icon(_ name: String, _ edges: [Double], _ color: UInt32?, _ alpha: Double) {
        guard edges.count >= 4, !name.isEmpty, !self.clip.box.isEmpty else {
            return
        }
        let (low, high) = (AyuGramPluginPoint(edges[0], edges[1]), AyuGramPluginPoint(edges[2], edges[3]))
        let across = AyuGramPluginBounds.whole((abs(high.x - low.x) * self.matrix.reach).rounded(.up))
        let down = AyuGramPluginBounds.whole((abs(high.y - low.y) * self.matrix.reach).rounded(.up))
        guard across > 0, down > 0, let pixels = self.source?.paintIcon(name, width: min(1024, across), height: min(1024, down)) else {
            return
        }
        let tint = Int64(Int32(bitPattern: color ?? 0xff808080))
        self.picture(pixels, AyuGramPluginBounds(left: 0, top: 0, right: pixels.width, bottom: pixels.height), low, high, AyuGramPluginPaint(["a": alpha, "f": ["c": tint, "b": "SRC_IN"]] as [String: Any]), self.matrix)
    }

    private func text(_ text: String, _ origin: AyuGramPluginPoint, _ paint: AyuGramPluginPaint) {
        guard !text.isEmpty, !self.clip.box.isEmpty else {
            return
        }
        let size = paint.number("z") ?? 12.0
        let stretch = paint.number("x") ?? 1.0
        let slant = paint.number("i") ?? 0.0
        let reach = max(1e-6, self.matrix.reach * max(0.01, abs(stretch)))
        guard let found = self.source?.paintText(text, font: Int(paint.number("t") ?? 0.0), spacing: paint.number("p") ?? 0.0, reach: reach) else {
            return
        }
        var start = origin
        switch paint.values["l"] as? String ?? "" {
        case "center":
            start.x -= found.width * stretch / 2.0
        case "right":
            start.x -= found.width * stretch
        default:
            break
        }
        let matrix = self.matrix.times(AyuGramPluginMatrix(a: stretch, c: slant, x: start.x, y: start.y))
        var shape = found.shape
        var values = paint.values
        if paint.marks & 8 != 0 {
            shape.items.append(.rect(AyuGramPluginPoint(0.0, size / 9.0), AyuGramPluginPoint(found.width, size / 9.0 + size / 18.0)))
        }
        if paint.marks & 16 != 0 {
            shape.items.append(.rect(AyuGramPluginPoint(0.0, -size * 6.0 / 21.0), AyuGramPluginPoint(found.width, -size * 6.0 / 21.0 + size / 18.0)))
        }
        if paint.marks & 32 != 0 {
            let share = max(0.0, min(1.0, (size - 9.0) / 27.0))
            values["w"] = (paint.style == 0 ? 0.0 : paint.number("w") ?? 0.0) + size * (1.0 / 24.0 + (1.0 / 32.0 - 1.0 / 24.0) * share)
            values["s"] = paint.style == 0 ? 2 : paint.style
        }
        if !shape.items.isEmpty {
            self.shape(shape, isOdd: false, AyuGramPluginPaint(values), matrix, shader: self.matrix)
        }
        guard !found.pictures.isEmpty else {
            return
        }
        var plain: [String: Any] = ["a": Double(paint.color >> 24) / 255.0]
        plain["b"] = paint.values["b"]
        for picture in found.pictures {
            self.picture(picture.pixels, AyuGramPluginBounds(left: 0, top: 0, right: picture.pixels.width, bottom: picture.pixels.height), picture.low, picture.high, AyuGramPluginPaint(plain), matrix)
        }
    }
}
