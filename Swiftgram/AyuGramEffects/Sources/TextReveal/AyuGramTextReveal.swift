import Foundation
import UIKit
import SGSimpleSettings

public enum AyuGramTextReveal {
    private static let revealedLimit = 512
    private static let maximumSlices = 48
    private static let tokenKey = "ayuTextRevealToken"

    public static let freshnessInterval: Int32 = 20

    private static var revealedOrder: [UInt32] = []
    private static var revealedIds = Set<UInt32>()

    public static var isActive: Bool {
        return AyuGramEffectsRuntime.settings.activeIncomingTextReveal && AyuGramEffectsRuntime.motionAllowed
    }

    public static func wasRevealed(stableId: UInt32) -> Bool {
        return self.revealedIds.contains(stableId)
    }

    public static func markRevealed(stableId: UInt32) {
        if self.revealedIds.insert(stableId).inserted {
            self.revealedOrder.append(stableId)
            if self.revealedOrder.count > self.revealedLimit {
                let overflow = self.revealedOrder.count - self.revealedLimit
                for id in self.revealedOrder.prefix(overflow) {
                    self.revealedIds.remove(id)
                }
                self.revealedOrder.removeFirst(overflow)
            }
        }
    }

    public static func totalDuration(characters: Int) -> Double {
        return min(1.5, max(0.42, 0.3 + Double(max(1, characters)) * 0.0105))
    }

    @discardableResult
    public static func animate(layer: CALayer, lineRects: [CGRect], text: String, rightToLeft: Bool) -> Bool {
        let bounds = layer.bounds
        guard bounds.width > 1.0, bounds.height > 1.0, layer.mask == nil, layer.opacity > 0.0, layer.superlayer != nil, layer.value(forKey: self.tokenKey) == nil else {
            return false
        }
        let token = UUID().uuidString
        let previousOpacity = layer.opacity
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        layer.setValue(token, forKey: self.tokenKey)
        layer.opacity = 0.0
        CATransaction.commit()
        self.attempt(layer: layer, lineRects: lineRects, text: text, rightToLeft: rightToLeft, token: token, previousOpacity: previousOpacity, remaining: 30)
        return true
    }

