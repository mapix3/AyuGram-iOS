import Foundation
import UIKit
import AVFoundation
import ImageIO

public final class AyuGramAmbientView: UIView {
    private static let sampleSize = CGSize(width: 6.0, height: 10.0)
    private static let smoothSize = CGSize(width: 18.0, height: 30.0)
    private static let maxFrames = 120

    private let imageView = UIImageView()
    private let shadeLayer = CAGradientLayer()
    private var url: URL?
    private var isVideo = false
    private var frames: [CGImage] = []
    private var frameInterval: Double = 0.5
    private var generation = 0
    private var generator: AVAssetImageGenerator?
    private var timer: Timer?
    private var shownIndex = -1
    private var fallbackStart: CFTimeInterval = 0.0
    private var observers: [NSObjectProtocol] = []

    public var playbackTime: (() -> Double?)?

    public var isActive: Bool = true {
        didSet {
            if self.isActive != oldValue {
                self.updateTimer()
            }
        }
    }

    public var isDark: Bool = true {
        didSet {
            if self.isDark != oldValue {
                self.updateShade()
            }
        }
    }

    public override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        self.clipsToBounds = true
        self.imageView.contentMode = .scaleToFill
        self.imageView.layer.magnificationFilter = .linear
        self.imageView.alpha = 0.0
        self.addSubview(self.imageView)
        self.layer.addSublayer(self.shadeLayer)
        self.updateShade()
        for name in [UIApplication.didEnterBackgroundNotification, UIApplication.didBecomeActiveNotification, Notification.Name.NSProcessInfoPowerStateDidChange] {
            self.observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main, using: { [weak self] _ in
                self?.updateTimer()
            }))
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        for observer in self.observers {
            NotificationCenter.default.removeObserver(observer)
        }
        self.generator?.cancelAllCGImageGeneration()
        self.timer?.invalidate()
    }

    public override func layoutSubviews() {
        super.layoutSubviews()
        let bounds = self.bounds
        self.imageView.frame = bounds.insetBy(dx: -bounds.width * 0.12, dy: -bounds.height * 0.06)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.shadeLayer.frame = bounds
        CATransaction.commit()
    }

    public override func didMoveToWindow() {
        super.didMoveToWindow()
        self.updateTimer()
    }

    private func updateShade() {
        if self.isDark {
            self.shadeLayer.colors = [UIColor(white: 0.0, alpha: 0.18).cgColor, UIColor(white: 0.0, alpha: 0.42).cgColor, UIColor(white: 0.0, alpha: 0.62).cgColor]
        } else {
            self.shadeLayer.colors = [UIColor(white: 1.0, alpha: 0.28).cgColor, UIColor(white: 1.0, alpha: 0.48).cgColor, UIColor(white: 1.0, alpha: 0.64).cgColor]
        }
        self.shadeLayer.locations = [0.0, 0.55, 1.0]
        self.shadeLayer.startPoint = CGPoint(x: 0.5, y: 0.0)
        self.shadeLayer.endPoint = CGPoint(x: 0.5, y: 1.0)
    }

    public func setMedia(url: URL?, isVideo: Bool) {
        if self.url == url && self.isVideo == isVideo {
            return
        }
        self.generation += 1
        self.url = url
        self.isVideo = isVideo
        self.generator?.cancelAllCGImageGeneration()
        self.generator = nil
        self.frames = []
        self.shownIndex = -1
        self.updateTimer()
        guard let url else {
            UIView.animate(withDuration: 0.3, animations: {
                self.imageView.alpha = 0.0
            })
            return
        }
        let generation = self.generation
        if isVideo {
            let asset = AVURLAsset(url: url)
            DispatchQueue.global(qos: .utility).async { [weak self] in
                let duration = CMTimeGetSeconds(asset.duration)
                guard duration.isFinite, duration > 0.0 else {
                    return
                }
                let interval = max(0.5, duration / Double(AyuGramAmbientView.maxFrames))
                var times: [NSValue] = []
                var time = 0.0
                while time < duration && times.count < AyuGramAmbientView.maxFrames {
                    times.append(NSValue(time: CMTime(seconds: time, preferredTimescale: 600)))
                    time += interval
                }
                let generator = AVAssetImageGenerator(asset: asset)
                generator.appliesPreferredTrackTransform = true
                generator.maximumSize = CGSize(width: 48.0, height: 48.0)
                generator.requestedTimeToleranceBefore = CMTime(seconds: interval / 2.0, preferredTimescale: 600)
                generator.requestedTimeToleranceAfter = CMTime(seconds: interval / 2.0, preferredTimescale: 600)
                var collected: [Int: CGImage] = [:]
                var remaining = times.count
                let lock = NSLock()
                DispatchQueue.main.async {
                    guard let self, self.generation == generation else {
                        return
                    }
                    self.generator = generator
                    self.frameInterval = interval
                }
                generator.generateCGImagesAsynchronously(forTimes: times, completionHandler: { requested, image, _, result, _ in
                    let index = times.firstIndex(where: { CMTimeCompare($0.timeValue, requested) == 0 }) ?? 0
                    let smooth = result == .succeeded ? image.flatMap(AyuGramAmbientView.smoothImage) : nil
                    lock.lock()
                    if let smooth {
                        collected[index] = smooth
                    }
                    remaining -= 1
                    let done = remaining <= 0
                    let snapshot = done ? collected : [:]
                    let first = !done && collected.count == 1 ? collected.values.first : nil
                    lock.unlock()
                    if let first {
                        DispatchQueue.main.async {
                            guard let self, self.generation == generation, self.frames.isEmpty else {
                                return
                            }
                            self.show(first, animated: true)
                        }
                    }
                    if done {
                        let ordered = snapshot.keys.sorted().compactMap { snapshot[$0] }
                        DispatchQueue.main.async {
                            guard let self, self.generation == generation else {
                                return
                            }
                            self.frames = ordered
                            self.fallbackStart = CACurrentMediaTime()
                            self.tick()
                            self.updateTimer()
                        }
                    }
                })
            }
        } else {
            DispatchQueue.global(qos: .utility).async { [weak self] in
                var smooth: CGImage?
                if let source = CGImageSourceCreateWithURL(url as CFURL, nil) {
                    let options: [String: Any] = [
                        kCGImageSourceCreateThumbnailFromImageAlways as String: true,
                        kCGImageSourceCreateThumbnailWithTransform as String: true,
                        kCGImageSourceThumbnailMaxPixelSize as String: 64
                    ]
                    if let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) {
                        smooth = AyuGramAmbientView.smoothImage(image)
                    }
                }
                DispatchQueue.main.async {
                    guard let self, self.generation == generation, let smooth else {
                        return
                    }
                    self.frames = [smooth]
                    self.show(smooth, animated: true)
                }
            }
        }
    }

    private static func render(_ image: CGImage, size: CGSize) -> CGImage? {
        let width = Int(size.width)
        let height = Int(size.height)
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else {
            return nil
        }
        context.interpolationQuality = .high
        context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        return context.makeImage()
    }

    private static func smoothImage(_ image: CGImage) -> CGImage? {
        guard let small = AyuGramAmbientView.render(image, size: AyuGramAmbientView.sampleSize) else {
            return nil
        }
        return AyuGramAmbientView.render(small, size: AyuGramAmbientView.smoothSize)
    }

    private func show(_ image: CGImage, animated: Bool) {
        if animated && self.imageView.image != nil {
            let transition = CATransition()
            transition.type = .fade
            transition.duration = 0.7
            transition.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            self.imageView.layer.add(transition, forKey: "ambient")
        }
        self.imageView.image = UIImage(cgImage: image)
        if self.imageView.alpha < 1.0 {
            UIView.animate(withDuration: animated ? 0.5 : 0.0, animations: {
                self.imageView.alpha = 1.0
            })
        }
    }

    private var updateInterval: TimeInterval {
        return ProcessInfo.processInfo.isLowPowerModeEnabled ? 1.0 : 0.35
    }

    private func updateTimer() {
        let shouldRun = self.isActive && self.isVideo && self.frames.count > 1 && self.window != nil && UIApplication.shared.applicationState != .background
        if shouldRun {
            if let timer = self.timer, abs(timer.timeInterval - self.updateInterval) < 0.01 {
                return
            }
            self.timer?.invalidate()
            let timer = Timer(timeInterval: self.updateInterval, repeats: true, block: { [weak self] _ in
                self?.tick()
            })
            RunLoop.main.add(timer, forMode: .common)
            self.timer = timer
        } else {
            self.timer?.invalidate()
            self.timer = nil
        }
    }

    private func tick() {
        guard !self.frames.isEmpty else {
            return
        }
        let time = self.playbackTime?() ?? (CACurrentMediaTime() - self.fallbackStart)
        let total = Double(self.frames.count) * self.frameInterval
        let local = total > 0.0 ? time.truncatingRemainder(dividingBy: total) : 0.0
        let index = max(0, min(self.frames.count - 1, Int(local / self.frameInterval)))
        if index != self.shownIndex {
            self.shownIndex = index
            self.show(self.frames[index], animated: true)
        }
    }
}
