import Foundation

@main
enum AyuGramPluginDrawingTests {
    static var checks = 0
    static let red = -65536
    static let green = -16711936
    static let blue = -16776961
    static let black = -16777216
    static let white = -1

    final class Source: AyuGramPluginPaintSource {
        var images: [Int: AyuGramPluginPixels] = [:]

        func paintImage(_ identifier: Int) -> AyuGramPluginPixels? {
            return self.images[identifier]
        }

        func paintText(_ text: String, font: Int, spacing: Double, reach: Double) -> AyuGramPluginPaintText? {
            guard font == 1 else {
                return nil
            }
            var shape = AyuGramPluginShape()
            for index in 0 ..< text.count {
                shape.items.append(.rect(AyuGramPluginPoint(Double(index) * 10.0, -8.0), AyuGramPluginPoint(Double(index) * 10.0 + 8.0, 0.0)))
            }
            return AyuGramPluginPaintText(width: Double(text.count) * 10.0, shape: shape, pictures: [])
        }

        func paintIcon(_ name: String, width: Int, height: Int) -> AyuGramPluginPixels? {
            return AyuGramPluginPixels(width: width, height: height, data: [UInt32](repeating: 0xff000000, count: width * height))
        }
    }

    static func check(_ value: Bool, _ name: String, _ detail: String = "") {
        checks += 1
        if !value {
            print("FAIL: " + name + (detail.isEmpty ? "" : " (" + detail + ")"))
            exit(1)
        }
    }

    static func drawn(_ width: Int, _ height: Int, _ commands: [Any], source: AyuGramPluginPaintSource? = nil, over color: UInt32 = 0) -> AyuGramPluginPixels {
        var pixels = AyuGramPluginPixels(width: width, height: height, data: [UInt32](repeating: color, count: width * height))
        let data = try! JSONSerialization.data(withJSONObject: commands)
        AyuGramPluginPainter.draw(try! JSONSerialization.jsonObject(with: data) as! [Any], on: &pixels, source: source)
        return pixels
    }

    static func argb(_ pixels: AyuGramPluginPixels, _ x: Int, _ y: Int) -> [Int] {
        let bytes = pixels.straight()
        let at = (y * pixels.width + x) * 4
        return [Int(bytes[at + 3]), Int(bytes[at]), Int(bytes[at + 1]), Int(bytes[at + 2])]
    }

    static func near(_ pixels: AyuGramPluginPixels, _ x: Int, _ y: Int, _ color: [Int], _ slack: Int = 1) -> Bool {
        return zip(argb(pixels, x, y), color).allSatisfy { abs($0 - $1) <= slack }
    }

    static func ink(_ pixels: AyuGramPluginPixels) -> Double {
        return pixels.data.reduce(0.0) { $0 + Double($1 >> 24) / 255.0 }
    }

    static func see(_ pixels: AyuGramPluginPixels, _ x: Int, _ y: Int, _ color: [Int], _ name: String, _ slack: Int = 1) {
        check(near(pixels, x, y, color, slack), name, "\(argb(pixels, x, y)) instead of \(color)")
    }

    static func fills() {
        var pixels = drawn(8, 8, [["F", ["c": red]]])
        see(pixels, 7, 7, [255, 255, 0, 0], "fill")
        pixels = drawn(8, 8, [["P", ["R", 2, 2, 6, 6], false, ["c": blue]]])
        see(pixels, 2, 2, [255, 0, 0, 255], "inside a rect")
        see(pixels, 6, 6, [0, 0, 0, 0], "outside a rect")
        pixels = drawn(8, 8, [["P", ["R", 1.5, 1, 6.25, 3], false, ["c": black]]])
        see(pixels, 1, 1, [128, 0, 0, 0], "half covered")
        see(pixels, 6, 2, [64, 0, 0, 0], "quarter covered")
        pixels = drawn(8, 8, [["P", ["R", 0, 0, 8, 8], false, ["c": 0x80ff0000 - 0x100000000]]], over: 0xffffffff)
        see(pixels, 4, 4, [255, 255, 127, 127], "translucent over white", 2)
        pixels = drawn(200, 200, [["P", ["O", 20, 20, 180, 180], false, ["c": black]]])
        check(abs(ink(pixels) - Double.pi * 6400.0) < 40.0, "circle area", "\(ink(pixels))")
        pixels = drawn(60, 60, [["P", ["U", 5, 5, 55, 55, 10, 10], false, ["c": black]]])
        check(abs(ink(pixels) - (2500.0 - 100.0 * (4.0 - Double.pi))) < 4.0, "round rect area", "\(ink(pixels))")
        pixels = drawn(30, 30, [["P", ["R", 0, 0, 30, 30, "R", 10, 10, 20, 20], true, ["c": black]]])
        see(pixels, 15, 15, [0, 0, 0, 0], "even odd hole")
        see(pixels, 5, 5, [255, 0, 0, 0], "even odd ring")
        pixels = drawn(30, 30, [["P", ["M", 0, 0, "Q", 30, 0, 30, 30, "L", 0, 30, "Z"], false, ["c": black]]])
        see(pixels, 2, 28, [255, 0, 0, 0], "quad inside")
        see(pixels, 28, 1, [0, 0, 0, 0], "quad outside")
    }