    private static func restore(layer: CALayer, token: String, previousOpacity: Float) {
        guard (layer.value(forKey: self.tokenKey) as? String) == token else {
            return
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        layer.setValue(nil, forKey: self.tokenKey)
        if layer.opacity == 0.0 {
            layer.opacity = previousOpacity
        }
        CATransaction.commit()
    }

    private static func attempt(layer: CALayer, lineRects: [CGRect], text: String, rightToLeft: Bool, token: String, previousOpacity: Float, remaining: Int) {
        guard (layer.value(forKey: self.tokenKey) as? String) == token else {
            return
        }
        if layer.contents == nil || layer.superlayer == nil {
            if remaining <= 0 {
                self.restore(layer: layer, token: token, previousOpacity: previousOpacity)
                return
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.016) { [weak layer] in
                guard let layer else {
                    return
                }
                AyuGramTextReveal.attempt(layer: layer, lineRects: lineRects, text: text, rightToLeft: rightToLeft, token: token, previousOpacity: previousOpacity, remaining: remaining - 1)
            }
            return
        }
        if !self.run(layer: layer, lineRects: lineRects, text: text, rightToLeft: rightToLeft, token: token, previousOpacity: previousOpacity) {
            self.restore(layer: layer, token: token, previousOpacity: previousOpacity)
        }
    }

    private static func run(layer: CALayer, lineRects: [CGRect], text: String, rightToLeft: Bool, token: String, previousOpacity: Float) -> Bool {
        let bounds = layer.bounds
        guard bounds.width > 1.0, bounds.height > 1.0, let host = layer.superlayer else {
            return false
        }
        var lines = lineRects.filter { $0.height > 0.0 && $0.width > 0.0 }.sorted { $0.minY < $1.minY }
        if lines.isEmpty {
            lines = [CGRect(origin: CGPoint(), size: bounds.size)]
        }
        var bands: [CGRect] = []
        for index in 0 ..< lines.count {
            let minY: CGFloat = index == 0 ? 0.0 : floor((lines[index - 1].maxY + lines[index].minY) / 2.0)
            let maxY: CGFloat = index == lines.count - 1 ? bounds.height : floor((lines[index].maxY + lines[index + 1].minY) / 2.0)
            if maxY > minY {
                bands.append(CGRect(x: 0.0, y: minY, width: bounds.width, height: maxY - minY))
            }
        }
        if bands.count > self.maximumSlices {
            let head = Array(bands.prefix(self.maximumSlices - 1))
            let tailTop = bands[self.maximumSlices - 1].minY
            bands = head + [CGRect(x: 0.0, y: tailTop, width: bounds.width, height: bounds.height - tailTop)]
        }
        guard !bands.isEmpty else {
            return false
        }

        let scale = layer.contentsScale > 0.0 ? layer.contentsScale : UIScreen.main.scale
        let format = UIGraphicsImageRendererFormat()
        format.scale = scale
        format.opaque = false
        let hiddenOpacity = layer.opacity
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        layer.opacity = previousOpacity
        let snapshot = UIGraphicsImageRenderer(size: bounds.size, format: format).image { context in
            context.cgContext.translateBy(x: -bounds.minX, y: -bounds.minY)
            layer.render(in: context.cgContext)
        }
        layer.opacity = hiddenOpacity
        CATransaction.commit()
        guard let image = snapshot.cgImage else {
            return false
        }

        let total = self.totalDuration(characters: text.count)
        let count = bands.count
        let widths: [CGFloat] = (0 ..< count).map { index in
            index < lines.count ? max(24.0, lines[index].width) : max(24.0, bounds.width)
        }
        let totalWidth = max(1.0, widths.reduce(0.0, +))
        var starts: [Double] = []
        var durations: [Double] = []
        var cursor = 0.0
        for index in 0 ..< count {
            let share = Double(widths[index] / totalWidth)
            let duration = max(0.12, total * share)
            starts.append(cursor)
            durations.append(duration)
            cursor += duration * 0.9
        }
        let finishTime = (starts.last ?? 0.0) + (durations.last ?? total)

        let container = CALayer()
        container.bounds = bounds
        container.anchorPoint = layer.anchorPoint
        container.position = layer.position
        container.transform = layer.transform
        container.zPosition = layer.zPosition

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let now = host.convertTime(CACurrentMediaTime(), from: nil)
        for (index, band) in bands.enumerated() {
            let lineDuration = durations[index]
            let edge: CGFloat = min(0.35, 28.0 / max(1.0, band.width))
            let slice = CALayer()
            slice.frame = band
            slice.contents = image
            slice.contentsScale = scale
            slice.contentsGravity = .resize
            slice.contentsRect = CGRect(x: 0.0, y: (band.minY - bounds.minY) / bounds.height, width: 1.0, height: band.height / bounds.height)

            let sweep = CAGradientLayer()
            sweep.frame = CGRect(origin: CGPoint(), size: band.size)
            sweep.colors = [UIColor.black.cgColor, UIColor.clear.cgColor]
            sweep.startPoint = rightToLeft ? CGPoint(x: 1.0, y: 0.5) : CGPoint(x: 0.0, y: 0.5)
            sweep.endPoint = rightToLeft ? CGPoint(x: 0.0, y: 0.5) : CGPoint(x: 1.0, y: 0.5)
            let finalLocations: [NSNumber] = [1.0 as NSNumber, NSNumber(value: Double(1.0 + edge))]
            sweep.locations = finalLocations
            slice.mask = sweep

            let begin = now + starts[index]
            let rise = min(6.0, max(3.0, band.height * 0.25))

            let position = CABasicAnimation(keyPath: "position.y")
            position.fromValue = NSNumber(value: Double(band.midY + rise))
            position.toValue = NSNumber(value: Double(band.midY))
            position.duration = min(0.32, lineDuration)
            position.beginTime = begin
            position.fillMode = .backwards
            position.timingFunction = CAMediaTimingFunction(controlPoints: 0.2, 0.9, 0.3, 1.0)
            slice.add(position, forKey: "ayuRevealRise")

            let opacity = CABasicAnimation(keyPath: "opacity")
            opacity.fromValue = 0.0 as NSNumber
            opacity.toValue = 1.0 as NSNumber
            opacity.duration = min(0.18, lineDuration * 0.5)
            opacity.beginTime = begin
            opacity.fillMode = .backwards
            opacity.timingFunction = CAMediaTimingFunction(name: .easeOut)
            slice.add(opacity, forKey: "ayuRevealFade")

            let locations = CABasicAnimation(keyPath: "locations")
            locations.fromValue = [NSNumber(value: Double(-edge)), 0.0 as NSNumber]
            locations.toValue = finalLocations
            locations.duration = lineDuration
            locations.beginTime = begin
            locations.fillMode = .backwards
            locations.timingFunction = CAMediaTimingFunction(name: .linear)
            sweep.add(locations, forKey: "ayuRevealSweep")

            container.addSublayer(slice)
        }
        host.insertSublayer(container, above: layer)
        CATransaction.commit()

        let finish: () -> Void = { [weak layer, weak container] in
            if let layer {
                AyuGramTextReveal.restore(layer: layer, token: token, previousOpacity: previousOpacity)
            }
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            container?.removeFromSuperlayer()
            CATransaction.commit()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + finishTime + 0.12, execute: finish)
        return true
    }
}
