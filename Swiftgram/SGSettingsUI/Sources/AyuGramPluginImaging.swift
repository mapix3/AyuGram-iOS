import Foundation
import UIKit
import CoreText
import CoreImage
import ImageIO
import UniformTypeIdentifiers
import Vision
import AVFoundation

private struct AyuPILImage {
    var width: Int
    var height: Int
    var mode: String
    var pixels: [UInt8]

    var byteCount: Int {
        return self.pixels.count
    }
}

private struct AyuPILFont {
    let font: CTFont
}

final class AyuGramPluginImaging: AyuGramPluginPaintSource {
    private let lock = NSLock()
    private let glyphs = AyuGramPluginGlyphs()
    private var shots: [Int: AyuGramPluginShot] = [:]
    private var images: [Int: AyuPILImage] = [:]
    private var order: [Int] = []
    private var fonts: [Int: AyuPILFont] = [:]
    private var fontData: [String: CGFont] = [:]
    private var nextId = 1
    private let maxBytes = 320 * 1024 * 1024
    private let maxSide = 8192
    private lazy var ciContext = CIContext(options: [.useSoftwareRenderer: false])

    func reset() {
        self.lock.lock()
        self.images.removeAll()
        self.order.removeAll()
        self.fonts.removeAll()
        self.fontData.removeAll()
        self.shots.removeAll()
        self.lock.unlock()
        self.glyphs.reset()
    }

    private func store(_ image: AyuPILImage) -> Int {
        self.lock.lock()
        defer { self.lock.unlock() }
        let id = self.nextId
        self.nextId += 1
        self.images[id] = image
        self.order.append(id)
        var total = self.images.values.reduce(0) { $0 + $1.byteCount }
        while total > self.maxBytes, self.order.count > 1 {
            let victim = self.order.removeFirst()
            total -= self.images[victim]?.byteCount ?? 0
            self.images.removeValue(forKey: victim)
            self.shots.removeValue(forKey: victim)
        }
        return id
    }

    private func replace(_ id: Int, _ image: AyuPILImage) {
        self.lock.lock()
        self.images[id] = image
        self.shots.removeValue(forKey: id)
        self.lock.unlock()
    }

    private func shot(_ id: Int) -> AyuGramPluginShot? {
        self.lock.lock()
        defer { self.lock.unlock() }
        if let known = self.shots[id] {
            return known
        }
        guard let image = self.images[id] else {
            return nil
        }
        let shot = AyuGramPluginShot(width: image.width, height: image.height, bytes: image.pixels)
        if self.shots.count >= 40 || self.shots.values.reduce(image.width * image.height, { $0 + $1.width * $1.height }) > 12_000_000 {
            self.shots.removeAll()
        }
        self.shots[id] = shot
        return shot
    }

    func paintImage(_ identifier: Int) -> AyuGramPluginPixels? {
        return self.shot(identifier)?.pixels
    }

    func paintText(_ text: String, font: Int, spacing: Double, reach: Double) -> AyuGramPluginPaintText? {
        return self.font(font).map { self.glyphs.text(text, font: $0.font, key: font, spacing: spacing, reach: reach) }
    }

    func paintIcon(_ name: String, width: Int, height: Int) -> AyuGramPluginPixels? {
        return AyuGramPluginGlyphs.icon(name, width: width, height: height)
    }

    private func sketch(_ value: Any?, stamp: Int) -> AyuGramPluginSketch? {
        guard let commands = value as? [Any], !commands.isEmpty else {
            return nil
        }
        var shots: [Int: AyuGramPluginShot] = [:]
        for id in AyuGramPluginPainter.references(commands) where shots[id] == nil {
            shots[id] = self.shot(id)
        }
        return AyuGramPluginSketch(stamp: stamp, commands: commands, shots: shots, imaging: self)
    }

    func captured(_ value: [String: Any]) -> [String: Any] {
        var result = value
        let stamp = AyuGramPluginImaging.int(value["stamp"]) ?? 0
        if let id = AyuGramPluginImaging.int(value["bitmap"]) {
            result["bitmap"] = self.shot(id)
            return result
        }
        if let commands = value["sketch"] as? [Any] {
            result["sketch"] = self.sketch(commands, stamp: stamp)
            return result
        }
        for (name, item) in value {
            if let item = item as? [String: Any] {
                if name == "drawing" {
                    let stamp = AyuGramPluginImaging.int(item["stamp"]) ?? 0
                    result[name] = AyuGramPluginDrawing(stamp: stamp, under: self.sketch(item["under"], stamp: stamp), over: self.sketch(item["over"], stamp: stamp))
                } else {
                    result[name] = self.captured(item)
                }
            } else if let list = item as? [Any], list.contains(where: { $0 is [String: Any] }) {
                result[name] = list.map { ($0 as? [String: Any]).map { self.captured($0) as Any } ?? $0 }
            }
        }
        return result
    }

    private func image(_ value: Any?) -> AyuPILImage? {
        guard let id = AyuGramPluginImaging.int(value) else {
            return nil
        }
        self.lock.lock()
        defer { self.lock.unlock() }
        return self.images[id]
    }

    private static func int(_ value: Any?) -> Int? {
        if let number = value as? NSNumber {
            return number.intValue
        }
        if let text = value as? String {
            return Int(text)
        }
        return nil
    }

    private static func double(_ value: Any?) -> Double? {
        if let number = value as? NSNumber {
            return number.doubleValue
        }
        if let text = value as? String {
            return Double(text)
        }
        return nil
    }

    private static func color(_ value: Any?) -> [UInt8] {
        if let list = value as? [Any] {
            let numbers = list.map { UInt8(max(0, min(255, AyuGramPluginImaging.int($0) ?? 0))) }
            switch numbers.count {
            case 0:
                return [0, 0, 0, 0]
            case 1:
                return [numbers[0], numbers[0], numbers[0], 255]
            case 2:
                return [numbers[0], numbers[0], numbers[0], numbers[1]]
            case 3:
                return [numbers[0], numbers[1], numbers[2], 255]
            default:
                return [numbers[0], numbers[1], numbers[2], numbers[3]]
            }
        }
        if let number = AyuGramPluginImaging.int(value) {
            let v = UInt8(max(0, min(255, number)))
            return [v, v, v, 255]
        }
        return [0, 0, 0, 0]
    }

    private static func cgColor(_ value: [UInt8]) -> CGColor {
        return CGColor(srgbRed: CGFloat(value[0]) / 255.0, green: CGFloat(value[1]) / 255.0, blue: CGFloat(value[2]) / 255.0, alpha: CGFloat(value[3]) / 255.0)
    }

    private func info(_ id: Int, _ image: AyuPILImage, extra: [String: Any] = [:]) -> [String: Any] {
        var value: [String: Any] = ["id": id, "w": image.width, "h": image.height, "mode": image.mode]
        for (key, item) in extra {
            value[key] = item
        }
        return value
    }

    private func validSize(_ width: Int, _ height: Int) -> Bool {
        return width > 0 && height > 0 && width <= self.maxSide && height <= self.maxSide
    }

    private static func cgImage(_ image: AyuPILImage) -> CGImage? {
        let data = Data(image.pixels) as CFData
        guard let provider = CGDataProvider(data: data) else {
            return nil
        }
        return CGImage(width: image.width, height: image.height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: image.width * 4, space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.last.rawValue), provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }

    private static func render(width: Int, height: Int, flipped: Bool = true, _ draw: (CGContext) -> Void) -> [UInt8]? {
        var buffer = [UInt8](repeating: 0, count: width * height * 4)
        let ok: Bool = buffer.withUnsafeMutableBytes { raw -> Bool in
            guard let context = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4, space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else {
                return false
            }
            if flipped {
                context.translateBy(x: 0.0, y: CGFloat(height))
                context.scaleBy(x: 1.0, y: -1.0)
            }
            draw(context)
            return true
        }
        if !ok {
            return nil
        }
        AyuGramPluginImaging.unpremultiply(&buffer)
        return buffer
    }