    static func strokes() {
        var pixels = drawn(40, 20, [["P", ["M", 10, 10, "L", 30, 10], false, ["c": black, "s": 1, "w": 4]]])
        check(abs(ink(pixels) - 80.0) < 0.5, "butt cap", "\(ink(pixels))")
        pixels = drawn(40, 20, [["P", ["M", 10, 10, "L", 30, 10], false, ["c": black, "s": 1, "w": 4, "k": "square"]]])
        check(abs(ink(pixels) - 96.0) < 0.5, "square cap", "\(ink(pixels))")
        pixels = drawn(40, 20, [["P", ["M", 10, 10, "L", 30, 10], false, ["c": black, "s": 1, "w": 4, "k": "round"]]])
        check(abs(ink(pixels) - (80.0 + 4.0 * Double.pi)) < 1.0, "round cap", "\(ink(pixels))")
        pixels = drawn(40, 20, [["P", ["M", 0, 10, "L", 40, 10], false, ["c": black, "s": 1, "w": 2, "e": [[6, 4], 0]]]])
        check(abs(ink(pixels) - 48.0) < 0.5, "dashes", "\(ink(pixels))")
        see(pixels, 8, 10, [0, 0, 0, 0], "dash gap")
        pixels = drawn(40, 20, [["P", ["M", 0, 10, "L", 40, 10], false, ["c": black, "s": 1, "w": 2, "e": [[6, 4], 8]]]])
        see(pixels, 0, 10, [0, 0, 0, 0], "dash phase")
        pixels = drawn(40, 40, [["P", ["M", 10, 30, "L", 10, 10, "L", 30, 10], false, ["c": black, "s": 1, "w": 8]]])
        see(pixels, 6, 6, [255, 0, 0, 0], "miter corner")
        pixels = drawn(40, 40, [["P", ["M", 10, 30, "L", 10, 10, "L", 30, 10], false, ["c": black, "s": 1, "w": 8, "j": "bevel"]]])
        see(pixels, 6, 6, [0, 0, 0, 0], "bevel corner")
        pixels = drawn(20, 20, [["P", ["R", 5, 5, 15, 15], false, ["c": black, "s": 1]]])
        check(ink(pixels) > 36.0 && ink(pixels) < 44.5, "hairline", "\(ink(pixels))")
        pixels = drawn(40, 40, [["P", ["O", 10, 10, 30, 30], false, ["c": black, "s": 2, "w": 4]]])
        check(abs(ink(pixels) - Double.pi * 144.0) < 6.0, "fill and stroke", "\(ink(pixels))")
    }

