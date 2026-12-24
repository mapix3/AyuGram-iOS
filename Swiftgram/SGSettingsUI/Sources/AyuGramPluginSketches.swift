import Foundation
import UIKit

final class AyuGramPluginShot: NSObject {
    let width: Int
    let height: Int
    private let bytes: [UInt8]
    private let lock = NSLock()
    private var stored: AyuGramPluginPixels?

    init(width: Int, height: Int, bytes: [UInt8], pixels: AyuGramPluginPixels? = nil) {
        self.width = width
        self.height = height
        self.bytes = bytes
        self.stored = pixels
        super.init()
    }

    var pixels: AyuGramPluginPixels {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        if let stored = self.stored {
            return stored
        }
        let pixels = AyuGramPluginPixels(width: self.width, height: self.height, straight: self.bytes)
        self.stored = pixels
        return pixels
    }

    func image() -> UIImage? {
        self.lock.lock()
        let stored = self.stored
        self.lock.unlock()
        let pixels = stored ?? AyuGramPluginPixels(width: self.width, height: self.height, straight: self.bytes)
        return pixels.image().map { UIImage(cgImage: $0, scale: AyuGramPluginSketch.density, orientation: .up) }
    }
}

final class AyuGramPluginSketch: NSObject, AyuGramPluginPaintSource {
    static let density: CGFloat = 3.0
    private static let limit = 12_000_000.0

    let stamp: Int
    private let commands: [Any]
    private let shots: [Int: AyuGramPluginShot]
    private weak var imaging: AyuGramPluginImaging?

    init(stamp: Int, commands: [Any], shots: [Int: AyuGramPluginShot], imaging: AyuGramPluginImaging) {
        self.stamp = stamp
        self.commands = commands
        self.shots = shots
        self.imaging = imaging
        super.init()
    }

    override func isEqual(_ object: Any?) -> Bool {
        return (object as? AyuGramPluginSketch)?.stamp == self.stamp
    }

    override var hash: Int {
        return self.stamp
    }

    func paintImage(_ identifier: Int) -> AyuGramPluginPixels? {
        return self.shots[identifier]?.pixels
    }

    func paintText(_ text: String, font: Int, spacing: Double, reach: Double) -> AyuGramPluginPaintText? {
        return self.imaging?.paintText(text, font: font, spacing: spacing, reach: reach)
    }

    func paintIcon(_ name: String, width: Int, height: Int) -> AyuGramPluginPixels? {
        return self.imaging?.paintIcon(name, width: width, height: height)
    }

    func image(_ size: CGSize) -> UIImage? {
        let width = (Double(size.width) * Double(AyuGramPluginSketch.density)).rounded()
        let height = (Double(size.height) * Double(AyuGramPluginSketch.density)).rounded()
        guard width >= 1.0, height >= 1.0, width.isFinite, height.isFinite else {
            return nil
        }
        let scale = min(1.0, (AyuGramPluginSketch.limit / (width * height)).squareRoot())
        var pixels = AyuGramPluginPixels(width: max(1, Int(width * scale)), height: max(1, Int(height * scale)))
        AyuGramPluginPainter.draw(self.commands, on: &pixels, matrix: AyuGramPluginMatrix(a: scale, d: scale), source: self)
        return pixels.image().map { UIImage(cgImage: $0, scale: AyuGramPluginSketch.density * CGFloat(scale), orientation: .up) }
    }
}

final class AyuGramPluginDrawing: NSObject {
    let stamp: Int
    let under: AyuGramPluginSketch?
    let over: AyuGramPluginSketch?

    init(stamp: Int, under: AyuGramPluginSketch?, over: AyuGramPluginSketch?) {
        self.stamp = stamp
        self.under = under
        self.over = over
        super.init()
    }

    override func isEqual(_ object: Any?) -> Bool {
        return (object as? AyuGramPluginDrawing)?.stamp == self.stamp
    }

    override var hash: Int {
        return self.stamp
    }
}
