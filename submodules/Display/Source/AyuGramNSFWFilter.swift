import Foundation
import UIKit
import CoreML
import Vision
import AsyncDisplayKit
import SGSimpleSettings

public final class AyuNSFWStore {
    public static let shared = AyuNSFWStore()
    public static let didChange = Notification.Name("AyuNSFWStoreDidChange")

    private let lock = NSLock()
    private var verdicts: [String: Bool] = [:]
    private var order: [String] = []
    private var pending: Set<String> = []
    private var revealed: Set<String> = []
    private let queue = DispatchQueue(label: "ayugram.nsfw", qos: .utility)
    private var model: VNCoreMLModel?
    private var modelFailed = false
    private var lastEnabled: Bool

    public static let threshold: Float = 0.82

    private init() {
        self.lastEnabled = AyuGramSettings.shared.extra.nsfwFilter
        _ = NotificationCenter.default.addObserver(forName: AyuGramSettings.didChange, object: nil, queue: .main) { [weak self] _ in
            guard let self else {
                return
            }
            let enabled = AyuGramSettings.shared.extra.nsfwFilter
            if enabled != self.lastEnabled {
                self.lastEnabled = enabled
                NotificationCenter.default.post(name: AyuNSFWStore.didChange, object: nil)
            }
        }
    }

    public var isEnabled: Bool {
        return self.lastEnabled
    }

    public func verdict(_ key: String) -> Bool? {
        self.lock.lock()
        defer { self.lock.unlock() }
        return self.verdicts[key]
    }

    public func isRevealed(_ key: String) -> Bool {
        self.lock.lock()
        defer { self.lock.unlock() }
        return self.revealed.contains(key)
    }

    public func reveal(_ key: String) {
        self.lock.lock()
        self.revealed.insert(key)
        self.lock.unlock()
        NotificationCenter.default.post(name: AyuNSFWStore.didChange, object: nil, userInfo: ["key": key])
    }

    public func classify(key: String, image: UIImage, refine: Bool = false) {
        guard self.isEnabled, let cgImage = image.cgImage, min(cgImage.width, cgImage.height) >= 96 else {
            return
        }
        self.lock.lock()
        if (refine ? self.verdicts[key] == true : self.verdicts[key] != nil) || self.pending.contains(key) {
            self.lock.unlock()
            return
        }
        self.pending.insert(key)
        self.lock.unlock()
        self.queue.async { [weak self] in
            guard let self else {
                return
            }
            let score = self.score(cgImage)
            self.lock.lock()
            self.pending.remove(key)
            if let score {
                if self.verdicts[key] == nil {
                    self.order.append(key)
                }
                self.verdicts[key] = score >= AyuNSFWStore.threshold
                if self.order.count > 4000 {
                    let drop = self.order.prefix(1000)
                    for item in drop {
                        self.verdicts.removeValue(forKey: item)
                    }
                    self.order.removeFirst(1000)
                }
            }
            let flagged = score.map { $0 >= AyuNSFWStore.threshold } ?? false
            self.lock.unlock()
            if flagged {
                DispatchQueue.main.async {
                    NotificationCenter.default.post(name: AyuNSFWStore.didChange, object: nil, userInfo: ["key": key])
                }
            }
        }
    }

    private func loadModel() -> VNCoreMLModel? {
        if let model = self.model {
            return model
        }
        if self.modelFailed {
            return nil
        }
        guard let data = Data(base64Encoded: ayuNSFWModelChunks.joined()) else {
            self.modelFailed = true
            return nil
        }
        let directory = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("AyuNSFW", isDirectory: true)
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let compiledURL = directory.appendingPathComponent("NSFW-1.mlmodelc", isDirectory: true)
        do {
            if !FileManager.default.fileExists(atPath: compiledURL.path) {
                let sourceURL = directory.appendingPathComponent("NSFW-1.mlmodel")
                try data.write(to: sourceURL, options: .atomic)
                let temporary = try MLModel.compileModel(at: sourceURL)
                try? FileManager.default.removeItem(at: compiledURL)
                try FileManager.default.moveItem(at: temporary, to: compiledURL)
                try? FileManager.default.removeItem(at: sourceURL)
            }
            let configuration = MLModelConfiguration()
            configuration.computeUnits = .cpuAndGPU
            let mlModel = try MLModel(contentsOf: compiledURL, configuration: configuration)
            let model = try VNCoreMLModel(for: mlModel)
            self.model = model
            return model
        } catch {
            try? FileManager.default.removeItem(at: compiledURL)
            self.modelFailed = true
            return nil
        }
    }