    static func states() {
        var pixels = drawn(20, 20, [["S"], ["K", ["R", 0, 0, 10, 20], false, false], ["F", ["c": red]], ["R"], ["P", ["R", 15, 15, 20, 20], false, ["c": blue]]])
        see(pixels, 9, 9, [255, 255, 0, 0], "clipped fill")
        see(pixels, 10, 9, [0, 0, 0, 0], "clip edge")
        see(pixels, 17, 17, [255, 0, 0, 255], "restored clip")
        pixels = drawn(20, 20, [["K", ["O", 0, 0, 20, 20], false, true], ["F", ["c": red]]])
        see(pixels, 10, 10, [0, 0, 0, 0], "outside clip hole")
        see(pixels, 0, 0, [255, 255, 0, 0], "outside clip corner")
        pixels = drawn(20, 20, [["M", 1, 0, 0, 1, 4, 4], ["M", 2, 0, 0, 2, 0, 0], ["P", ["R", 0, 0, 3, 3], false, ["c": green]]])
        see(pixels, 4, 4, [255, 0, 255, 0], "translate then scale")
        see(pixels, 9, 9, [255, 0, 255, 0], "scaled size")
        see(pixels, 10, 10, [0, 0, 0, 0], "scaled edge")
        pixels = drawn(20, 20, [["M", 5, 0, 0, 5, 0, 0], ["A", 1, 0, 0, 1, 2, 2], ["P", ["R", 0, 0, 2, 2], false, ["c": green]]])
        see(pixels, 3, 3, [255, 0, 255, 0], "absolute matrix")
        see(pixels, 4, 4, [0, 0, 0, 0], "absolute matrix edge")
        pixels = drawn(20, 20, [["L", NSNull(), ["a": 0.5]], ["P", ["R", 0, 0, 12, 12], false, ["c": red]], ["P", ["R", 8, 8, 20, 20], false, ["c": red]], ["R"]])
        see(pixels, 10, 10, [128, 255, 0, 0], "layer alpha")
        pixels = drawn(20, 20, [["F", ["c": blue]], ["L", NSNull(), [:]], ["F", ["c": red]], ["P", ["R", 5, 5, 15, 15], false, ["c": black, "b": "CLEAR"]], ["R"]])
        see(pixels, 10, 10, [255, 0, 0, 255], "cleared inside a layer")
        see(pixels, 2, 2, [255, 255, 0, 0], "layer content")
        pixels = drawn(8, 8, [["S"], ["S"], ["L", [0, 0, 4, 4], ["a": 1]], ["F", ["c": red]]])
        see(pixels, 2, 2, [255, 255, 0, 0], "unclosed layer")
        see(pixels, 6, 6, [0, 0, 0, 0], "layer bounds")
    }

    static func colors() {
        let modes: [(String, [Int])] = [("SRC", [255, 0, 0, 255]), ("DST", [255, 255, 0, 0]), ("CLEAR", [0, 0, 0, 0]), ("SRC_IN", [255, 0, 0, 255]), ("DST_OUT", [0, 0, 0, 0]), ("XOR", [0, 0, 0, 0]), ("PLUS", [255, 255, 0, 255]), ("SCREEN", [255, 255, 0, 255]), ("MULTIPLY", [255, 0, 0, 0]), ("DARKEN", [255, 0, 0, 0]), ("LIGHTEN", [255, 255, 0, 255]), ("DIFFERENCE", [255, 255, 0, 255])]
        for (mode, color) in modes {
            let pixels = drawn(4, 4, [["F", ["c": red]], ["P", ["R", 0, 0, 4, 4], false, ["c": blue, "b": mode]]])
            see(pixels, 2, 2, color, "blend " + mode)
        }
        var pixels = drawn(101, 4, [["F", ["c": black, "g": ["k": "linear", "p": [0, 0, 101, 0], "c": [red, blue], "t": "CLAMP"]]]])
        see(pixels, 0, 0, [255, 254, 0, 1], "gradient start", 2)
        see(pixels, 50, 2, [255, 127, 0, 128], "gradient middle", 2)
        see(pixels, 100, 3, [255, 1, 0, 254], "gradient end", 2)
        pixels = drawn(40, 4, [["F", ["c": black, "g": ["k": "linear", "p": [0, 0, 10, 0], "c": [red, blue], "o": [0.5, 0.5], "t": "REPEAT"]]]])
        see(pixels, 12, 0, [255, 255, 0, 0], "repeated stop")
        see(pixels, 17, 0, [255, 0, 0, 255], "repeated second stop")
        pixels = drawn(41, 41, [["F", ["c": black, "g": ["k": "radial", "p": [20.5, 20.5, 20], "c": [white, black], "t": "CLAMP"]]]])
        see(pixels, 20, 20, [255, 255, 255, 255], "radial center", 4)
        see(pixels, 0, 0, [255, 0, 0, 0], "radial edge", 2)
        pixels = drawn(41, 41, [["F", ["c": black, "g": ["k": "sweep", "p": [20.5, 20.5], "c": [red, blue]]]]])
        see(pixels, 0, 20, [255, 127, 0, 128], "sweep half", 3)
        pixels = drawn(4, 4, [["F", ["c": 0x80000000 - 0x100000000, "g": ["k": "linear", "p": [0, 0, 4, 0], "c": [red, red]]]]])
        see(pixels, 2, 2, [255, 255, 0, 0], "gradient colors are final", 2)
    }

