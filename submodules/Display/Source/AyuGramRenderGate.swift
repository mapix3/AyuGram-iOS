import Foundation
import QuartzCore
import UIKit
import ObjectiveC
import SGSimpleSettings

private var ayuGramDisplayLinkWantsPausedKey: UInt8 = 0

private final class AyuGramDisplayLinkRegistry {
    static let shared = AyuGramDisplayLinkRegistry()

    private let lock = NSLock()
    private let links = NSHashTable<CADisplayLink>.weakObjects()
    private var observer: NSObjectProtocol?

    func register(_ link: CADisplayLink) {
        self.lock.lock()
        self.links.add(link)
        self.lock.unlock()
    }

    func start() {
        if self.observer != nil {
            return
        }
        self.observer = AyuGramBackgroundLean.observe({ [weak self] isSuspended in
            self?.apply(isSuspended: isSuspended)
        })
    }

    private func apply(isSuspended: Bool) {
        self.lock.lock()
        let links = self.links.allObjects
        self.lock.unlock()
        for link in links {
            link.ayuGramApplyGate(isSuspended: isSuspended)
        }
    }
}

extension CADisplayLink {
    fileprivate var ayuGramWantsPaused: Bool {
        return (objc_getAssociatedObject(self, &ayuGramDisplayLinkWantsPausedKey) as? NSNumber)?.boolValue ?? false
    }

    fileprivate func ayuGramApplyGate(isSuspended: Bool) {
        self.ayuGram_setPaused(isSuspended || self.ayuGramWantsPaused)
    }

    @objc fileprivate func ayuGram_setPaused(_ paused: Bool) {
        objc_setAssociatedObject(self, &ayuGramDisplayLinkWantsPausedKey, NSNumber(value: paused), .OBJC_ASSOCIATION_RETAIN_NONATOMIC)
        self.ayuGram_setPaused(paused || AyuGramBackgroundLean.isActive)
    }

    @objc fileprivate func ayuGram_add(to runloop: RunLoop, forMode mode: RunLoop.Mode) {
        AyuGramDisplayLinkRegistry.shared.register(self)
        self.ayuGram_add(to: runloop, forMode: mode)
        if AyuGramBackgroundLean.isActive {
            self.ayuGramApplyGate(isSuspended: true)
        }
    }
}

public enum AyuGramThermalTier: Int, Comparable {
    case nominal = 0
    case fair = 1
    case serious = 2
    case critical = 3

    public static func <(lhs: AyuGramThermalTier, rhs: AyuGramThermalTier) -> Bool {
        return lhs.rawValue < rhs.rawValue
    }
}

public enum AyuGramThermalBudget {
    public static var tier: AyuGramThermalTier {
        if !AyuGramPower.thermalAdaptive {
            return .nominal
        }
        return AyuGramThermalTier(rawValue: AyuGramPower.heatLevel) ?? .nominal
    }

    public static func limits(_ rule: AyuGramPowerRule) -> Bool {
        return AyuGramPower.limits(rule)
    }

    public static func limitSteps(_ rule: AyuGramPowerRule) -> Int? {
        return AyuGramPower.limitLevel(rule)
    }

    public static var maxFramesPerSecond: Int {
        return AyuGramPower.maxFramesPerSecond
    }

    public static var limitsFrameRate: Bool {
        return AyuGramPower.limits(.frameRate)
    }

    public static var allowsBlurAndLens: Bool {
        return !AyuGramPower.limits(.blur)
    }

    public static var allowsMetalEffects: Bool {
        return !AyuGramPower.limits(.metal)
    }

    public static var allowsDecorativeMotion: Bool {
        return !AyuGramPower.limits(.motion)
    }

    public static var allowsEffects: Bool {
        return !AyuGramPower.limits(.effects)
    }

    public static var allowsOrbits: Bool {
        return !AyuGramPower.limits(.orbits)
    }

    public static var allowsVideoPlayback: Bool {
        return !AyuGramPower.limits(.profileVideo)
    }

    public static var allowsChatVideo: Bool {
        return !AyuGramPower.limits(.chatVideo)
    }

    public static var allowsBadgeAnimation: Bool {
        return !AyuGramPower.limits(.badge)
    }

