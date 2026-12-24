import Foundation
import UIKit
import CoreText

extension AyuGramPluginPixels {
    private static var space: CGColorSpace {
        return CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
    }

    static func drawn(width: Int, height: Int, _ body: (CGContext) -> Void) -> AyuGramPluginPixels? {
        guard width > 0, height > 0 else {
            return nil
        }
        var pixels = AyuGramPluginPixels(width: width, height: height)
        let isDone = pixels.data.withUnsafeMutableBytes { bytes -> Bool in
            guard let context = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4, space: AyuGramPluginPixels.space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else {
                return false
            }
            body(context)
            return true
        }
        return isDone ? pixels : nil
    }

    func image() -> CGImage? {
        guard self.width > 0, self.height > 0 else {
            return nil
        }
        let swapped = self.data.map { $0 & 0xff00ff00 | $0 >> 16 & 0xff | ($0 & 0xff) << 16 }
        guard let provider = CGDataProvider(data: swapped.withUnsafeBytes { Data($0) } as CFData) else {
            return nil
        }
        let layout = CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
        return CGImage(width: self.width, height: self.height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: self.width * 4, space: AyuGramPluginPixels.space, bitmapInfo: layout, provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }
}

final class AyuGramPluginGlyphs {
    private struct Face: Hashable {
        let font: Int
        let name: String
    }

    private struct Stamp: Hashable {
        let face: Face
        let glyph: CGGlyph
        let side: Int
    }

    struct Piece {
        let text: String
        let font: CTFont
        let spacing: Double
        let width: Double?
    }

    private let lock = NSLock()
    private var outlines: [Face: [CGGlyph: [AyuGramPluginPathItem]]] = [:]
    private var stamps: [Stamp: AyuGramPluginPaintText.Picture] = [:]
    private var total = 0

    func reset() {
        self.lock.lock()
        self.outlines.removeAll()
        self.stamps.removeAll()
        self.total = 0
        self.lock.unlock()
    }

    private static func attributes(_ font: CTFont, _ spacing: Double) -> [NSAttributedString.Key: Any] {
        var values: [NSAttributedString.Key: Any] = [NSAttributedString.Key(kCTFontAttributeName as String): font]
        if spacing != 0.0 {
            values[NSAttributedString.Key(kCTLigatureAttributeName as String)] = 0
        }
        return values
    }

    private static func items(_ path: CGPath) -> [AyuGramPluginPathItem] {
        var items: [AyuGramPluginPathItem] = []
        path.applyWithBlock { element in
            let points = element.pointee.points
            let point: (Int) -> AyuGramPluginPoint = { index in
                return AyuGramPluginPoint(Double(points[index].x), -Double(points[index].y))
            }
            switch element.pointee.type {
            case .moveToPoint:
                items.append(.move(point(0)))
            case .addLineToPoint:
                items.append(.line(point(0)))
            case .addQuadCurveToPoint:
                items.append(.quad(point(0), point(1)))
            case .addCurveToPoint:
                items.append(.cubic(point(0), point(1), point(2)))
            case .closeSubpath:
                items.append(.close)
            @unknown default:
                break
            }
        }
        return items
    }

    private func outline(_ glyph: CGGlyph, _ font: CTFont, _ face: Face) -> [AyuGramPluginPathItem] {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        if let known = self.outlines[face]?[glyph] {
            return known
        }
        let found = CTFontCreatePathForGlyph(font, glyph, nil).map { AyuGramPluginGlyphs.items($0) } ?? []
        if self.total >= 4000 {
            self.outlines.removeAll()
            self.total = 0
        }
        self.outlines[face, default: [:]][glyph] = found
        self.total += 1
        return found
    }

    private func picture(_ glyph: CGGlyph, _ font: CTFont, _ face: Face, _ reach: Double) -> AyuGramPluginPaintText.Picture? {
        var glyph = glyph
        let box = CTFontGetBoundingRectsForGlyphs(font, .horizontal, &glyph, nil, 1)
        let longest = Double(max(box.width, box.height))
        guard box.width > 0.0, box.height > 0.0, longest.isFinite else {
            return nil
        }
        let side = max(8, min(320, Int((longest * reach / 8.0).rounded(.up)) * 8))
        let stamp = Stamp(face: face, glyph: glyph, side: side)
        self.lock.lock()
        let known = self.stamps[stamp]
        self.lock.unlock()
        if let known {
            return known
        }
        let scale = Double(side) / longest
        let width = Int((Double(box.width) * scale).rounded(.up))
        let height = Int((Double(box.height) * scale).rounded(.up))
        guard let pixels = AyuGramPluginPixels.drawn(width: width, height: height, { context in
            context.scaleBy(x: CGFloat(scale), y: CGFloat(scale))
            var origin = CGPoint(x: -box.minX, y: -box.minY)
            CTFontDrawGlyphs(font, &glyph, &origin, 1, context)
        }) else {
            return nil
        }
        let (left, bottom) = (Double(box.minX), -Double(box.minY))
        let found = AyuGramPluginPaintText.Picture(pixels: pixels, low: AyuGramPluginPoint(left, bottom - Double(height) / scale), high: AyuGramPluginPoint(left + Double(width) / scale, bottom))
        self.lock.lock()
        if self.stamps.count >= 240 {
            self.stamps.removeAll()
        }
        self.stamps[stamp] = found
        self.lock.unlock()
        return found
    }

