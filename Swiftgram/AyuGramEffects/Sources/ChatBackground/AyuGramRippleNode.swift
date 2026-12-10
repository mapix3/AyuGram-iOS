import Foundation
import UIKit
import AsyncDisplayKit

final class AyuGramRippleNode: ASDisplayNode {
    private final class Wave {
        let lens = CALayer()
        let lensMask = CAGradientLayer()
        let crest = CAGradientLayer()
        let trough = CAGradientLayer()

        init() {
            self.lens.contentsGravity = .resize
            self.lens.mask = self.lensMask
            for gradient in [self.lensMask, self.crest, self.trough] {
                gradient.type = .radial
                gradient.startPoint = CGPoint(x: 0.5, y: 0.5)
                gradient.endPoint = CGPoint(x: 1.0, y: 1.0)
            }
        }
    }

    private final class Ripple {
        let container = CALayer()
        var waves: [Wave] = []

        init(waveCount: Int) {
            for _ in 0 ..< waveCount {
                let wave = Wave()
                self.container.addSublayer(wave.trough)
                self.container.addSublayer(wave.lens)
                self.container.addSublayer(wave.crest)
                self.waves.append(wave)
            }
        }
    }

    private static let maxActiveRipples = 8
    private static let waveCount = 3

    private var pool: [Ripple] = []
    private var activeCount = 0

    override init() {
        super.init()

        self.isLayerBacked = true
        self.isUserInteractionEnabled = false
    }

    private func snapshot(rect: CGRect) -> CGImage? {
        guard let host = self.supernode?.layer, rect.width >= 1.0, rect.height >= 1.0 else {
            return nil
        }
        let format = UIGraphicsImageRendererFormat()
        format.scale = min(2.0, UIScreen.main.scale)
        format.opaque = false
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let wasHidden = self.layer.isHidden
        self.layer.isHidden = true
        let image = UIGraphicsImageRenderer(size: rect.size, format: format).image { context in
            context.cgContext.translateBy(x: -rect.minX, y: -rect.minY)
            host.render(in: context.cgContext)
        }
        self.layer.isHidden = wasHidden
        CATransaction.commit()
        return image.cgImage
    }

    private static func ringLocations(center: Double, width: Double) -> [NSNumber] {
        let values = [center - width, center - width * 0.45, center, center + width * 0.45, center + width]
        return values.map { NSNumber(value: $0) }
    }

    private static func ring(_ layer: CAGradientLayer, color: UIColor, peak: CGFloat) {
        let soft = color.withAlphaComponent(peak * 0.55).cgColor
        let full = color.withAlphaComponent(peak).cgColor
        let clear = color.withAlphaComponent(0.0).cgColor
        layer.colors = [clear, soft, full, soft, clear]
    }