    static func pictures() {
        let source = Source()
        source.images[7] = AyuGramPluginPixels(width: 2, height: 2, straight: [255, 0, 0, 255, 0, 255, 0, 255, 0, 0, 255, 255, 255, 255, 255, 255])
        var pixels = drawn(8, 8, [["I", 7, NSNull(), [0, 0, 8, 8], ["n": 1]]], source: source)
        see(pixels, 3, 3, [255, 255, 0, 0], "nearest one")
        see(pixels, 4, 3, [255, 0, 255, 0], "nearest two")
        see(pixels, 3, 4, [255, 0, 0, 255], "nearest three")
        pixels = drawn(8, 8, [["I", 7, [1, 0, 2, 1], [2, 2, 6, 6], ["n": 1]]], source: source)
        see(pixels, 4, 4, [255, 0, 255, 0], "source rect")
        see(pixels, 1, 1, [0, 0, 0, 0], "target rect")
        pixels = drawn(8, 8, [["I", 7, NSNull(), [0, 0, 8, 8], ["n": 1, "a": 0.5, "f": ["c": blue, "b": "SRC_IN"]]]], source: source)
        see(pixels, 1, 1, [128, 0, 0, 255], "tinted picture", 2)
        pixels = drawn(8, 8, [["I", 9, NSNull(), [0, 0, 8, 8], [:]]], source: source)
        check(ink(pixels) == 0.0, "missing picture")
        pixels = drawn(8, 8, [["F", ["c": black, "g": ["k": "bitmap", "i": 7, "t": "REPEAT", "v": "REPEAT"], "n": 1]]], source: source)
        see(pixels, 6, 6, [255, 255, 0, 0], "tiled picture")
        pixels = drawn(8, 8, [["F", ["c": 0x80000000 - 0x100000000, "g": ["k": "bitmap", "i": 7, "t": "REPEAT", "v": "REPEAT"], "n": 1]]], source: source)
        see(pixels, 6, 6, [128, 255, 0, 0], "translucent tiled picture", 2)
        pixels = drawn(30, 12, [["N", "msg_info", [4, 2, 12, 10], green, 1]], source: source)
        see(pixels, 8, 6, [255, 0, 255, 0], "icon")
        check(AyuGramPluginPainter.references([["I", 7, NSNull(), [0, 0, 1, 1], [String: Any]()], ["F", ["g": ["k": "compose", "a": ["k": "bitmap", "i": 3], "z": ["k": "bitmap", "i": 4]]]]]) == [7, 3, 4], "references")
        let bytes: [UInt8] = [10, 20, 30, 255, 200, 100, 50, 128, 0, 0, 0, 0, 255, 255, 255, 1]
        let back = AyuGramPluginPixels(width: 2, height: 2, straight: bytes).straight()
        check(zip(bytes, back).enumerated().allSatisfy { abs(Int($0.element.0) - Int($0.element.1)) <= ($0.offset < 4 ? 0 : 1) }, "straight round trip", "\(back)")
    }

    static func texts() {
        let source = Source()
        var pixels = drawn(40, 20, [["T", "ab", 4, 14, ["c": red, "t": 1, "z": 10]]], source: source)
        see(pixels, 5, 8, [255, 255, 0, 0], "first letter")
        see(pixels, 13, 8, [0, 0, 0, 0], "letter gap")
        see(pixels, 15, 13, [255, 255, 0, 0], "second letter")
        pixels = drawn(40, 20, [["T", "ab", 20, 14, ["c": red, "t": 1, "z": 10, "l": "center"]]], source: source)
        see(pixels, 11, 10, [255, 255, 0, 0], "centered text")
        see(pixels, 9, 10, [0, 0, 0, 0], "centered text edge")
        pixels = drawn(40, 20, [["T", "ab", 40, 14, ["c": red, "t": 1, "z": 10, "l": "right"]]], source: source)
        see(pixels, 21, 10, [255, 255, 0, 0], "right text")
        pixels = drawn(40, 24, [["T", "ab", 0, 14, ["c": red, "t": 1, "z": 18, "d": 8]]], source: source)
        see(pixels, 9, 16, [255, 255, 0, 0], "underline", 8)
        pixels = drawn(40, 20, [["T", "ab", 0, 14, ["c": red, "t": 2, "z": 10]]], source: source)
        check(ink(pixels) == 0.0, "missing font")
    }

