import Foundation
import UIKit

public enum AyuGramAdaptiveIcons {
    public static let didChange = Notification.Name("AyuGram.AdaptiveIcons.didChange")

    private static let enabledKey = "ayugram.adaptiveIcons.enabled"
    private static let customKey = "ayugram.adaptiveIcons.custom"
    private static let accentKey = "ayugram.adaptiveIcons.accent"
    private static let lock = NSLock()
    private static var loaded = false
    private static var enabledValue = false
    private static var customValue: UInt32?
    private static var accentValue: UInt32 = 0x0A84FF
    private static var versionValue = 0
    private static var cache: [String: UIImage] = [:]
    private static var cacheVersion = -1

    private static func loadIfNeeded() {
        if loaded {
            return
        }
        loaded = true
        let defaults = UserDefaults.standard
        enabledValue = defaults.bool(forKey: enabledKey)
        if let custom = defaults.object(forKey: customKey) as? NSNumber {
            customValue = UInt32(truncatingIfNeeded: custom.int64Value)
        }
        if let accent = defaults.object(forKey: accentKey) as? NSNumber {
            accentValue = UInt32(truncatingIfNeeded: accent.int64Value)
        }
    }

    private static func notify() {
        if Thread.isMainThread {
            NotificationCenter.default.post(name: didChange, object: nil)
        } else {
            DispatchQueue.main.async {
                NotificationCenter.default.post(name: didChange, object: nil)
            }
        }
    }

    private static func rgb(_ color: UIColor) -> UInt32 {
        var red: CGFloat = 0.0
        var green: CGFloat = 0.0
        var blue: CGFloat = 0.0
        var alpha: CGFloat = 0.0
        if !color.getRed(&red, green: &green, blue: &blue, alpha: &alpha) {
            var white: CGFloat = 0.0
            color.getWhite(&white, alpha: &alpha)
            red = white
            green = white
            blue = white
        }
        let r = UInt32(max(0.0, min(255.0, (red * 255.0).rounded())))
        let g = UInt32(max(0.0, min(255.0, (green * 255.0).rounded())))
        let b = UInt32(max(0.0, min(255.0, (blue * 255.0).rounded())))
        return (r << 16) | (g << 8) | b
    }

    private static func color(_ value: UInt32) -> UIColor {
        return UIColor(red: CGFloat((value >> 16) & 0xFF) / 255.0, green: CGFloat((value >> 8) & 0xFF) / 255.0, blue: CGFloat(value & 0xFF) / 255.0, alpha: 1.0)
    }

    public static var version: Int {
        lock.lock()
        defer { lock.unlock() }
        loadIfNeeded()
        return versionValue
    }

    public static var isEnabled: Bool {
        get {
            lock.lock()
            defer { lock.unlock() }
            loadIfNeeded()
            return enabledValue
        }
        set {
            lock.lock()
            loadIfNeeded()
            let changed = enabledValue != newValue
            enabledValue = newValue
            if changed {
                versionValue += 1
                UserDefaults.standard.set(newValue, forKey: enabledKey)
            }
            lock.unlock()
            if changed {
                notify()
            }
        }
    }

    public static var customColor: UIColor? {
        get {
            lock.lock()
            defer { lock.unlock() }
            loadIfNeeded()
            return customValue.map(color)
        }
        set {
            lock.lock()
            loadIfNeeded()
            let value = newValue.map(rgb)
            let changed = customValue != value
            customValue = value
            if changed {
                if let value {
                    UserDefaults.standard.set(NSNumber(value: Int64(value)), forKey: customKey)
                } else {
                    UserDefaults.standard.removeObject(forKey: customKey)
                }
                if enabledValue {
                    versionValue += 1
                }
            }
            lock.unlock()
            if changed {
                notify()
            }
        }
    }

    public static var accentColor: UIColor {
        lock.lock()
        defer { lock.unlock() }
        loadIfNeeded()
        return color(accentValue)
    }

    public static func updateAccent(_ accent: UIColor) {
        let value = rgb(accent)
        lock.lock()
        loadIfNeeded()
        let changed = accentValue != value
        accentValue = value
        var affected = false
        if changed {
            UserDefaults.standard.set(NSNumber(value: Int64(value)), forKey: accentKey)
            if enabledValue && customValue == nil {
                versionValue += 1
                affected = true
            }
        }
        lock.unlock()
        if affected {
            notify()
        }
    }

    public static var currentColor: UIColor? {
        lock.lock()
        defer { lock.unlock() }
        loadIfNeeded()
        guard enabledValue else {
            return nil
        }
        return color(customValue ?? accentValue)
    }

    public static func resolve(_ original: UIColor) -> UIColor {
        return currentColor ?? original
    }

    public static func resolve(_ original: [UIColor]) -> [UIColor] {
        guard let current = currentColor else {
            return original
        }
        return Array(repeating: current, count: max(1, original.count))
    }

