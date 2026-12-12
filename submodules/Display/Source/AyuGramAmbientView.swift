import Foundation
import UIKit
import AVFoundation
import ImageIO
import CoreImage

private final class AyuGramAmbientLinkTarget: NSObject {
    weak var owner: AyuGramAmbientView?

    @objc func tick(_ link: CADisplayLink) {
        self.owner?.linkTick()
    }
}

public final class AyuGramAmbientView: UIView {
    private static let sampleSize = CGSize(width: 14.0, height: 24.0)
    private static let smoothSize = CGSize(width: 28.0, height: 48.0)
    private static let maxFrames = 240
    private static let ciContext = CIContext(options: [.useSoftwareRenderer: false, .cacheIntermediates: false])

    private let imageView = UIImageView()
    private let nextImageView = UIImageView()
    private var videoDuration: Double = 0.0
    private var displayLink: CADisplayLink?
    private let linkTarget = AyuGramAmbientLinkTarget()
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
        self.nextImageView.contentMode = .scaleToFill
        self.nextImageView.layer.magnificationFilter = .linear
        self.nextImageView.alpha = 0.0
        self.addSubview(self.nextImageView)
        self.linkTarget.owner = self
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
        self.displayLink?.invalidate()
    }

    public override func layoutSubviews() {
        super.layoutSubviews()
        let bounds = self.bounds
        self.imageView.frame = bounds.insetBy(dx: -bounds.width * 0.12, dy: -bounds.height * 0.06)
        self.nextImageView.frame = self.imageView.frame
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
        self.videoDuration = 0.0
        self.updateTimer()
        guard let url else {
            UIView.animate(withDuration: 0.3, animations: {
                self.imageView.alpha = 0.0
                self.nextImageView.alpha = 0.0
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
                let interval = max(0.1, duration / Double(AyuGramAmbientView.maxFrames))
                var times: [NSValue] = []
                var time = 0.0
                while time < duration && times.count < AyuGramAmbientView.maxFrames {
                    times.append(NSValue(time: CMTime(seconds: time, preferredTimescale: 600)))
                    time += interval
                }
                let generator = AVAssetImageGenerator(asset: asset)
                generator.appliesPreferredTrackTransform = true
                generator.maximumSize = CGSize(width: 64.0, height: 64.0)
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
                    self.videoDuration = duration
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
        guard let small = AyuGramAmbientView.render(image, size: AyuGramAmbientView.sampleSize), let upscaled = AyuGramAmbientView.render(small, size: AyuGramAmbientView.smoothSize) else {
            return nil
        }
        let input = CIImage(cgImage: upscaled)
        let extent = input.extent
        var output = input.clampedToExtent().applyingGaussianBlur(sigma: 4.0)
        if let saturate = CIFilter(name: "CIColorControls") {
            saturate.setValue(output, forKey: kCIInputImageKey)
            saturate.setValue(1.25, forKey: kCIInputSaturationKey)
            saturate.setValue(0.0, forKey: kCIInputBrightnessKey)
            saturate.setValue(1.0, forKey: kCIInputContrastKey)
            if let result = saturate.outputImage {
                output = result
            }
        }
        return AyuGramAmbientView.ciContext.createCGImage(output.cropped(to: extent), from: extent) ?? upscaled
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
        self.nextImageView.alpha = 0.0
        if self.imageView.alpha < 1.0 {
            UIView.animate(withDuration: animated ? 0.5 : 0.0, animations: {
                self.imageView.alpha = 1.0
            })
        }
    }

    private var preferredRate: Int {
        return ProcessInfo.processInfo.isLowPowerModeEnabled ? 10 : 30
    }

    private func updateTimer() {
        self.timer?.invalidate()
        self.timer = nil
        let shouldRun = self.isActive && self.isVideo && self.frames.count > 1 && self.window != nil && UIApplication.shared.applicationState != .background
        if shouldRun {
            let rate = self.preferredRate
            if let link = self.displayLink {
                if link.preferredFramesPerSecond != rate {
                    link.preferredFramesPerSecond = rate
                }
                link.isPaused = false
                return
            }
            let link = CADisplayLink(target: self.linkTarget, selector: #selector(AyuGramAmbientLinkTarget.tick(_:)))
            link.preferredFramesPerSecond = rate
            link.add(to: .main, forMode: .common)
            self.displayLink = link
        } else {
            self.displayLink?.invalidate()
            self.displayLink = nil
        }
    }

    fileprivate func linkTick() {
        self.tick()
    }

    private func tick() {
        guard !self.frames.isEmpty else {
            return
        }
        if self.frames.count == 1 {
            if self.shownIndex != 0 {
                self.shownIndex = 0
                self.show(self.frames[0], animated: true)
            }
            return
        }
        let time = self.playbackTime?() ?? (CACurrentMediaTime() - self.fallbackStart)
        let total = self.videoDuration > 0.0 ? self.videoDuration : Double(self.frames.count) * self.frameInterval
        let local = total > 0.0 ? time.truncatingRemainder(dividingBy: total) : 0.0
        let position = max(0.0, local / self.frameInterval)
        let index = min(self.frames.count - 1, Int(position))
        let next = index + 1 < self.frames.count ? index + 1 : 0
        let fraction = CGFloat(max(0.0, min(1.0, position - Double(index))))
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        if index != self.shownIndex {
            self.shownIndex = index
            self.imageView.image = UIImage(cgImage: self.frames[index])
            self.nextImageView.image = UIImage(cgImage: self.frames[next])
        }
        self.imageView.alpha = 1.0
        self.nextImageView.alpha = fraction
        CATransaction.commit()
    }
}