    static func shapes() {
        let joined: (String) -> [Any] = { [["P", ["B", $0, ["R", 0, 0, 20, 20], false, ["R", 10, 10, 30, 30], false], false, ["c": black]]] }
        check(abs(ink(drawn(30, 30, joined("union"))) - 700.0) < 1.0, "union")
        check(abs(ink(drawn(30, 30, joined("intersect"))) - 100.0) < 1.0, "intersect")
        check(abs(ink(drawn(30, 30, joined("difference"))) - 300.0) < 1.0, "difference")
        check(abs(ink(drawn(30, 30, joined("xor"))) - 600.0) < 1.0, "xor")
        var pixels = drawn(60, 60, [["P", ["R", 20, 20, 40, 40], false, ["c": black, "u": [6, "normal"]]]])
        check(abs(ink(pixels) - 400.0) < 6.0, "blur keeps the ink", "\(ink(pixels))")
        see(pixels, 20, 30, [128, 0, 0, 0], "blurred edge", 14)
        pixels = drawn(60, 60, [["P", ["R", 20, 20, 40, 40], false, ["c": red, "h": [4, 0, 10, black]]]])
        see(pixels, 30, 30, [255, 255, 0, 0], "body over a shadow")
        check(argb(pixels, 30, 46)[0] > 120 && argb(pixels, 30, 46)[1] == 0, "shadow", "\(argb(pixels, 30, 46))")
        check(AyuGramPluginPathItem.cubic(AyuGramPluginPoint(1.0, 2.0), AyuGramPluginPoint(3.0, 4.0), AyuGramPluginPoint(5.0, 6.0)).moved(AyuGramPluginPoint(1.0, 1.0)).flat.compactMap { $0 as? Double } == [2.0, 3.0, 4.0, 5.0, 6.0, 7.0], "moved item")
    }

    struct Random: RandomNumberGenerator {
        var state: UInt64

        mutating func next() -> UInt64 {
            self.state = self.state &* 6364136223846793005 &+ 1442695040888963407
            return (self.state ^ self.state >> 29) &* 0x9e3779b97f4a7c15
        }
    }

    static func junk(_ random: inout Random, _ depth: Int = 0) -> Any {
        let numbers: [Any] = [0, 1, -1, 3.5, 12, 40, -7.25, 1e9, -1e12, 1e300, Double.nan, Double.infinity, 2147483647, -2147483648, 0.0001]
        let words = ["R", "O", "U", "M", "L", "Q", "C", "Z", "B", "linear", "radial", "sweep", "bitmap", "compose", "CLAMP", "REPEAT", "MIRROR", "DECAL", "union", "xor", "round", "square", "bevel", "normal", "inner", "outer", "solid", "SRC_IN", "HUE", "DST_OVER", "center", "", "text"]
        switch Int.random(in: 0 ..< (depth < 4 ? 9 : 5), using: &random) {
        case 0, 1, 2:
            return numbers.randomElement(using: &random)!
        case 3:
            return words.randomElement(using: &random)!
        case 4:
            return [NSNull(), true, false].randomElement(using: &random)! as Any
        case 5, 6, 7:
            return (0 ..< Int.random(in: 0 ..< 9, using: &random)).map { _ in junk(&random, depth + 1) }
        default:
            var value: [String: Any] = [:]
            for _ in 0 ..< Int.random(in: 0 ..< 7, using: &random) {
                value[["c", "s", "w", "k", "j", "m", "e", "g", "u", "b", "h", "a", "f", "n", "t", "z", "l", "p", "x", "i", "d", "o", "v", "z"].randomElement(using: &random)!] = junk(&random, depth + 1)
            }
            return value
        }
    }

    static func survives(_ rounds: Int, _ seed: UInt64) {
        let source = Source()
        source.images[1] = AyuGramPluginPixels(width: 3, height: 2, data: [UInt32](repeating: 0xff0000ff, count: 6))
        source.images[3] = AyuGramPluginPixels(width: 0, height: 0)
        var random = Random(state: seed)
        for _ in 0 ..< rounds {
            let commands = (0 ..< Int.random(in: 1 ..< 8, using: &random)).map { _ -> Any in
                let name = ["S", "R", "L", "M", "A", "K", "F", "P", "P", "P", "T", "I", "N", "?"].randomElement(using: &random)!
                return [name] + (0 ..< Int.random(in: 0 ..< 6, using: &random)).map { _ in junk(&random) }
            }
            var pixels = AyuGramPluginPixels(width: Int.random(in: 0 ..< 24, using: &random), height: Int.random(in: 0 ..< 24, using: &random))
            AyuGramPluginPainter.draw(commands, on: &pixels, source: source)
            let _ = AyuGramPluginPainter.references(commands)
        }
        check(true, "survives junk")
    }

    static func main() {
        fills()
        strokes()
        states()
        colors()
        pictures()
        texts()
        shapes()
        let values = ProcessInfo.processInfo.environment
        survives(Int(values["AYU_DRAWING_ROUNDS"] ?? "") ?? 1500, UInt64(values["AYU_DRAWING_SEED"] ?? "") ?? 20261224)
        print("Drawing regression passed (\(checks) checks)")
    }
}