    private func flattened(_ image: CGImage) -> CGImage {
        let side = 299
        let scale = CGFloat(side) / CGFloat(max(image.width, image.height))
        let width = max(1, Int(CGFloat(image.width) * scale))
        let height = max(1, Int(CGFloat(image.height) * scale))
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            return image
        }
        context.setFillColor(UIColor.white.cgColor)
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.interpolationQuality = .medium
        context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        return context.makeImage() ?? image
    }

    private func score(_ image: CGImage) -> Float? {
        guard let model = self.loadModel() else {
            return nil
        }
        var result: Float?
        let request = VNCoreMLRequest(model: model) { request, _ in
            if let observations = request.results as? [VNClassificationObservation], let observation = observations.first(where: { $0.identifier == "NSFW" }) {
                result = observation.confidence
            }
        }
        request.imageCropAndScaleOption = .scaleFill
        let handler = VNImageRequestHandler(cgImage: self.flattened(image), options: [:])
        do {
            try handler.perform([request])
        } catch {
            return nil
        }
        return result
    }
}

private final class AyuNSFWCoverView: UIView, UIGestureRecognizerDelegate {
    var onReveal: (() -> Void)?
    private let blur = UIVisualEffectView(effect: UIBlurEffect(style: .systemThickMaterialDark))
    private let icon = UIImageView(image: UIImage(systemName: "eye.slash.fill"))
    private let label = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.clipsToBounds = true
        self.layer.cornerCurve = .continuous
        self.blur.isUserInteractionEnabled = false
        self.addSubview(self.blur)
        self.icon.tintColor = .white
        self.icon.contentMode = .scaleAspectFit
        self.addSubview(self.icon)
        self.label.text = "18+"
        self.label.textColor = .white
        self.label.font = UIFont.systemFont(ofSize: 13.0, weight: .bold)
        self.label.textAlignment = .center
        self.addSubview(self.label)
        let tap = UITapGestureRecognizer(target: self, action: #selector(self.tapped))
        tap.delegate = self
        self.addGestureRecognizer(tap)
        self.isAccessibilityElement = true
        self.accessibilityTraits = [.button]
        self.accessibilityLabel = "18+"
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.blur.frame = self.bounds
        let side = min(28.0, max(14.0, min(self.bounds.width, self.bounds.height) * 0.22))
        let showLabel = self.bounds.height >= 70.0
        let total = side + (showLabel ? 20.0 : 0.0)
        let top = (self.bounds.height - total) / 2.0
        self.icon.frame = CGRect(x: (self.bounds.width - side) / 2.0, y: top, width: side, height: side)
        self.label.isHidden = !showLabel
        self.label.frame = CGRect(x: 4.0, y: top + side + 4.0, width: self.bounds.width - 8.0, height: 16.0)
        self.layer.cornerRadius = min(16.0, min(self.bounds.width, self.bounds.height) * 0.12)
    }

    @objc private func tapped() {
        self.onReveal?()
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldBeRequiredToFailBy otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        if let view = otherGestureRecognizer.view, self.isDescendant(of: view) {
            return true
        }
        return false
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        return false
    }
}

public final class AyuNSFWGuard {
    private weak var target: ASDisplayNode?
    private weak var host: ASDisplayNode?
    private var key: String?
    private var cover: AyuNSFWCoverView?
    private weak var lastImage: UIImage?
    private var observer: NSObjectProtocol?
    private var positionObservation: NSKeyValueObservation?
    private var boundsObservation: NSKeyValueObservation?

    public init(target: ASDisplayNode, host: ASDisplayNode) {
        self.target = target
        self.host = host
        self.observer = NotificationCenter.default.addObserver(forName: AyuNSFWStore.didChange, object: nil, queue: .main) { [weak self] notification in
            guard let self else {
                return
            }
            if let key = notification.userInfo?["key"] as? String {
                if key != self.key {
                    return
                }
            } else {
                self.consider(image: self.lastImage)
            }
            self.refresh()
        }
    }

    deinit {
        if let observer = self.observer {
            NotificationCenter.default.removeObserver(observer)
        }
        self.positionObservation?.invalidate()
        self.boundsObservation?.invalidate()
        let cover = self.cover
        DispatchQueue.main.async {
            cover?.removeFromSuperview()
        }
    }

    public func setKey(_ key: String?) {
        if self.key == key {
            return
        }
        self.key = key
        self.refresh()
    }

    public func consider(image: UIImage?) {
        if let image {
            self.lastImage = image
        }
        guard let key = self.key, let image, AyuNSFWStore.shared.isEnabled else {
            return
        }
        if AyuNSFWStore.shared.verdict(key) == nil {
            AyuNSFWStore.shared.classify(key: key, image: image)
        }
    }

    private func shouldCover() -> Bool {
        guard let key = self.key, AyuNSFWStore.shared.isEnabled else {
            return false
        }
        return AyuNSFWStore.shared.verdict(key) == true && !AyuNSFWStore.shared.isRevealed(key)
    }

