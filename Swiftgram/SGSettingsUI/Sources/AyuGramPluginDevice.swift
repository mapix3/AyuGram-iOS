import Foundation
import UIKit
import AVFoundation
import CoreMotion
import LocalAuthentication
import os
import SwiftSignalKit
import TelegramCore
import AccountContext
import SGSimpleSettings

final class AyuGramPluginDevice {
    static let shared = AyuGramPluginDevice()

    private let lock = NSLock()
    private var values: [String: Any] = [:]
    private var isStarted = false
    private var network: Disposable?
    private var account: EnginePeer.Id?

    private init() {
    }

    private func keep(_ values: [String: Any]) {
        self.lock.lock()
        self.values.merge(values, uniquingKeysWith: { $1 })
        self.lock.unlock()
    }

    private static func battery() -> [String: Any] {
        let device = UIDevice.current
        let level = Double(device.batteryLevel)
        return ["battery": level < 0.0 ? 1.0 : level, "charging": device.batteryState == .charging || device.batteryState == .full, "full": device.batteryState == .full]
    }

    private static func power() -> [String: Any] {
        let info = ProcessInfo.processInfo
        return ["lowPower": info.isLowPowerModeEnabled, "thermal": info.thermalState.rawValue]
    }

    private func start() {
        self.isStarted = true
        UIDevice.current.isBatteryMonitoringEnabled = true
        self.keep(AyuGramPluginDevice.battery())
        self.keep(AyuGramPluginDevice.power())
        self.keep(["brightness": Double(UIScreen.main.brightness), "connected": true, "wifi": true])
        let center = NotificationCenter.default
        for name in [UIDevice.batteryLevelDidChangeNotification, UIDevice.batteryStateDidChangeNotification] {
            let _ = center.addObserver(forName: name, object: nil, queue: .main, using: { [weak self] _ in
                self?.keep(AyuGramPluginDevice.battery())
            })
        }
        for name in [Notification.Name.NSProcessInfoPowerStateDidChange, ProcessInfo.thermalStateDidChangeNotification] {
            let _ = center.addObserver(forName: name, object: nil, queue: .main, using: { [weak self] _ in
                self?.keep(AyuGramPluginDevice.power())
            })
        }
        let _ = center.addObserver(forName: UIScreen.brightnessDidChangeNotification, object: nil, queue: .main, using: { [weak self] _ in
            self?.keep(["brightness": Double(UIScreen.main.brightness)])
        })
    }

    private func follow(_ context: AccountContext) {
        guard self.account != context.account.peerId else {
            return
        }
        self.account = context.account.peerId
        self.network?.dispose()
        self.network = (context.account.networkType
        |> deliverOnMainQueue).startStrict(next: { [weak self] type in
            var isWifi = false
            if case .wifi = type {
                isWifi = true
            }
            self?.keep(["connected": type != .none, "wifi": isWifi])
        })
    }

    func state(_ context: AccountContext?) -> [String: Any] {
        self.lock.lock()
        let isReady = !self.values.isEmpty
        self.lock.unlock()
        let update: () -> Void = {
            if !self.isStarted {
                self.start()
            }
            if let context {
                self.follow(context)
            }
        }
        if isReady {
            DispatchQueue.main.async(execute: update)
        } else {
            let _ = ayuGramPluginOnMain(timeout: 2.0, update)
        }
        self.lock.lock()
        var values = self.values
        self.lock.unlock()
        let session = AVAudioSession.sharedInstance()
        values["volume"] = Double(session.outputVolume)
        values["music"] = session.isOtherAudioPlaying
        values["output"] = session.currentRoute.outputs.first?.portType.rawValue ?? ""
        values["memory"] = [Double(ProcessInfo.processInfo.physicalMemory), Double(os_proc_available_memory())]
        return values
    }
}

final class AyuGramPluginSensors {
    private static let gravity = -9.80665

    private weak var runtime: AyuGramPythonRuntime?
    private let lock = NSLock()
    private let queue = OperationQueue()
    private var motion: CMMotionManager?
    private var busy = Set<String>()
    private var isLit = false

    init(runtime: AyuGramPythonRuntime) {
        self.runtime = runtime
        self.queue.maxConcurrentOperationCount = 1
    }

    private func send(_ name: String, _ values: [Double]) {
        guard let runtime = self.runtime, runtime.isRunning else {
            return
        }
        self.lock.lock()
        let isFree = self.busy.insert(name).inserted
        self.lock.unlock()
        guard isFree else {
            return
        }
        runtime.sense(name, values, completion: { [weak self] in
            guard let self else {
                return
            }
            self.lock.lock()
            self.busy.remove(name)
            self.lock.unlock()
        })
    }