    public static func recolored(_ image: UIImage?, key: String) -> UIImage? {
        guard let image, let target = currentColor else {
            return image
        }
        return cached("recolor." + key) {
            return recolor(image, target: target)
        }
    }

    public static func recolor(_ image: UIImage, target: UIColor) -> UIImage? {
        guard let cgImage = image.cgImage else {
            return image
        }
        let width = cgImage.width
        let height = cgImage.height
        guard width > 2, height > 2 else {
            return image
        }
        let bytesPerRow = width * 4
        var pixels = [UInt8](repeating: 0, count: bytesPerRow * height)
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        let bitmapInfo = CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue
        let drawn: Bool = pixels.withUnsafeMutableBytes { buffer -> Bool in
            guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: bytesPerRow, space: colorSpace, bitmapInfo: bitmapInfo) else {
                return false
            }
            context.draw(cgImage, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        guard drawn else {
            return image
        }
        func sample(_ x: Int, _ y: Int) -> (Double, Double, Double, Double) {
            let index = y * bytesPerRow + x * 4
            let alpha = Double(pixels[index + 3]) / 255.0
            if alpha <= 0.0 {
                return (0.0, 0.0, 0.0, 0.0)
            }
            return (Double(pixels[index]) / 255.0 / alpha, Double(pixels[index + 1]) / 255.0 / alpha, Double(pixels[index + 2]) / 255.0 / alpha, alpha)
        }
        var background = (0.0, 0.0, 0.0)
        var samples = 0.0
        let points = [(width / 2, max(1, height / 14)), (max(1, width / 14), height / 2), (width - 1 - max(1, width / 14), height / 2), (width / 2, height - 1 - max(1, height / 14))]
        for (x, y) in points {
            let value = sample(x, y)
            if value.3 > 0.5 {
                background.0 += value.0
                background.1 += value.1
                background.2 += value.2
                samples += 1.0
            }
        }
        guard samples > 0.0 else {
            return image
        }
        background = (background.0 / samples, background.1 / samples, background.2 / samples)
        let axis = (1.0 - background.0, 1.0 - background.1, 1.0 - background.2)
        let axisLength = axis.0 * axis.0 + axis.1 * axis.1 + axis.2 * axis.2
        var tr: CGFloat = 0.0
        var tg: CGFloat = 0.0
        var tb: CGFloat = 0.0
        var ta: CGFloat = 0.0
        target.getRed(&tr, green: &tg, blue: &tb, alpha: &ta)
        let backgroundLuma = 0.299 * background.0 + 0.587 * background.1 + 0.114 * background.2
        for y in 0 ..< height {
            for x in 0 ..< width {
                let index = y * bytesPerRow + x * 4
                let alpha = Double(pixels[index + 3]) / 255.0
                if alpha <= 0.0 {
                    continue
                }
                let r = Double(pixels[index]) / 255.0 / alpha
                let g = Double(pixels[index + 1]) / 255.0 / alpha
                let b = Double(pixels[index + 2]) / 255.0 / alpha
                var white = 0.0
                if axisLength > 0.0001 {
                    white = ((r - background.0) * axis.0 + (g - background.1) * axis.1 + (b - background.2) * axis.2) / axisLength
                }
                white = max(0.0, min(1.0, white))
                let luma = 0.299 * r + 0.587 * g + 0.114 * b
                let shade = max(0.6, min(1.4, 1.0 + (luma - backgroundLuma) * (1.0 - white)))
                let baseR = min(1.0, Double(tr) * shade)
                let baseG = min(1.0, Double(tg) * shade)
                let baseB = min(1.0, Double(tb) * shade)
                let outR = baseR + (1.0 - baseR) * white
                let outG = baseG + (1.0 - baseG) * white
                let outB = baseB + (1.0 - baseB) * white
                pixels[index] = UInt8(max(0.0, min(255.0, (outR * alpha * 255.0).rounded())))
                pixels[index + 1] = UInt8(max(0.0, min(255.0, (outG * alpha * 255.0).rounded())))
                pixels[index + 2] = UInt8(max(0.0, min(255.0, (outB * alpha * 255.0).rounded())))
            }
        }
        let result: CGImage? = pixels.withUnsafeMutableBytes { buffer -> CGImage? in
            guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: bytesPerRow, space: colorSpace, bitmapInfo: bitmapInfo) else {
                return nil
            }
            return context.makeImage()
        }
        guard let result else {
            return image
        }
        return UIImage(cgImage: result, scale: image.scale, orientation: image.imageOrientation)
    }

    public static func cached(_ key: String, make: () -> UIImage?) -> UIImage? {
        lock.lock()
        loadIfNeeded()
        if cacheVersion != versionValue {
            cache.removeAll()
            cacheVersion = versionValue
        }
        if let image = cache[key] {
            lock.unlock()
            return image
        }
        lock.unlock()
        guard let image = make() else {
            return nil
        }
        lock.lock()
        cache[key] = image
        lock.unlock()
        return image
    }
}