    private func startObserving() {
        guard self.positionObservation == nil, let target = self.target else {
            return
        }
        self.positionObservation = target.layer.observe(\.position, options: [.new]) { [weak self] _, _ in
            DispatchQueue.main.async {
                self?.layoutCover()
            }
        }
        self.boundsObservation = target.layer.observe(\.bounds, options: [.new]) { [weak self] _, _ in
            DispatchQueue.main.async {
                self?.layoutCover()
            }
        }
    }

    public func layoutCover() {
        guard let cover = self.cover, let target = self.target, let host = self.host, target.isNodeLoaded, host.isNodeLoaded else {
            return
        }
        let frame = target.view.convert(target.bounds, to: host.view)
        if cover.frame != frame {
            cover.frame = frame
        }
        if cover.superview !== host.view {
            host.view.addSubview(cover)
        } else if host.view.subviews.last !== cover {
            host.view.bringSubviewToFront(cover)
        }
    }

    public func refresh() {
        if self.shouldCover() {
            guard let host = self.host, host.isNodeLoaded else {
                return
            }
            if self.cover == nil {
                let cover = AyuNSFWCoverView(frame: .zero)
                cover.onReveal = { [weak self] in
                    guard let self, let key = self.key else {
                        return
                    }
                    UIImpactFeedbackGenerator(style: .light).impactOccurred()
                    AyuNSFWStore.shared.reveal(key)
                }
                self.cover = cover
                host.view.addSubview(cover)
                cover.alpha = 0.0
                UIView.animate(withDuration: 0.2) {
                    cover.alpha = 1.0
                }
            }
            self.startObserving()
            self.layoutCover()
        } else if let cover = self.cover {
            self.cover = nil
            UIView.animate(withDuration: 0.25, animations: {
                cover.alpha = 0.0
            }, completion: { _ in
                cover.removeFromSuperview()
            })
        }
    }
}

private let ayuNSFWModelChunks: [String] = [
    "CAESqQIKVAoFaW1hZ2USHElucHV0IGltYWdlIHRvIGJlIGNsYXNzaWZpZWQaLSIrCKsCEKsCGB76ASAKDgirAhD///////////8BEg4IqwIQ////////////",
    "AVI1Cg9jbGFzc0xhYmVsUHJvYnMSHFByb2JhYmlsaXR5IG9mIGVhY2ggY2F0ZWdvcnkaBDICEgBSLAoKY2xhc3NMYWJlbBIaTW9zdCBsaWtlbHkgaW1hZ2Ug",
    "Y2F0ZWdvcnkaAhoAWgpjbGFzc0xhYmVsYg9jbGFzc0xhYmVsUHJvYnOiBk4KNk5TRlcgaXMgY2FiYWJsZSBvZiBzY2FubmluZyBpbWFnZXMgZm9yIE51ZGl0",
    "eSBDb250ZW50LhIDMS4xGgpMT1ZPTyBHbWJIIgNCU0TCDK6CAQqqggEKXggDElIKNgoFaW1hZ2UaLSIrCKsCEKsCGB76ASAKDgirAhD///////////8BEg4I",
    "qwIQ////////////AVIYCgpzY2VuZXByaW50GgoqCAoCgBAQwIAEkn0FogECCAEKxoEBCAMSnAEKGAoKc2NlbmVwcmludBoKKggKAoAQEMCABFI1Cg9jbGFz",
    "c0xhYmVsUHJvYnMSHFByb2JhYmlsaXR5IG9mIGVhY2ggY2F0ZWdvcnkaBDICEgBSLAoKY2xhc3NMYWJlbBIaTW9zdCBsaWtlbHkgaW1hZ2UgY2F0ZWdvcnka",
    "AhoAWgpjbGFzc0xhYmVsYg9jbGFzc0xhYmVsUHJvYnOCGaCAAQqEgAEKgIABMyz384mxOz87e9w+hGS6P5mKotpdEH6/X28pVd47pj+ljYLKlh+Sv1iwAW8U",
    "Hpm/EdPq0zWrdr80Uqld+hSRv8cSNxRQH30/eJgvHdbRrz8uC7GWFalxv45pawpyNKI/Wz9GHu59kT/nzkNutDSiv9vLdGyBVoA/voVIIKrsoD8nlWwUHsiO",
    "Pz+k9aYcqqA/zGydvgrhlb8EiDxMVnebP9Tqikak7KK/GS+fjBAtkL9R/CFs28iBv6EBJraBPWu/xRIgCI14pD9ZX6H466GpPzZTjFnBMp+/eqmLSUF0br9u",
    "l8nQk6aaP5nqrXt4jKM/QXtnHwlqWD97C9duAeSTv/dCi8baVm6/8r2gB93EJb9cRUAcdz6Hv7kWmhum06Q/If6cB1SYg7+qXRUiXKekP5L3T9WfOIy/extu",
    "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"
]