    private static func unpremultiply(_ buffer: inout [UInt8]) {
        var index = 0
        let count = buffer.count
        while index < count {
            let alpha = Int(buffer[index + 3])
            if alpha > 0 && alpha < 255 {
                buffer[index] = UInt8(min(255, (Int(buffer[index]) * 255 + alpha / 2) / alpha))
                buffer[index + 1] = UInt8(min(255, (Int(buffer[index + 1]) * 255 + alpha / 2) / alpha))
                buffer[index + 2] = UInt8(min(255, (Int(buffer[index + 2]) * 255 + alpha / 2) / alpha))
            }
            index += 4
        }
    }

    private static func fromCGImage(_ cg: CGImage, mode: String) -> AyuPILImage? {
        let width = cg.width
        let height = cg.height
        guard let pixels = AyuGramPluginImaging.render(width: width, height: height, flipped: false, { context in
            context.draw(cg, in: CGRect(x: 0, y: 0, width: width, height: height))
        }) else {
            return nil
        }
        return AyuPILImage(width: width, height: height, mode: mode, pixels: pixels)
    }

    private static func drawImage(_ context: CGContext, _ image: AyuPILImage, in rect: CGRect) {
        guard let cg = AyuGramPluginImaging.cgImage(image) else {
            return
        }
        context.saveGState()
        context.translateBy(x: rect.minX, y: rect.maxY)
        context.scaleBy(x: 1.0, y: -1.0)
        context.draw(cg, in: CGRect(x: 0, y: 0, width: rect.width, height: rect.height))
        context.restoreGState()
    }

    private static func normalize(_ image: AyuPILImage) -> AyuPILImage {
        var result = image
        let count = result.pixels.count
        var index = 0
        switch image.mode {
        case "L", "1":
            while index < count {
                let r = Int(result.pixels[index])
                let g = Int(result.pixels[index + 1])
                let b = Int(result.pixels[index + 2])
                var l = (r * 299 + g * 587 + b * 114 + 500) / 1000
                if image.mode == "1" {
                    l = l >= 128 ? 255 : 0
                }
                result.pixels[index] = UInt8(l)
                result.pixels[index + 1] = UInt8(l)
                result.pixels[index + 2] = UInt8(l)
                result.pixels[index + 3] = 255
                index += 4
            }
        case "LA":
            while index < count {
                let r = Int(result.pixels[index])
                let g = Int(result.pixels[index + 1])
                let b = Int(result.pixels[index + 2])
                let l = UInt8((r * 299 + g * 587 + b * 114 + 500) / 1000)
                result.pixels[index] = l
                result.pixels[index + 1] = l
                result.pixels[index + 2] = l
                index += 4
            }
        case "RGB":
            while index < count {
                result.pixels[index + 3] = 255
                index += 4
            }
        default:
            break
        }
        return result
    }

    func call(method: String, args: [Any]) -> Result<Any?, Error> {
        do {
            return .success(try self.perform(method: method, args: args))
        } catch {
            return .failure(error)
        }
    }

    private struct Failure: LocalizedError {
        let text: String

        var errorDescription: String? {
            return self.text
        }
    }

    private func fail(_ text: String) -> Error {
        return Failure(text: text)
    }

    private func arg(_ args: [Any], _ index: Int) -> Any? {
        return index < args.count ? args[index] : nil
    }