    func addRipple(at point: CGPoint, radius: CGFloat, duration: Double) {
        if self.activeCount >= AyuGramRippleNode.maxActiveRipples {
            return
        }
        self.activeCount += 1

        let ripple: Ripple
        if let reused = self.pool.popLast() {
            ripple = reused
        } else {
            ripple = Ripple(waveCount: AyuGramRippleNode.waveCount)
        }

        let extent = radius * 1.18
        let area = CGRect(x: point.x - extent, y: point.y - extent, width: extent * 2.0, height: extent * 2.0)
        let image = self.snapshot(rect: area)
        let isDark: Bool = {
            guard let image, let data = image.dataProvider?.data, let bytes = CFDataGetBytePtr(data), image.bitsPerPixel >= 24 else {
                return false
            }
            let row = image.bytesPerRow
            let y = image.height / 2
            let x = image.width / 2
            let offset = y * row + x * (image.bitsPerPixel / 8)
            guard offset + 2 < CFDataGetLength(data) else {
                return false
            }
            let luminance = (0.299 * Double(bytes[offset]) + 0.587 * Double(bytes[offset + 1]) + 0.114 * Double(bytes[offset + 2])) / 255.0
            return luminance < 0.45
        }()

        CATransaction.begin()
        CATransaction.setDisableActions(true)
        CATransaction.setCompletionBlock({ [weak self] in
            ripple.container.isHidden = true
            ripple.container.removeFromSuperlayer()
            for wave in ripple.waves {
                wave.lens.contents = nil
            }
            guard let strongSelf = self else {
                return
            }
            strongSelf.activeCount -= 1
            strongSelf.pool.append(ripple)
        })

        ripple.container.isHidden = false
        ripple.container.opacity = 1.0
        ripple.container.frame = area
        if ripple.container.superlayer == nil {
            self.layer.addSublayer(ripple.container)
        }

        let bounds = CGRect(origin: CGPoint(), size: area.size)
        let center = CGPoint(x: bounds.midX, y: bounds.midY)
        let now = ripple.container.convertTime(CACurrentMediaTime(), from: nil)
        let spread = CAMediaTimingFunction(controlPoints: 0.16, 0.72, 0.3, 1.0)
        let maxCenter = Double(radius / extent)
        let highlight = UIColor.white
        let shade = isDark ? UIColor.black : UIColor(white: 0.1, alpha: 1.0)
        let crestPeak: CGFloat = isDark ? 0.16 : 0.32
        let troughPeak: CGFloat = isDark ? 0.28 : 0.13

        for (index, wave) in ripple.waves.enumerated() {
            let amplitude = pow(0.62, Double(index))
            let delay = duration * 0.14 * Double(index)
            let waveDuration = duration * (1.0 - 0.08 * Double(index))
            let finalCenter = maxCenter * (1.0 - 0.18 * Double(index))
            let startWidth = 0.05
            let endWidth = 0.11 + 0.02 * Double(index)
            let begin = now + delay

            for layer in [wave.lensMask, wave.crest, wave.trough] as [CALayer] {
                layer.frame = bounds
            }
            wave.lens.transform = CATransform3DIdentity
            wave.lens.bounds = bounds
            wave.lens.position = center

            if let image {
                wave.lens.isHidden = false
                wave.lens.contents = image
                let magnify = 1.0 + 0.07 * amplitude
                let zoom = CABasicAnimation(keyPath: "transform.scale")
                zoom.fromValue = NSNumber(value: magnify * 1.25)
                zoom.toValue = NSNumber(value: magnify)
                zoom.duration = waveDuration
                zoom.beginTime = begin
                zoom.fillMode = .backwards
                zoom.timingFunction = spread
                wave.lens.transform = CATransform3DMakeScale(CGFloat(magnify), CGFloat(magnify), 1.0)
                wave.lens.add(zoom, forKey: "ayuRippleZoom")
                wave.lensMask.colors = [UIColor.clear.cgColor, UIColor(white: 0.0, alpha: 0.6).cgColor, UIColor.black.cgColor, UIColor(white: 0.0, alpha: 0.6).cgColor, UIColor.clear.cgColor]
            } else {
                wave.lens.isHidden = true
            }

            AyuGramRippleNode.ring(wave.crest, color: highlight, peak: crestPeak * CGFloat(amplitude))
            AyuGramRippleNode.ring(wave.trough, color: shade, peak: troughPeak * CGFloat(amplitude))

            let targets: [(CAGradientLayer, Double)] = [(wave.lensMask, 0.0), (wave.crest, 0.035), (wave.trough, -0.04)]
            for (gradient, shift) in targets {
                let from = AyuGramRippleNode.ringLocations(center: 0.02 + shift * 0.3, width: startWidth)
                let to = AyuGramRippleNode.ringLocations(center: finalCenter + shift, width: endWidth)
                gradient.locations = to
                let move = CABasicAnimation(keyPath: "locations")
                move.fromValue = from
                move.toValue = to
                move.duration = waveDuration
                move.beginTime = begin
                move.fillMode = .backwards
                move.timingFunction = spread
                gradient.add(move, forKey: "ayuRippleMove")
            }

            for layer in [wave.lens, wave.crest, wave.trough] as [CALayer] {
                layer.opacity = 0.0
                let fade = CAKeyframeAnimation(keyPath: "opacity")
                fade.values = [0.0, 1.0, 0.85, 0.0]
                fade.keyTimes = [0.0, 0.1, 0.45, 1.0]
                fade.duration = waveDuration
                fade.beginTime = begin
                fade.fillMode = .backwards
                fade.timingFunctions = [CAMediaTimingFunction(name: .easeOut), CAMediaTimingFunction(name: .linear), CAMediaTimingFunction(name: .easeIn)]
                layer.add(fade, forKey: "ayuRippleFade")
            }
        }

        CATransaction.commit()
    }
}