    public static var metalScaleFactor: CGFloat {
        return CGFloat(AyuGramPower.effectScale)
    }

    public static func observe(_ handler: @escaping () -> Void) -> [NSObjectProtocol] {
        let center = NotificationCenter.default
        let names: [Notification.Name] = [
            ProcessInfo.thermalStateDidChangeNotification,
            Notification.Name.NSProcessInfoPowerStateDidChange
        ]
        return names.map { name in
            center.addObserver(forName: name, object: nil, queue: .main, using: { _ in
                handler()
            })
        }
    }
}

private final class AyuGramHighRateToken {
    private let link: CADisplayLink

    init() {
        self.link = CADisplayLink(target: AyuGramHighRateTarget(), selector: #selector(AyuGramHighRateTarget.tick(_:)))
        self.link.preferredFrameRateRange = CAFrameRateRange(minimum: 80.0, maximum: 120.0, preferred: 120.0)
        self.link.add(to: .main, forMode: .common)
    }

    deinit {
        self.link.invalidate()
    }
}

private final class AyuGramHighRateTarget: NSObject {
    @objc func tick(_ link: CADisplayLink) {
    }
}

public enum AyuGramDisplayHooks {
    private static var isInstalled = false

    public static func install() {
        if AyuGramDisplayHooks.isInstalled {
            return
        }
        AyuGramDisplayHooks.isInstalled = true
        AyuGramSilentVideoGate.isBlocked = { rule in
            switch rule {
            case .profileVideo:
                return AyuGramThermalBudget.limits(.profileVideo)
            case .chatVideo:
                return AyuGramThermalBudget.limits(.chatVideo)
            }
        }
        AyuGramSilentVideoGate.frameBudget = {
            return (Double(AyuGramThermalBudget.maxFramesPerSecond), AyuGramThermalBudget.limitsFrameRate)
        }
        AyuGramSilentVideoGate.screenFrameLimit = {
            var limit = Double(max(30, UIScreen.main.maximumFramesPerSecond))
            if AyuGramFrameRateCap.isActive {
                limit = min(limit, 60.0)
            }
            return limit
        }
        AyuGramSilentVideoGate.makeHighRateToken = {
            return AyuGramHighRateToken()
        }
        AyuGramBackdropGate.allowsBlur = {
            return AyuGramThermalBudget.allowsBlurAndLens
        }
        AyuGramBackdropGate.allowsChatVideo = {
            return AyuGramThermalBudget.allowsChatVideo
        }
        AyuGramBackdropGate.allowsDecorativeMotion = {
            return AyuGramThermalBudget.allowsDecorativeMotion
        }
        AyuGramAppBadgeHooks.studioImage = { id in
            guard let document = AyuBadgeStore.shared.document(id: id) else {
                return nil
            }
            return AyuBadgeRenderer.windowImage(document)
        }
        AyuGramAppBadgeHooks.recolor = { image, key in
            return AyuGramAdaptiveIcons.recolored(image, key: key)
        }
    }
}

public enum AyuGramRenderGate {
    private static var isInstalled = false

    public static var isSuspended: Bool {
        return AyuGramBackgroundLean.isActive
    }

    public static func observe(_ f: @escaping (Bool) -> Void) -> NSObjectProtocol {
        return AyuGramBackgroundLean.observe(f)
    }

    public static func install() {
        if AyuGramRenderGate.isInstalled {
            return
        }
        AyuGramRenderGate.isInstalled = true
        AyuGramDisplayHooks.install()
        let pairs: [(Selector, Selector)] = [
            (#selector(setter: CADisplayLink.isPaused), #selector(CADisplayLink.ayuGram_setPaused(_:))),
            (#selector(CADisplayLink.add(to:forMode:)), #selector(CADisplayLink.ayuGram_add(to:forMode:)))
        ]
        for (original, replacement) in pairs {
            guard let originalMethod = class_getInstanceMethod(CADisplayLink.self, original), let replacementMethod = class_getInstanceMethod(CADisplayLink.self, replacement) else {
                continue
            }
            method_exchangeImplementations(originalMethod, replacementMethod)
        }
        AyuGramDisplayLinkRegistry.shared.start()
        AyuGramSilentVideoGate.isSuspended = { AyuGramBackgroundLean.isActive }
    }
}