    private func perform(method: String, args: [Any]) throws -> Any? {
        switch method {
        case "pil.decode":
            return try self.decode(args)
        case "pil.new":
            let mode = self.arg(args, 0) as? String ?? "RGB"
            let width = AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0
            let height = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            guard self.validSize(width, height) else {
                throw self.fail("bad image size")
            }
            var color = AyuGramPluginImaging.color(self.arg(args, 3))
            if self.arg(args, 3) == nil || self.arg(args, 3) is NSNull {
                color = mode == "RGBA" || mode == "LA" ? [0, 0, 0, 0] : [0, 0, 0, 255]
            }
            var pixels = [UInt8](repeating: 0, count: width * height * 4)
            var index = 0
            while index < pixels.count {
                pixels[index] = color[0]
                pixels[index + 1] = color[1]
                pixels[index + 2] = color[2]
                pixels[index + 3] = color[3]
                index += 4
            }
            let image = AyuGramPluginImaging.normalize(AyuPILImage(width: width, height: height, mode: mode, pixels: pixels))
            let id = self.store(image)
            return self.info(id, image)
        case "pil.free":
            if let id = AyuGramPluginImaging.int(self.arg(args, 0)) {
                self.lock.lock()
                self.images.removeValue(forKey: id)
                self.shots.removeValue(forKey: id)
                self.order.removeAll(where: { $0 == id })
                self.lock.unlock()
            }
            return true
        case "pil.copy":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let id = self.store(image)
            return self.info(id, image)
        case "pil.encode":
            return try self.encode(args)
        case "pil.resize":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let width = AyuGramPluginImaging.int(self.arg(args, 1)) ?? image.width
            let height = AyuGramPluginImaging.int(self.arg(args, 2)) ?? image.height
            let resample = AyuGramPluginImaging.int(self.arg(args, 3)) ?? 3
            guard self.validSize(width, height) else {
                throw self.fail("bad image size")
            }
            let resized = try self.resized(image, width: width, height: height, resample: resample)
            let id = self.store(resized)
            return self.info(id, resized)
        case "pil.crop":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let left = AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0
            let top = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            let right = AyuGramPluginImaging.int(self.arg(args, 3)) ?? image.width
            let bottom = AyuGramPluginImaging.int(self.arg(args, 4)) ?? image.height
            let width = max(1, right - left)
            let height = max(1, bottom - top)
            guard self.validSize(width, height) else {
                throw self.fail("bad crop box")
            }
            var pixels = [UInt8](repeating: 0, count: width * height * 4)
            if image.mode != "RGBA" && image.mode != "LA" {
                var index = 3
                while index < pixels.count {
                    pixels[index] = 255
                    index += 4
                }
            }
            for y in 0 ..< height {
                let sy = top + y
                if sy < 0 || sy >= image.height {
                    continue
                }
                let x0 = max(0, left)
                let x1 = min(image.width, right)
                if x1 <= x0 {
                    continue
                }
                let source = (sy * image.width + x0) * 4
                let target = (y * width + (x0 - left)) * 4
                let length = (x1 - x0) * 4
                pixels.replaceSubrange(target ..< target + length, with: image.pixels[source ..< source + length])
            }
            let cropped = AyuPILImage(width: width, height: height, mode: image.mode, pixels: pixels)
            let id = self.store(cropped)
            return self.info(id, cropped)
        case "pil.transpose":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let result = self.transposed(image, method: AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0)
            let id = self.store(result)
            return self.info(id, result)
        case "pil.rotate":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let angle = AyuGramPluginImaging.double(self.arg(args, 1)) ?? 0.0
            let expand = (self.arg(args, 2) as? Bool) ?? false
            let fillValue = self.arg(args, 3)
            let resample = AyuGramPluginImaging.int(self.arg(args, 4)) ?? 0
            let result = try self.rotated(image, angle: angle, expand: expand, fill: fillValue, resample: resample)
            let id = self.store(result)
            return self.info(id, result)
        case "pil.convert":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            var mode = self.arg(args, 1) as? String ?? image.mode
            if mode == "P" || mode == "PA" || mode == "RGBX" || mode == "CMYK" || mode == "YCbCr" || mode == "HSV" {
                mode = mode == "PA" ? "RGBA" : (mode == "P" ? image.mode : "RGB")
            }
            if mode == "I" || mode == "F" || mode == "I;16" {
                mode = "L"
            }
            var converted = image
            converted.mode = mode
            converted = AyuGramPluginImaging.normalize(converted)
            let id = self.store(converted)
            return self.info(id, converted)
        case "pil.paste":
            return try self.paste(args)
        case "pil.alphaComposite":
            guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), var target = self.image(id), let source = self.image(self.arg(args, 1)) else {
                throw self.fail("image is closed")
            }
            let dx = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            let dy = AyuGramPluginImaging.int(self.arg(args, 3)) ?? 0
            AyuGramPluginImaging.over(&target, source, dx: dx, dy: dy)
            self.replace(id, target)
            return self.info(id, target)
        case "pil.blend", "pil.composite":
            guard let a = self.image(self.arg(args, 0)), let b = self.image(self.arg(args, 1)), a.width == b.width, a.height == b.height else {
                throw self.fail("images do not match")
            }
            var result = a
            if method == "pil.blend" {
                let alpha = AyuGramPluginImaging.double(self.arg(args, 2)) ?? 0.5
                for index in 0 ..< result.pixels.count {
                    let value = Double(a.pixels[index]) * (1.0 - alpha) + Double(b.pixels[index]) * alpha
                    result.pixels[index] = UInt8(max(0.0, min(255.0, value.rounded())))
                }
            } else {
                guard let mask = self.image(self.arg(args, 2)), mask.width == a.width, mask.height == a.height else {
                    throw self.fail("bad mask")
                }
                let useAlpha = mask.mode == "RGBA" || mask.mode == "LA"
                var index = 0
                while index < result.pixels.count {
                    let m = Int(useAlpha ? mask.pixels[index + 3] : mask.pixels[index])
                    for channel in 0 ..< 4 {
                        result.pixels[index + channel] = UInt8((Int(a.pixels[index + channel]) * m + Int(b.pixels[index + channel]) * (255 - m) + 127) / 255)
                    }
                    index += 4
                }
            }
            let id = self.store(result)
            return self.info(id, result)
        case "pil.putalpha":
            guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), var target = self.image(id) else {
                throw self.fail("image is closed")
            }
            if let mask = self.image(self.arg(args, 1)) {
                guard mask.width == target.width, mask.height == target.height else {
                    throw self.fail("bad mask")
                }
                let useAlpha = mask.mode == "RGBA" || mask.mode == "LA"
                var index = 0
                while index < target.pixels.count {
                    target.pixels[index + 3] = useAlpha ? mask.pixels[index + 3] : mask.pixels[index]
                    index += 4
                }
            } else {
                let value = UInt8(max(0, min(255, AyuGramPluginImaging.int(self.arg(args, 2)) ?? 255)))
                var index = 3
                while index < target.pixels.count {
                    target.pixels[index] = value
                    index += 4
                }
            }
            target.mode = target.mode == "L" || target.mode == "LA" ? "LA" : "RGBA"
            self.replace(id, target)
            return self.info(id, target)
        case "pil.channel":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let channel = max(0, min(3, AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0))
            var result = AyuPILImage(width: image.width, height: image.height, mode: "L", pixels: image.pixels)
            var index = 0
            while index < result.pixels.count {
                let value = image.pixels[index + channel]
                result.pixels[index] = value
                result.pixels[index + 1] = value
                result.pixels[index + 2] = value
                result.pixels[index + 3] = 255
                index += 4
            }
            let id = self.store(result)
            return self.info(id, result)
        case "pil.merge":
            let mode = self.arg(args, 0) as? String ?? "RGB"
            let bands = (self.arg(args, 1) as? [Any] ?? []).compactMap { self.image($0) }
            guard let first = bands.first, bands.allSatisfy({ $0.width == first.width && $0.height == first.height }) else {
                throw self.fail("bands do not match")
            }
            var result = AyuPILImage(width: first.width, height: first.height, mode: mode, pixels: [UInt8](repeating: 255, count: first.pixels.count))
            var index = 0
            while index < result.pixels.count {
                switch mode {
                case "RGBA" where bands.count >= 4:
                    for channel in 0 ..< 4 {
                        result.pixels[index + channel] = bands[channel].pixels[index]
                    }
                case "LA" where bands.count >= 2:
                    result.pixels[index] = bands[0].pixels[index]
                    result.pixels[index + 1] = bands[0].pixels[index]
                    result.pixels[index + 2] = bands[0].pixels[index]
                    result.pixels[index + 3] = bands[1].pixels[index]
                default:
                    for channel in 0 ..< 3 {
                        result.pixels[index + channel] = bands[min(channel, bands.count - 1)].pixels[index]
                    }
                }
                index += 4
            }
            let id = self.store(result)
            return self.info(id, result)
        case "pil.filter":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let result = try self.filtered(image, name: self.arg(args, 1) as? String ?? "", radius: AyuGramPluginImaging.double(self.arg(args, 2)) ?? 2.0, extra: AyuGramPluginImaging.double(self.arg(args, 3)) ?? 150.0)
            let id = self.store(result)
            return self.info(id, result)
        case "pil.enhance":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let result = try self.enhanced(image, kind: self.arg(args, 1) as? String ?? "", factor: AyuGramPluginImaging.double(self.arg(args, 2)) ?? 1.0)
            let id = self.store(result)
            return self.info(id, result)
        case "pil.invert":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            var result = image
            var index = 0
            while index < result.pixels.count {
                result.pixels[index] = 255 - result.pixels[index]
                result.pixels[index + 1] = 255 - result.pixels[index + 1]
                result.pixels[index + 2] = 255 - result.pixels[index + 2]
                index += 4
            }
            let id = self.store(result)
            return self.info(id, result)
        case "pil.getpixel":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let x = AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0
            let y = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            guard x >= 0, y >= 0, x < image.width, y < image.height else {
                throw self.fail("image index out of range")
            }
            let index = (y * image.width + x) * 4
            return Array(image.pixels[index ..< index + 4]).map { Int($0) }
        case "pil.putpixel":
            guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), var image = self.image(id) else {
                throw self.fail("image is closed")
            }
            let x = AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0
            let y = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            guard x >= 0, y >= 0, x < image.width, y < image.height else {
                throw self.fail("image index out of range")
            }
            let color = AyuGramPluginImaging.color(self.arg(args, 3))
            let index = (y * image.width + x) * 4
            for channel in 0 ..< 4 {
                image.pixels[index + channel] = color[channel]
            }
            image = AyuGramPluginImaging.normalizePixel(image, index: index)
            self.replace(id, image)
            return true
        case "pil.tobytes":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let mode = self.arg(args, 1) as? String ?? image.mode
            return AyuGramPluginImaging.rawBytes(image, mode: mode).base64EncodedString()
        case "pil.frombytes":
            let mode = self.arg(args, 0) as? String ?? "RGB"
            let width = AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0
            let height = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
            guard self.validSize(width, height), let data = Data(base64Encoded: self.arg(args, 3) as? String ?? "") else {
                throw self.fail("bad raw data")
            }
            let channels = AyuGramPluginImaging.channels(mode)
            guard data.count >= width * height * channels else {
                throw self.fail("not enough image data")
            }
            var pixels = [UInt8](repeating: 255, count: width * height * 4)
            data.withUnsafeBytes { raw in
                let bytes = raw.bindMemory(to: UInt8.self)
                for pixel in 0 ..< width * height {
                    let source = pixel * channels
                    let target = pixel * 4
                    switch channels {
                    case 1:
                        pixels[target] = bytes[source]
                        pixels[target + 1] = bytes[source]
                        pixels[target + 2] = bytes[source]
                    case 2:
                        pixels[target] = bytes[source]
                        pixels[target + 1] = bytes[source]
                        pixels[target + 2] = bytes[source]
                        pixels[target + 3] = bytes[source + 1]
                    case 3:
                        pixels[target] = bytes[source]
                        pixels[target + 1] = bytes[source + 1]
                        pixels[target + 2] = bytes[source + 2]
                    default:
                        pixels[target] = bytes[source]
                        pixels[target + 1] = bytes[source + 1]
                        pixels[target + 2] = bytes[source + 2]
                        pixels[target + 3] = bytes[source + 3]
                    }
                }
            }
            let image = AyuPILImage(width: width, height: height, mode: mode == "1" ? "L" : mode, pixels: pixels)
            let id = self.store(image)
            return self.info(id, image)
        case "pil.getbbox":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            let alphaOnly = (self.arg(args, 1) as? Bool) ?? true
            var minX = image.width
            var minY = image.height
            var maxX = -1
            var maxY = -1
            let hasAlpha = image.mode == "RGBA" || image.mode == "LA"
            for y in 0 ..< image.height {
                for x in 0 ..< image.width {
                    let index = (y * image.width + x) * 4
                    let visible: Bool
                    if hasAlpha && alphaOnly {
                        visible = image.pixels[index + 3] != 0
                    } else {
                        visible = image.pixels[index] != 0 || image.pixels[index + 1] != 0 || image.pixels[index + 2] != 0 || (hasAlpha && image.pixels[index + 3] != 0)
                    }
                    if visible {
                        minX = min(minX, x)
                        minY = min(minY, y)
                        maxX = max(maxX, x)
                        maxY = max(maxY, y)
                    }
                }
            }
            if maxX < 0 {
                return NSNull()
            }
            return [minX, minY, maxX + 1, maxY + 1]
        case "pil.extrema":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            var low = [255, 255, 255, 255]
            var high = [0, 0, 0, 0]
            var index = 0
            while index < image.pixels.count {
                for channel in 0 ..< 4 {
                    let value = Int(image.pixels[index + channel])
                    low[channel] = min(low[channel], value)
                    high[channel] = max(high[channel], value)
                }
                index += 4
            }
            return [low, high]
        case "pil.histogram":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            var bins = [Int](repeating: 0, count: 1024)
            var index = 0
            while index < image.pixels.count {
                for channel in 0 ..< 4 {
                    bins[channel * 256 + Int(image.pixels[index + channel])] += 1
                }
                index += 4
            }
            return bins
        case "pil.frame":
            return try self.frame(args)
        case "pil.codes":
            guard let image = self.image(self.arg(args, 0)) else {
                throw self.fail("image is closed")
            }
            return try self.codes(image)
        case "pil.draw":
            return try self.draw(args)
        case "pil.canvas":
            return try self.paint(args)
        case "pil.breaks":
            let pieces = try (self.arg(args, 0) as? [Any] ?? []).map { value -> AyuGramPluginGlyphs.Piece in
                guard let run = value as? [Any], run.count >= 3, let text = run[0] as? String, let font = self.font(run[1]) else {
                    throw self.fail("font is not loaded")
                }
                return AyuGramPluginGlyphs.Piece(text: text, font: font.font, spacing: AyuGramPluginImaging.double(run[2]) ?? 0.0, width: run.count > 3 ? AyuGramPluginImaging.double(run[3]) ?? 0.0 : nil)
            }
            return AyuGramPluginGlyphs.breaks(pieces, width: max(1.0, AyuGramPluginImaging.double(self.arg(args, 1)) ?? 1.0))
        case "pil.outline":
            guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), let found = self.paintText(self.arg(args, 1) as? String ?? "", font: id, spacing: 0.0, reach: 1.0) else {
                throw self.fail("font is not loaded")
            }
            return found.shape.items.flatMap { $0.flat }
        case "pil.font":
            return try self.loadFont(args)
        case "pil.textbox":
            guard let font = self.font(self.arg(args, 0)) else {
                throw self.fail("font is not loaded")
            }
            let text = self.arg(args, 1) as? String ?? ""
            let spacing = AyuGramPluginImaging.double(self.arg(args, 2)) ?? 4.0
            let stroke = AyuGramPluginImaging.double(self.arg(args, 3)) ?? 0.0
            let anchor = self.arg(args, 4) as? String ?? "la"
            let layout = self.layoutText(text, font: font.font, spacing: CGFloat(spacing))
            let origin = self.anchorOffset(layout, anchor: anchor, font: font.font)
            let s = CGFloat(stroke)
            let box = [origin.x + layout.inkMinX - s, origin.y + layout.inkTop - s, origin.x + layout.inkMaxX + s, origin.y + layout.inkBottom + s].map { Int(floor($0 + 0.5)) }
            return ["bbox": box, "length": Double(layout.lines.first?.width ?? 0.0), "ascent": Double(CTFontGetAscent(font.font)), "descent": Double(CTFontGetDescent(font.font)), "width": Double(layout.width), "height": Double(layout.height)]
        default:
            throw self.fail("unknown method " + method)
        }
    }

    private func frame(_ args: [Any]) throws -> Any? {
        guard let path = self.arg(args, 0) as? String, AyuGramPythonHost.Configuration.shares(path), FileManager.default.fileExists(atPath: path) else {
            throw self.fail("the video cannot be read")
        }
        let asset = AVURLAsset(url: URL(fileURLWithPath: path))
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        let side = CGFloat(max(16, min(4096, AyuGramPluginImaging.int(self.arg(args, 2)) ?? 4096)))
        generator.maximumSize = CGSize(width: side, height: side)
        let duration = asset.duration.seconds
        var time = max(0.0, AyuGramPluginImaging.double(self.arg(args, 1)) ?? 0.0)
        if duration.isFinite, duration > 0.0 {
            time = min(time, max(0.0, duration - 0.05))
        }
        guard let picture = try? generator.copyCGImage(at: CMTime(seconds: time, preferredTimescale: 600), actualTime: nil), let image = AyuGramPluginImaging.fromCGImage(picture, mode: "RGB") else {
            return NSNull()
        }
        return self.info(self.store(image), image)
    }

    private func codes(_ image: AyuPILImage) throws -> [[String: Any]] {
        var opaque = image
        var index = 0
        while index < opaque.pixels.count {
            let alpha = Int(opaque.pixels[index + 3])
            if alpha < 255 {
                for channel in index ..< index + 3 {
                    opaque.pixels[channel] = UInt8((Int(opaque.pixels[channel]) * alpha + 255 * (255 - alpha)) / 255)
                }
                opaque.pixels[index + 3] = 255
            }
            index += 4
        }
        guard let picture = AyuGramPluginImaging.cgImage(opaque) else {
            throw self.fail("the image cannot be read")
        }
        let request = VNDetectBarcodesRequest()
        try VNImageRequestHandler(cgImage: picture, options: [:]).perform([request])
        return (request.results ?? []).compactMap { found -> [String: Any]? in
            guard let text = found.payloadStringValue else {
                return nil
            }
            let box = found.boundingBox
            let width = CGFloat(image.width)
            let height = CGFloat(image.height)
            let frame = [box.minX * width, (1.0 - box.maxY) * height, box.maxX * width, (1.0 - box.minY) * height].map { Double($0) }
            return ["text": text, "kind": found.symbology.rawValue, "box": frame]
        }
    }

    private static func normalizePixel(_ image: AyuPILImage, index: Int) -> AyuPILImage {
        var result = image
        switch image.mode {
        case "L", "1", "LA":
            let (red, green, blue) = (Int(result.pixels[index]), Int(result.pixels[index + 1]), Int(result.pixels[index + 2]))
            let l = UInt8((red * 299 + green * 587 + blue * 114 + 500) / 1000)
            result.pixels[index] = l
            result.pixels[index + 1] = l
            result.pixels[index + 2] = l
            if image.mode != "LA" {
                result.pixels[index + 3] = 255
            }
        case "RGB":
            result.pixels[index + 3] = 255
        default:
            break
        }
        return result
    }

    private static func channels(_ mode: String) -> Int {
        switch mode {
        case "L", "1", "P":
            return 1
        case "LA":
            return 2
        case "RGB":
            return 3
        default:
            return 4
        }
    }

    private static func rawBytes(_ image: AyuPILImage, mode: String) -> Data {
        let channels = AyuGramPluginImaging.channels(mode)
        var output = Data(count: image.width * image.height * channels)
        output.withUnsafeMutableBytes { raw in
            let bytes = raw.bindMemory(to: UInt8.self)
            for pixel in 0 ..< image.width * image.height {
                let source = pixel * 4
                let target = pixel * channels
                switch channels {
                case 1:
                    bytes[target] = image.pixels[source]
                case 2:
                    bytes[target] = image.pixels[source]
                    bytes[target + 1] = image.pixels[source + 3]
                case 3:
                    bytes[target] = image.pixels[source]
                    bytes[target + 1] = image.pixels[source + 1]
                    bytes[target + 2] = image.pixels[source + 2]
                default:
                    bytes[target] = image.pixels[source]
                    bytes[target + 1] = image.pixels[source + 1]
                    bytes[target + 2] = image.pixels[source + 2]
                    bytes[target + 3] = image.pixels[source + 3]
                }
            }
        }
        return output
    }

    private func decode(_ args: [Any]) throws -> Any? {
        guard let text = self.arg(args, 0) as? String, let data = Data(base64Encoded: text), let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0 else {
            throw self.fail("cannot identify image file")
        }
        let frame = max(0, min(CGImageSourceGetCount(source) - 1, AyuGramPluginImaging.int(self.arg(args, 1)) ?? 0))
        let options: [CFString: Any] = [kCGImageSourceShouldCache: false]
        guard let cg = CGImageSourceCreateImageAtIndex(source, frame, options as CFDictionary) else {
            throw self.fail("cannot identify image file")
        }
        guard cg.width <= self.maxSide, cg.height <= self.maxSide else {
            throw self.fail("image is too large")
        }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, frame, nil) as? [CFString: Any] ?? [:]
        var mode = "RGB"
        switch cg.alphaInfo {
        case .first, .last, .premultipliedFirst, .premultipliedLast, .alphaOnly:
            mode = "RGBA"
        default:
            mode = "RGB"
        }
        if cg.colorSpace?.model == .monochrome {
            mode = mode == "RGBA" ? "LA" : "L"
        }
        guard var image = AyuGramPluginImaging.fromCGImage(cg, mode: mode) else {
            throw self.fail("cannot decode image")
        }
        image = AyuGramPluginImaging.normalize(image)
        var format = "PNG"
        if let type = CGImageSourceGetType(source) as String? {
            switch type {
            case UTType.jpeg.identifier:
                format = "JPEG"
            case UTType.gif.identifier:
                format = "GIF"
            case UTType.webP.identifier:
                format = "WEBP"
            case UTType.heic.identifier, UTType.heif.identifier:
                format = "HEIF"
            case UTType.bmp.identifier:
                format = "BMP"
            case UTType.tiff.identifier:
                format = "TIFF"
            case UTType.ico.identifier:
                format = "ICO"
            default:
                format = "PNG"
            }
        }
        let orientation = (properties[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1
        let id = self.store(image)
        return self.info(id, image, extra: ["format": format, "frames": CGImageSourceGetCount(source), "orientation": orientation])
    }

    private func encode(_ args: [Any]) throws -> Any? {
        guard let image = self.image(self.arg(args, 0)) else {
            throw self.fail("image is closed")
        }
        var format = (self.arg(args, 1) as? String ?? "PNG").uppercased()
        let quality = AyuGramPluginImaging.double(self.arg(args, 2)) ?? 75.0
        if format == "JPG" {
            format = "JPEG"
        }
        var prepared = image
        if format == "JPEG" || format == "BMP" {
            var index = 0
            while index < prepared.pixels.count {
                let alpha = Int(prepared.pixels[index + 3])
                if alpha < 255 {
                    for channel in 0 ..< 3 {
                        prepared.pixels[index + channel] = UInt8((Int(prepared.pixels[index + channel]) * alpha + 255 * (255 - alpha) + 127) / 255)
                    }
                    prepared.pixels[index + 3] = 255
                }
                index += 4
            }
        }
        guard let cg = AyuGramPluginImaging.cgImage(prepared) else {
            throw self.fail("cannot encode image")
        }
        let candidates: [(String, UTType)]
        switch format {
        case "JPEG":
            candidates = [("JPEG", .jpeg)]
        case "GIF":
            candidates = [("GIF", .gif), ("PNG", .png)]
        case "BMP":
            candidates = [("BMP", .bmp), ("PNG", .png)]
        case "TIFF":
            candidates = [("TIFF", .tiff), ("PNG", .png)]
        case "HEIC", "HEIF":
            candidates = [("HEIF", .heic), ("JPEG", .jpeg)]
        case "WEBP":
            candidates = [("WEBP", .webP), ("PNG", .png)]
        case "ICO":
            candidates = [("ICO", .ico), ("PNG", .png)]
        default:
            candidates = [("PNG", .png)]
        }
        for (name, type) in candidates {
            let output = NSMutableData()
            guard let destination = CGImageDestinationCreateWithData(output as CFMutableData, type.identifier as CFString, 1, nil) else {
                continue
            }
            var properties: [CFString: Any] = [:]
            if name == "JPEG" || name == "HEIF" || name == "WEBP" {
                properties[kCGImageDestinationLossyCompressionQuality] = max(0.01, min(1.0, quality / 100.0))
            }
            CGImageDestinationAddImage(destination, cg, properties as CFDictionary)
            if CGImageDestinationFinalize(destination) {
                return ["data": (output as Data).base64EncodedString(), "format": name]
            }
        }
        throw self.fail("cannot encode image as " + format)
    }

    private func resized(_ image: AyuPILImage, width: Int, height: Int, resample: Int) throws -> AyuPILImage {
        if width == image.width && height == image.height {
            return image
        }
        guard let cg = AyuGramPluginImaging.cgImage(image) else {
            throw self.fail("cannot resize image")
        }
        guard let pixels = AyuGramPluginImaging.render(width: width, height: height, flipped: false, { context in
            context.interpolationQuality = resample == 0 ? .none : (resample == 2 ? .medium : .high)
            context.draw(cg, in: CGRect(x: 0, y: 0, width: width, height: height))
        }) else {
            throw self.fail("cannot resize image")
        }
        return AyuGramPluginImaging.normalize(AyuPILImage(width: width, height: height, mode: image.mode, pixels: pixels))
    }

    private func transposed(_ image: AyuPILImage, method: Int) -> AyuPILImage {
        let swap = method == 2 || method == 4 || method == 5 || method == 6
        let width = swap ? image.height : image.width
        let height = swap ? image.width : image.height
        var pixels = [UInt8](repeating: 0, count: image.pixels.count)
        for y in 0 ..< image.height {
            for x in 0 ..< image.width {
                let tx: Int
                let ty: Int
                switch method {
                case 0:
                    tx = image.width - 1 - x
                    ty = y
                case 1:
                    tx = x
                    ty = image.height - 1 - y
                case 2:
                    tx = y
                    ty = image.width - 1 - x
                case 3:
                    tx = image.width - 1 - x
                    ty = image.height - 1 - y
                case 4:
                    tx = image.height - 1 - y
                    ty = x
                case 5:
                    tx = y
                    ty = x
                default:
                    tx = image.height - 1 - y
                    ty = image.width - 1 - x
                }
                let source = (y * image.width + x) * 4
                let target = (ty * width + tx) * 4
                pixels[target] = image.pixels[source]
                pixels[target + 1] = image.pixels[source + 1]
                pixels[target + 2] = image.pixels[source + 2]
                pixels[target + 3] = image.pixels[source + 3]
            }
        }
        return AyuPILImage(width: width, height: height, mode: image.mode, pixels: pixels)
    }

    private func rotated(_ image: AyuPILImage, angle: Double, expand: Bool, fill: Any?, resample: Int) throws -> AyuPILImage {
        let normalized = angle.truncatingRemainder(dividingBy: 360.0)
        let radians = CGFloat(normalized * Double.pi / 180.0)
        var width = image.width
        var height = image.height
        if expand {
            let w = CGFloat(image.width)
            let h = CGFloat(image.height)
            let c = abs(cos(radians))
            let s = abs(sin(radians))
            width = Int(ceil(w * c + h * s - 0.0001))
            height = Int(ceil(w * s + h * c - 0.0001))
        }
        guard self.validSize(width, height), let cg = AyuGramPluginImaging.cgImage(image) else {
            throw self.fail("cannot rotate image")
        }
        var background: [UInt8] = image.mode == "RGBA" || image.mode == "LA" ? [0, 0, 0, 0] : [0, 0, 0, 255]
        if let fill, !(fill is NSNull) {
            background = AyuGramPluginImaging.color(fill)
        }
        guard let pixels = AyuGramPluginImaging.render(width: width, height: height, flipped: false, { context in
            context.setFillColor(AyuGramPluginImaging.cgColor(background))
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
            context.interpolationQuality = resample == 0 ? .none : .high
            context.translateBy(x: CGFloat(width) / 2.0, y: CGFloat(height) / 2.0)
            context.rotate(by: radians)
            context.setBlendMode(.copy)
            let rect = CGRect(x: -CGFloat(image.width) / 2.0, y: -CGFloat(image.height) / 2.0, width: CGFloat(image.width), height: CGFloat(image.height))
            context.clip(to: rect)
            context.setBlendMode(.normal)
            context.setFillColor(AyuGramPluginImaging.cgColor([0, 0, 0, 0]))
            context.setBlendMode(.copy)
            context.fill(rect)
            context.draw(cg, in: rect)
        }) else {
            throw self.fail("cannot rotate image")
        }
        return AyuGramPluginImaging.normalize(AyuPILImage(width: width, height: height, mode: image.mode, pixels: pixels))
    }

    private static func over(_ target: inout AyuPILImage, _ source: AyuPILImage, dx: Int, dy: Int) {
        for y in 0 ..< source.height {
            let ty = y + dy
            if ty < 0 || ty >= target.height {
                continue
            }
            for x in 0 ..< source.width {
                let tx = x + dx
                if tx < 0 || tx >= target.width {
                    continue
                }
                let s = (y * source.width + x) * 4
                let t = (ty * target.width + tx) * 4
                let sa = Double(source.pixels[s + 3]) / 255.0
                if sa <= 0.0 {
                    continue
                }
                let ta = Double(target.pixels[t + 3]) / 255.0
                let oa = sa + ta * (1.0 - sa)
                for channel in 0 ..< 3 {
                    let sc = Double(source.pixels[s + channel])
                    let tc = Double(target.pixels[t + channel])
                    let value = oa > 0.0 ? (sc * sa + tc * ta * (1.0 - sa)) / oa : 0.0
                    target.pixels[t + channel] = UInt8(max(0.0, min(255.0, value.rounded())))
                }
                target.pixels[t + 3] = UInt8(max(0.0, min(255.0, (oa * 255.0).rounded())))
            }
        }
    }

    private func paste(_ args: [Any]) throws -> Any? {
        guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), var target = self.image(id) else {
            throw self.fail("image is closed")
        }
        let dx = AyuGramPluginImaging.int(self.arg(args, 2)) ?? 0
        let dy = AyuGramPluginImaging.int(self.arg(args, 3)) ?? 0
        let mask = self.image(self.arg(args, 4))
        var source: AyuPILImage
        if let image = self.image(self.arg(args, 1)) {
            source = image
        } else {
            let width = max(1, AyuGramPluginImaging.int(self.arg(args, 5)) ?? (mask?.width ?? target.width))
            let height = max(1, AyuGramPluginImaging.int(self.arg(args, 6)) ?? (mask?.height ?? target.height))
            let color = AyuGramPluginImaging.color(self.arg(args, 1))
            var pixels = [UInt8](repeating: 0, count: width * height * 4)
            var index = 0
            while index < pixels.count {
                pixels[index] = color[0]
                pixels[index + 1] = color[1]
                pixels[index + 2] = color[2]
                pixels[index + 3] = color[3]
                index += 4
            }
            source = AyuPILImage(width: width, height: height, mode: "RGBA", pixels: pixels)
        }
        let maskAlpha = mask.map { $0.mode == "RGBA" || $0.mode == "LA" } ?? false
        for y in 0 ..< source.height {
            let ty = y + dy
            if ty < 0 || ty >= target.height {
                continue
            }
            for x in 0 ..< source.width {
                let tx = x + dx
                if tx < 0 || tx >= target.width {
                    continue
                }
                let s = (y * source.width + x) * 4
                let t = (ty * target.width + tx) * 4
                if let mask {
                    if x >= mask.width || y >= mask.height {
                        continue
                    }
                    let m = (y * mask.width + x) * 4
                    let weight = Int(maskAlpha ? mask.pixels[m + 3] : mask.pixels[m])
                    if weight == 0 {
                        continue
                    }
                    for channel in 0 ..< 4 {
                        target.pixels[t + channel] = UInt8((Int(source.pixels[s + channel]) * weight + Int(target.pixels[t + channel]) * (255 - weight) + 127) / 255)
                    }
                } else {
                    target.pixels[t] = source.pixels[s]
                    target.pixels[t + 1] = source.pixels[s + 1]
                    target.pixels[t + 2] = source.pixels[s + 2]
                    target.pixels[t + 3] = source.pixels[s + 3]
                }
            }
        }
        target = AyuGramPluginImaging.normalize(target)
        self.replace(id, target)
        return self.info(id, target)
    }

    private func filtered(_ image: AyuPILImage, name: String, radius: Double, extra: Double) throws -> AyuPILImage {
        guard let cg = AyuGramPluginImaging.cgImage(image) else {
            throw self.fail("cannot filter image")
        }
        let input = CIImage(cgImage: cg)
        let extent = input.extent
        var output: CIImage?
        switch name {
        case "GaussianBlur", "BoxBlur", "BLUR", "SMOOTH", "SMOOTH_MORE":
            var r = radius
            if name == "BLUR" {
                r = 2.0
            } else if name == "SMOOTH" {
                r = 0.6
            } else if name == "SMOOTH_MORE" {
                r = 1.0
            }
            let filterName = name == "BoxBlur" ? "CIBoxBlur" : "CIGaussianBlur"
            output = input.clampedToExtent().applyingFilter(filterName, parameters: [kCIInputRadiusKey: name == "BoxBlur" ? max(1.0, r * 2.0 + 1.0) : max(0.0, r)]).cropped(to: extent)
        case "SHARPEN", "DETAIL", "EDGE_ENHANCE", "EDGE_ENHANCE_MORE":
            let sharpness = name == "EDGE_ENHANCE_MORE" ? 1.6 : (name == "DETAIL" ? 0.5 : 0.9)
            output = input.applyingFilter("CISharpenLuminance", parameters: [kCIInputSharpnessKey: sharpness]).cropped(to: extent)
        case "UnsharpMask":
            output = input.clampedToExtent().applyingFilter("CIUnsharpMask", parameters: [kCIInputRadiusKey: radius, kCIInputIntensityKey: extra / 100.0]).cropped(to: extent)
        case "FIND_EDGES", "CONTOUR":
            var edges = input.applyingFilter("CIEdges", parameters: [kCIInputIntensityKey: 1.0])
            if name == "CONTOUR" {
                edges = edges.applyingFilter("CIColorInvert")
            }
            output = edges.cropped(to: extent)
        case "EMBOSS":
            output = input.applyingFilter("CIColorControls", parameters: [kCIInputSaturationKey: 0.0]).applyingFilter("CISharpenLuminance", parameters: [kCIInputSharpnessKey: 2.0]).cropped(to: extent)
        case "MedianFilter", "ModeFilter", "RankFilter":
            output = input.applyingFilter("CIMedianFilter").cropped(to: extent)
        case "MinFilter":
            output = input.clampedToExtent().applyingFilter("CIMorphologyMinimum", parameters: [kCIInputRadiusKey: max(0.0, radius)]).cropped(to: extent)
        case "MaxFilter":
            output = input.clampedToExtent().applyingFilter("CIMorphologyMaximum", parameters: [kCIInputRadiusKey: max(0.0, radius)]).cropped(to: extent)
        default:
            return image
        }
        guard let output, let rendered = self.ciContext.createCGImage(output, from: extent), var result = AyuGramPluginImaging.fromCGImage(rendered, mode: image.mode) else {
            throw self.fail("cannot filter image")
        }
        result = AyuGramPluginImaging.normalize(result)
        return result
    }

    private func enhanced(_ image: AyuPILImage, kind: String, factor: Double) throws -> AyuPILImage {
        var degenerate = image
        switch kind {
        case "Brightness":
            var index = 0
            while index < degenerate.pixels.count {
                degenerate.pixels[index] = 0
                degenerate.pixels[index + 1] = 0
                degenerate.pixels[index + 2] = 0
                index += 4
            }
        case "Contrast":
            var total = 0
            var index = 0
            while index < image.pixels.count {
                total += (Int(image.pixels[index]) * 299 + Int(image.pixels[index + 1]) * 587 + Int(image.pixels[index + 2]) * 114) / 1000
                index += 4
            }
            let mean = UInt8(max(0, min(255, Int((Double(total) / Double(max(1, image.width * image.height))).rounded()))))
            index = 0
            while index < degenerate.pixels.count {
                degenerate.pixels[index] = mean
                degenerate.pixels[index + 1] = mean
                degenerate.pixels[index + 2] = mean
                index += 4
            }
        case "Color":
            var gray = image
            gray.mode = "LA"
            gray = AyuGramPluginImaging.normalize(gray)
            degenerate = gray
            degenerate.mode = image.mode
        case "Sharpness":
            degenerate = try self.filtered(image, name: "SMOOTH", radius: 0.6, extra: 0.0)
        default:
            return image
        }
        var result = image
        var index = 0
        while index < result.pixels.count {
            for channel in 0 ..< 3 {
                let value = Double(degenerate.pixels[index + channel]) * (1.0 - factor) + Double(image.pixels[index + channel]) * factor
                result.pixels[index + channel] = UInt8(max(0.0, min(255.0, value.rounded())))
            }
            index += 4
        }
        return result
    }

    private func font(_ value: Any?) -> AyuPILFont? {
        guard let id = AyuGramPluginImaging.int(value) else {
            return nil
        }
        self.lock.lock()
        defer { self.lock.unlock() }
        return self.fonts[id]
    }

    private func loadFont(_ args: [Any]) throws -> Any? {
        let size = CGFloat(max(1.0, min(1000.0, AyuGramPluginImaging.double(self.arg(args, 1)) ?? 10.0)))
        let spec = self.arg(args, 0) as? [String: Any] ?? [:]
        let font: CTFont
        if let text = spec["data"] as? String, !text.isEmpty {
            let key = spec["key"] as? String ?? String(text.prefix(64)) + "\(text.count)"
            self.lock.lock()
            let cached = self.fontData[key]
            self.lock.unlock()
            var cgFont = cached
            if cgFont == nil {
                guard let data = Data(base64Encoded: text), let provider = CGDataProvider(data: data as CFData), let created = CGFont(provider) else {
                    throw self.fail("cannot open resource")
                }
                cgFont = created
                self.lock.lock()
                self.fontData[key] = created
                self.lock.unlock()
            }
            guard let cgFont else {
                throw self.fail("cannot open resource")
            }
            font = CTFontCreateWithGraphicsFont(cgFont, size, nil, nil)
        } else if let weight = spec["weight"] as? String {
            font = AyuGramPluginTextStyle.font(size, AyuGramPluginTextStyle.weight(weight), italic: (spec["italic"] as? NSNumber)?.boolValue ?? false, family: spec["family"] as? String ?? "") as CTFont
        } else {
            let name = (spec["name"] as? String ?? "").lowercased()
            let bold = name.contains("bold") || name.contains("bd")
            let weight: UIFont.Weight = bold ? .bold : .regular
            var ui = UIFont.systemFont(ofSize: size, weight: weight)
            if name.contains("mono") || name.contains("courier") || name.contains("consola") {
                ui = UIFont.monospacedSystemFont(ofSize: size, weight: weight)
            } else if name.contains("serif") && !name.contains("sans") || name.contains("times") || name.contains("georgia") {
                if let descriptor = ui.fontDescriptor.withDesign(.serif) {
                    ui = UIFont(descriptor: descriptor, size: size)
                }
            } else if name.contains("emoji") {
                ui = UIFont(name: "AppleColorEmoji", size: size) ?? ui
            } else if !name.isEmpty, let named = UIFont(name: spec["name"] as? String ?? "", size: size) {
                ui = named
            }
            font = ui as CTFont
        }
        self.lock.lock()
        let id = self.nextId
        self.nextId += 1
        self.fonts[id] = AyuPILFont(font: font)
        self.lock.unlock()
        return ["id": id, "ascent": Double(CTFontGetAscent(font)), "descent": Double(CTFontGetDescent(font)), "name": CTFontCopyFamilyName(font) as String]
    }

    private struct TextLine {
        let line: CTLine
        let width: CGFloat
        let inkMinX: CGFloat
        let inkMaxX: CGFloat
    }

    private struct TextLayout {
        let lines: [TextLine]
        let lineHeight: CGFloat
        let spacing: CGFloat
        let ascent: CGFloat
        let descent: CGFloat
        let width: CGFloat
        let height: CGFloat
        let inkMinX: CGFloat
        let inkMaxX: CGFloat
        let inkTop: CGFloat
        let inkBottom: CGFloat
    }

    private func layoutText(_ text: String, font: CTFont, spacing: CGFloat) -> TextLayout {
        let ascent = CTFontGetAscent(font)
        let descent = CTFontGetDescent(font)
        let lineHeight = ascent + descent
        var lines: [TextLine] = []
        var inkTop = CGFloat.greatestFiniteMagnitude
        var inkBottom = -CGFloat.greatestFiniteMagnitude
        for (index, part) in text.components(separatedBy: "\n").enumerated() {
            let attributed = NSAttributedString(string: part, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font, NSAttributedString.Key(kCTForegroundColorFromContextAttributeName as String): true])
            let line = CTLineCreateWithAttributedString(attributed)
            let width = CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil))
            let ink = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
            let baseline = CGFloat(index) * (lineHeight + spacing) + ascent
            if !ink.isNull && !ink.isEmpty {
                inkTop = min(inkTop, baseline - ink.maxY)
                inkBottom = max(inkBottom, baseline - ink.minY)
            }
            lines.append(TextLine(line: line, width: width, inkMinX: ink.isNull || ink.isEmpty ? 0.0 : ink.minX, inkMaxX: ink.isNull || ink.isEmpty ? width : ink.maxX))
        }
        let width = lines.map { $0.width }.max() ?? 0.0
        let height = CGFloat(lines.count) * lineHeight + CGFloat(max(0, lines.count - 1)) * spacing
        if inkTop == CGFloat.greatestFiniteMagnitude {
            inkTop = 0.0
            inkBottom = height
        }
        let inkMinX = lines.map { $0.inkMinX }.min() ?? 0.0
        let inkMaxX = lines.map { $0.inkMaxX }.max() ?? width
        return TextLayout(lines: lines, lineHeight: lineHeight, spacing: spacing, ascent: ascent, descent: descent, width: width, height: height, inkMinX: min(0.0, inkMinX), inkMaxX: max(width, inkMaxX), inkTop: inkTop, inkBottom: inkBottom)
    }

    private func anchorOffset(_ layout: TextLayout, anchor: String, font: CTFont) -> CGPoint {
        let chars = Array(anchor.count >= 2 ? anchor : "la")
        var x: CGFloat = 0.0
        switch chars[0] {
        case "m":
            x = -layout.width / 2.0
        case "r":
            x = -layout.width
        default:
            x = 0.0
        }
        var y: CGFloat = 0.0
        switch chars[1] {
        case "t":
            y = -layout.inkTop
        case "m":
            y = -layout.height / 2.0
        case "s":
            y = -layout.ascent
        case "b", "d":
            y = -layout.height
        default:
            y = 0.0
        }
        return CGPoint(x: x, y: y)
    }

    private func paint(_ args: [Any]) throws -> Any? {
        guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), let image = self.image(id), let shot = self.shot(id) else {
            throw self.fail("image is closed")
        }
        var pixels = shot.pixels
        AyuGramPluginPainter.draw(self.arg(args, 1) as? [Any] ?? [], on: &pixels, source: self)
        let result = AyuGramPluginImaging.normalize(AyuPILImage(width: image.width, height: image.height, mode: image.mode, pixels: pixels.straight()))
        self.replace(id, result)
        if image.mode == "RGBA" {
            self.lock.lock()
            self.shots[id] = AyuGramPluginShot(width: image.width, height: image.height, bytes: result.pixels, pixels: pixels)
            self.lock.unlock()
        }
        return true
    }

    private func draw(_ args: [Any]) throws -> Any? {
        guard let id = AyuGramPluginImaging.int(self.arg(args, 0)), let image = self.image(id) else {
            throw self.fail("image is closed")
        }
        let operations = self.arg(args, 1) as? [[String: Any]] ?? []
        guard let cg = AyuGramPluginImaging.cgImage(image) else {
            throw self.fail("cannot draw")
        }
        var failure: String?
        guard let pixels = AyuGramPluginImaging.render(width: image.width, height: image.height, flipped: true, { context in
            context.saveGState()
            context.translateBy(x: 0.0, y: CGFloat(image.height))
            context.scaleBy(x: 1.0, y: -1.0)
            context.draw(cg, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
            context.restoreGState()
            for operation in operations {
                if let error = self.apply(operation, context: context) {
                    failure = error
                }
            }
        }) else {
            throw self.fail("cannot draw")
        }
        if let failure {
            throw self.fail(failure)
        }
        let result = AyuGramPluginImaging.normalize(AyuPILImage(width: image.width, height: image.height, mode: image.mode, pixels: pixels))
        self.replace(id, result)
        return true
    }

    private static func points(_ value: Any?) -> [CGPoint] {
        guard let list = value as? [Any] else {
            return []
        }
        var numbers: [CGFloat] = []
        for item in list {
            if let pair = item as? [Any] {
                for element in pair {
                    numbers.append(CGFloat(AyuGramPluginImaging.double(element) ?? 0.0))
                }
            } else {
                numbers.append(CGFloat(AyuGramPluginImaging.double(item) ?? 0.0))
            }
        }
        var points: [CGPoint] = []
        var index = 0
        while index + 1 < numbers.count {
            points.append(CGPoint(x: numbers[index], y: numbers[index + 1]))
            index += 2
        }
        return points
    }

    private static func box(_ value: Any?) -> CGRect? {
        let points = AyuGramPluginImaging.points(value)
        guard points.count >= 2 else {
            return nil
        }
        let x0 = min(points[0].x, points[1].x)
        let y0 = min(points[0].y, points[1].y)
        let x1 = max(points[0].x, points[1].x)
        let y1 = max(points[0].y, points[1].y)
        return CGRect(x: x0, y: y0, width: x1 - x0 + 1.0, height: y1 - y0 + 1.0)
    }

    private func apply(_ operation: [String: Any], context: CGContext) -> String? {
        let kind = operation["op"] as? String ?? ""
        let fill = operation["fill"].flatMap { $0 is NSNull ? nil : AyuGramPluginImaging.color($0) }
        let outline = operation["outline"].flatMap { $0 is NSNull ? nil : AyuGramPluginImaging.color($0) }
        let width = CGFloat(max(0.0, AyuGramPluginImaging.double(operation["width"]) ?? 1.0))
        context.saveGState()
        defer { context.restoreGState() }
        context.setLineJoin(.miter)
        context.setLineCap(.butt)
        switch kind {
        case "rectangle", "rounded_rectangle", "ellipse":
            guard let rect = AyuGramPluginImaging.box(operation["xy"]) else {
                return "bad coordinates"
            }
            let radius = CGFloat(max(0.0, AyuGramPluginImaging.double(operation["radius"]) ?? 0.0))
            let pathFor: (CGRect) -> CGPath = { box in
                if kind == "ellipse" {
                    return CGPath(ellipseIn: box, transform: nil)
                }
                if kind == "rounded_rectangle" && radius > 0.0 {
                    let r = min(radius, box.width / 2.0, box.height / 2.0)
                    return CGPath(roundedRect: box, cornerWidth: r, cornerHeight: r, transform: nil)
                }
                return CGPath(rect: box, transform: nil)
            }
            if let fill {
                context.setFillColor(AyuGramPluginImaging.cgColor(fill))
                context.addPath(pathFor(rect))
                context.fillPath()
            }
            if let outline, width > 0.0 {
                context.setStrokeColor(AyuGramPluginImaging.cgColor(outline))
                context.setLineWidth(width)
                context.addPath(pathFor(rect.insetBy(dx: width / 2.0, dy: width / 2.0)))
                context.strokePath()
            }
        case "line":
            let points = AyuGramPluginImaging.points(operation["xy"])
            guard points.count >= 2, let color = fill ?? outline else {
                return nil
            }
            context.setStrokeColor(AyuGramPluginImaging.cgColor(color))
            context.setLineWidth(max(1.0, width))
            if (operation["joint"] as? String) == "curve" {
                context.setLineJoin(.round)
            }
            let offset: CGFloat = width.truncatingRemainder(dividingBy: 2.0) == 1.0 ? 0.5 : 0.0
            context.addLines(between: points.map { CGPoint(x: $0.x + offset, y: $0.y + offset) })
            context.strokePath()
        case "polygon":
            let points = AyuGramPluginImaging.points(operation["xy"])
            guard points.count >= 3 else {
                return nil
            }
            let path = CGMutablePath()
            path.addLines(between: points)
            path.closeSubpath()
            if let fill {
                context.setFillColor(AyuGramPluginImaging.cgColor(fill))
                context.addPath(path)
                context.fillPath()
            }
            if let outline, width > 0.0 {
                context.setStrokeColor(AyuGramPluginImaging.cgColor(outline))
                context.setLineWidth(width)
                context.addPath(path)
                context.strokePath()
            }
        case "arc", "chord", "pieslice":
            guard let rect = AyuGramPluginImaging.box(operation["xy"]) else {
                return "bad coordinates"
            }
            let start = CGFloat((AyuGramPluginImaging.double(operation["start"]) ?? 0.0) * Double.pi / 180.0)
            let end = CGFloat((AyuGramPluginImaging.double(operation["end"]) ?? 360.0) * Double.pi / 180.0)
            let path = CGMutablePath()
            let center = CGPoint(x: rect.midX, y: rect.midY)
            let transform = CGAffineTransform(translationX: center.x, y: center.y).scaledBy(x: rect.width / 2.0, y: rect.height / 2.0)
            if kind == "pieslice" {
                path.move(to: .zero, transform: transform)
            }
            path.addArc(center: .zero, radius: 1.0, startAngle: start, endAngle: end, clockwise: false, transform: transform)
            if kind != "arc" {
                path.closeSubpath()
            }
            if kind != "arc", let fill {
                context.setFillColor(AyuGramPluginImaging.cgColor(fill))
                context.addPath(path)
                context.fillPath()
            }
            if let color = kind == "arc" ? (fill ?? outline) : outline, width > 0.0 {
                context.setStrokeColor(AyuGramPluginImaging.cgColor(color))
                context.setLineWidth(width)
                context.addPath(path)
                context.strokePath()
            }
        case "point":
            guard let color = fill else {
                return nil
            }
            context.setFillColor(AyuGramPluginImaging.cgColor(color))
            for point in AyuGramPluginImaging.points(operation["xy"]) {
                context.fill(CGRect(x: floor(point.x), y: floor(point.y), width: 1.0, height: 1.0))
            }
        case "text":
            guard let font = self.font(operation["font"]) else {
                return "font is not loaded"
            }
            let origin = AyuGramPluginImaging.points(operation["xy"]).first ?? .zero
            let text = operation["text"] as? String ?? ""
            let spacing = CGFloat(AyuGramPluginImaging.double(operation["spacing"]) ?? 4.0)
            let align = operation["align"] as? String ?? "left"
            let anchor = operation["anchor"] as? String ?? "la"
            let strokeWidth = CGFloat(max(0.0, AyuGramPluginImaging.double(operation["stroke_width"]) ?? 0.0))
            let strokeColor = operation["stroke_fill"].flatMap { $0 is NSNull ? nil : AyuGramPluginImaging.color($0) } ?? fill ?? [0, 0, 0, 255]
            let layout = self.layoutText(text, font: font.font, spacing: spacing)
            let offset = self.anchorOffset(layout, anchor: anchor, font: font.font)
            context.textMatrix = CGAffineTransform(scaleX: 1.0, y: -1.0)
            for (index, line) in layout.lines.enumerated() {
                var x = origin.x + offset.x
                switch align {
                case "center":
                    x += (layout.width - line.width) / 2.0
                case "right":
                    x += layout.width - line.width
                default:
                    break
                }
                let baseline = origin.y + offset.y + CGFloat(index) * (layout.lineHeight + layout.spacing) + layout.ascent
                if strokeWidth > 0.0 {
                    context.setTextDrawingMode(.stroke)
                    context.setLineWidth(strokeWidth * 2.0)
                    context.setLineJoin(.round)
                    context.setStrokeColor(AyuGramPluginImaging.cgColor(strokeColor))
                    context.textPosition = CGPoint(x: x, y: baseline)
                    CTLineDraw(line.line, context)
                }
                context.setTextDrawingMode(.fill)
                context.setFillColor(AyuGramPluginImaging.cgColor(fill ?? [0, 0, 0, 255]))
                context.textPosition = CGPoint(x: x, y: baseline)
                CTLineDraw(line.line, context)
            }
        case "bitmap":
            guard let source = self.image(operation["image"]) else {
                return "image is closed"
            }
            let origin = AyuGramPluginImaging.points(operation["xy"]).first ?? .zero
            AyuGramPluginImaging.drawImage(context, source, in: CGRect(x: origin.x, y: origin.y, width: CGFloat(source.width), height: CGFloat(source.height)))
        default:
            return "unknown draw operation " + kind
        }
        return nil
    }
}