    func follow(_ wanted: [String: Double]) {
        let manager = self.motion ?? CMMotionManager()
        self.motion = manager
        manager.stopAccelerometerUpdates()
        manager.stopGyroUpdates()
        manager.stopDeviceMotionUpdates()
        if let pause = wanted["accelerometer"], manager.isAccelerometerAvailable {
            manager.accelerometerUpdateInterval = max(0.02, pause)
            manager.startAccelerometerUpdates(to: self.queue, withHandler: { [weak self] data, _ in
                if let value = data?.acceleration {
                    self?.send("accelerometer", [value.x, value.y, value.z].map { $0 * AyuGramPluginSensors.gravity })
                }
            })
        }
        if let pause = wanted["gyroscope"], manager.isGyroAvailable {
            manager.gyroUpdateInterval = max(0.02, pause)
            manager.startGyroUpdates(to: self.queue, withHandler: { [weak self] data, _ in
                if let value = data?.rotationRate {
                    self?.send("gyroscope", [value.x, value.y, value.z])
                }
            })
        }
        let needsGravity = wanted["gravity"] != nil
        let needsLinear = wanted["linear"] != nil
        if needsGravity || needsLinear, manager.isDeviceMotionAvailable {
            manager.deviceMotionUpdateInterval = max(0.02, min(wanted["gravity"] ?? 1.0, wanted["linear"] ?? 1.0))
            manager.startDeviceMotionUpdates(to: self.queue, withHandler: { [weak self] data, _ in
                guard let data else {
                    return
                }
                if needsGravity {
                    self?.send("gravity", [data.gravity.x, data.gravity.y, data.gravity.z].map { $0 * AyuGramPluginSensors.gravity })
                }
                if needsLinear {
                    self?.send("linear", [data.userAcceleration.x, data.userAcceleration.y, data.userAcceleration.z].map { $0 * AyuGramPluginSensors.gravity })
                }
            })
        }
    }

    func light(_ level: Double) -> Bool {
        guard let camera = AVCaptureDevice.default(for: .video), camera.hasTorch, camera.isTorchAvailable, (try? camera.lockForConfiguration()) != nil else {
            return false
        }
        defer {
            camera.unlockForConfiguration()
        }
        if level > 0.0 {
            do {
                try camera.setTorchModeOn(level: Float(max(0.01, min(1.0, level))))
            } catch {
                return false
            }
        } else {
            camera.torchMode = .off
        }
        self.isLit = level > 0.0
        return true
    }

    func close() {
        if let motion = self.motion {
            motion.stopAccelerometerUpdates()
            motion.stopGyroUpdates()
            motion.stopDeviceMotionUpdates()
        }
        self.motion = nil
        if self.isLit {
            let _ = self.light(0.0)
        }
    }

    static var isSecured: Bool {
        return LAContext().canEvaluatePolicy(.deviceOwnerAuthentication, error: nil)
    }

    static func unlock(_ reason: String, completion: @escaping AyuGramPluginCompletion) {
        let context = LAContext()
        var problem: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: &problem) else {
            completion(.failure(problem?.localizedDescription ?? "authentication is not available"))
            return
        }
        context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason, reply: { isDone, _ in
            completion(.value(isDone))
        })
    }
}

extension AyuGramPythonRuntime {
    func deviceCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        switch method {
        case "device.state":
            return .value(AyuGramPluginDevice.shared.state(self.manager?.context))
        case "device.motion":
            let wanted = arguments.object(0).compactMapValues { ($0 as? NSNumber)?.doubleValue }
            DispatchQueue.main.async {
                if self.isRunning {
                    self.sensors.follow(wanted)
                }
            }
            return .value(true)
        case "device.torch":
            let level = (arguments.values.first as? NSNumber)?.doubleValue ?? 0.0
            return .value(ayuGramPluginOnMain(timeout: 3.0, { self.isRunning && self.sensors.light(level) }) ?? false)
        case "device.secured":
            return .value(AyuGramPluginSensors.isSecured)
        case "device.names":
            guard let identifier = arguments.string(0) else {
                return .arguments
            }
            let target = Locale(identifier: arguments.string(1) ?? Locale.current.identifier)
            let source = Locale(identifier: identifier)
            var names = ["name": target.localizedString(forIdentifier: identifier) ?? identifier]
            if let code = source.languageCode {
                names["language"] = target.localizedString(forLanguageCode: code) ?? code
            }
            if let code = source.regionCode {
                names["country"] = target.localizedString(forRegionCode: code) ?? code
            }
            if let code = source.scriptCode {
                names["script"] = target.localizedString(forScriptCode: code) ?? code
            }
            return .value(names)
        case "ayu.privacy":
            let privacy = AyuGramSettings.shared.snapshot
            let extra = AyuGramSettings.shared.extra
            return .value([
                "ghost": privacy.ghostMode,
                "read": privacy.suppressRead,
                "online": privacy.suppressOnline,
                "typing": privacy.suppressTyping,
                "recording": privacy.suppressRecording,
                "uploading": privacy.suppressUploading,
                "stories": privacy.suppressStoryViews,
                "history": privacy.messageHistory,
                "offline": extra.offlineAfterSending,
                "answer": extra.readOnSend,
                "schedule": extra.scheduleInGhost
            ])
        default:
            return nil
        }
    }

    func devicePost(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) -> Bool {
        guard method == "device.unlock" else {
            return false
        }
        let text = String((arguments.string(0) ?? "").prefix(200))
        let reason = text.isEmpty ? self.info.name : self.info.name + ": " + text
        DispatchQueue.main.async {
            guard self.isRunning, UIApplication.shared.applicationState == .active else {
                completion(.value(false))
                return
            }
            AyuGramPluginSensors.unlock(reason, completion: completion)
        }
        return true
    }
}