    func text(_ text: String, font: CTFont, key: Int, spacing: Double, reach: Double) -> AyuGramPluginPaintText {
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: AyuGramPluginGlyphs.attributes(font, spacing)))
        var shape = AyuGramPluginShape()
        var pictures: [AyuGramPluginPaintText.Picture] = []
        var passed = spacing / 2.0
        var previous: CFIndex?
        for run in (CTLineGetGlyphRuns(line) as? [CTRun]) ?? [] {
            let count = CTRunGetGlyphCount(run)
            guard count > 0 else {
                continue
            }
            let values = CTRunGetAttributes(run) as NSDictionary
            let own: CTFont = values[kCTFontAttributeName as String].map { $0 as! CTFont } ?? font
            let face = Face(font: key, name: CTFontCopyPostScriptName(own) as String)
            let isColored = CTFontGetSymbolicTraits(own).contains(.traitColorGlyphs)
            var glyphs = [CGGlyph](repeating: 0, count: count)
            var places = [CGPoint](repeating: CGPoint(), count: count)
            var indices = [CFIndex](repeating: 0, count: count)
            CTRunGetGlyphs(run, CFRange(location: 0, length: count), &glyphs)
            CTRunGetPositions(run, CFRange(location: 0, length: count), &places)
            CTRunGetStringIndices(run, CFRange(location: 0, length: count), &indices)
            for index in 0 ..< count {
                if let previous, previous != indices[index] {
                    passed += spacing
                }
                previous = indices[index]
                let origin = AyuGramPluginPoint(Double(places[index].x) + passed, -Double(places[index].y))
                if isColored {
                    if let picture = self.picture(glyphs[index], own, face, reach) {
                        pictures.append(AyuGramPluginPaintText.Picture(pixels: picture.pixels, low: picture.low + origin, high: picture.high + origin))
                    }
                } else {
                    for item in self.outline(glyphs[index], own, face) {
                        shape.items.append(item.moved(origin))
                    }
                }
            }
        }
        let width = CTLineGetTypographicBounds(line, nil, nil, nil) + spacing * Double(text.unicodeScalars.count)
        return AyuGramPluginPaintText(width: width, shape: shape, pictures: pictures)
    }

    private static func delegate(_ width: Double) -> CTRunDelegate? {
        var callbacks = CTRunDelegateCallbacks(version: kCTRunDelegateVersion1, dealloc: { pointer in
            pointer.assumingMemoryBound(to: Double.self).deallocate()
        }, getAscent: { _ -> CGFloat in
            return 0.0
        }, getDescent: { _ -> CGFloat in
            return 0.0
        }, getWidth: { pointer -> CGFloat in
            return CGFloat(pointer.assumingMemoryBound(to: Double.self).pointee)
        })
        let value = UnsafeMutablePointer<Double>.allocate(capacity: 1)
        value.initialize(to: width)
        return CTRunDelegateCreate(&callbacks, value)
    }

    private static func reserved(_ text: String, _ font: CTFont, _ width: Double) -> NSAttributedString {
        let result = NSMutableAttributedString()
        for index in 0 ..< text.utf16.count {
            var values = AyuGramPluginGlyphs.attributes(font, 0.0)
            if let delegate = AyuGramPluginGlyphs.delegate(index == 0 ? width : 0.0) {
                values[NSAttributedString.Key(kCTRunDelegateAttributeName as String)] = delegate
            }
            result.append(NSAttributedString(string: index == 0 ? "\u{fffc}" : "\u{fe0f}", attributes: values))
        }
        return result
    }

    static func breaks(_ pieces: [Piece], width: Double) -> [[Any]] {
        let text = NSMutableAttributedString()
        for piece in pieces {
            if let width = piece.width {
                text.append(AyuGramPluginGlyphs.reserved(piece.text, piece.font, width))
            } else {
                var values = AyuGramPluginGlyphs.attributes(piece.font, piece.spacing)
                if piece.spacing != 0.0 {
                    values[NSAttributedString.Key(kCTKernAttributeName as String)] = piece.spacing
                }
                text.append(NSAttributedString(string: piece.text, attributes: values))
            }
        }
        let typesetter = CTTypesetterCreateWithAttributedString(text)
        var lines: [[Any]] = []
        var start = 0
        while start < text.length {
            let count = max(1, min(text.length - start, CTTypesetterSuggestLineBreak(typesetter, start, width)))
            let line = CTTypesetterCreateLine(typesetter, CFRange(location: start, length: count))
            lines.append([start, start + count, max(0.0, CTLineGetTypographicBounds(line, nil, nil, nil) - CTLineGetTrailingWhitespaceWidth(line))])
            start += count
        }
        return lines
    }

    static func icon(_ name: String, width: Int, height: Int) -> AyuGramPluginPixels? {
        guard width > 0, height > 0, let symbol = AyuGramPluginPictures.symbol(name, size: CGFloat(min(width, height)) * 0.75), symbol.size.width > 0.0, symbol.size.height > 0.0 else {
            return nil
        }
        let image = symbol.withTintColor(.black, renderingMode: .alwaysOriginal)
        let scale = min(1.0, CGFloat(width) / symbol.size.width, CGFloat(height) / symbol.size.height)
        let size = CGSize(width: symbol.size.width * scale, height: symbol.size.height * scale)
        return AyuGramPluginPixels.drawn(width: width, height: height, { context in
            context.translateBy(x: 0.0, y: CGFloat(height))
            context.scaleBy(x: 1.0, y: -1.0)
            UIGraphicsPushContext(context)
            image.draw(in: CGRect(x: (CGFloat(width) - size.width) / 2.0, y: (CGFloat(height) - size.height) / 2.0, width: size.width, height: size.height))
            UIGraphicsPopContext()
        })
    }
}
