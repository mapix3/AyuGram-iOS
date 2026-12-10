import Foundation
import AVFoundation
import CoreMedia
import CoreVideo
import QuartzCore

enum AyuGramSilentVideo {
    enum Failure: Error { case noVideo }

    static func composition(from asset: AVAsset) throws -> AVMutableComposition {
        guard let video = asset.tracks(withMediaType: .video).first else {
            throw Failure.noVideo
        }
        let output = AVMutableComposition()
        guard let track = output.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid) else {
            throw Failure.noVideo
        }
        let range = video.timeRange
        guard range.duration.isNumeric, CMTimeCompare(range.duration, .zero) > 0 else { throw Failure.noVideo }
        try track.insertTimeRange(range, of: video, at: .zero)
        track.preferredTransform = video.preferredTransform
        return output
    }
}

enum AyuGramSilentVideoPowerRule {
    case profileVideo
    case chatVideo
}

enum AyuGramSilentVideoGate {
    static let didChange = Notification.Name("AyuGram.BackgroundLean.didChange")
    static var isSuspended: () -> Bool = { false }
    static var isBlocked: (AyuGramSilentVideoPowerRule) -> Bool = { _ in
        return ProcessInfo.processInfo.thermalState.rawValue >= ProcessInfo.ThermalState.critical.rawValue
    }
    static var frameBudget: () -> (fps: Double, constrained: Bool) = {
        return (30.0, true)
    }
    static var screenFrameLimit: () -> Double = {
        return 60.0
    }
    static var makeHighRateToken: () -> AnyObject? = {
        return nil
    }
}

final class AyuGramSilentVideoRenderer {
    let layer = AVSampleBufferDisplayLayer()
    var firstFrameDisplayed: (() -> Void)?
    var loopStarted: (() -> Void)?

    private let url: URL
    private var asset: AVURLAsset
    private let queue = DispatchQueue(label: "org.ayugram.silent-video", qos: .utility)
    private var timer: DispatchSourceTimer?
    private var reader: AVAssetReader?
    private var output: AVAssetReaderTrackOutput?
    private var pending: CMSampleBuffer?
    private var loopStartTime: CFTimeInterval = 0.0
    private let clockLock = NSLock()
    private var clockTimebase: CMTimebase?

    func setClock(_ timebase: CMTimebase?) {
        self.clockLock.lock()
        self.clockTimebase = timebase
        self.clockLock.unlock()
    }

    private func clockTime() -> Double? {
        self.clockLock.lock()
        let timebase = self.clockTimebase
        self.clockLock.unlock()
        guard let timebase, CMTimebaseGetRate(timebase) > 0.0 else {
            return nil
        }
        let seconds = CMTimeGetSeconds(CMTimebaseGetTime(timebase))
        return seconds.isFinite ? seconds : nil
    }
    private var loopStartTimestamp: CMTime?
    private var loopHasFrames = false
    private var notifiedFirstFrame = false
    private var wantsPlayback = false
    private var retryCount = 0
    private var trackFrameInterval: Double = 1.0 / 30.0
    private var observers: [NSObjectProtocol] = []
    private let maxFps: Double

    private static var screenLimit: Double = 60.0
    private var highRateToken: AnyObject?

    private static func refreshScreenInfo() {
        AyuGramSilentVideoRenderer.screenLimit = AyuGramSilentVideoGate.screenFrameLimit()
    }

    private func updateHighRateLink(_ enabled: Bool) {
        if enabled && self.wantsPlayback {
            if self.highRateToken == nil {
                self.highRateToken = AyuGramSilentVideoGate.makeHighRateToken()
            }
        } else {
            self.highRateToken = nil
        }
    }

    private let powerRule: AyuGramSilentVideoPowerRule

    private var isBlockedByPower: Bool {
        return AyuGramSilentVideoGate.isBlocked(self.powerRule)
    }

    init(url: URL, maxFps: Double = 30.0, powerRule: AyuGramSilentVideoPowerRule = .profileVideo) {
        self.url = url
        self.powerRule = powerRule
        self.maxFps = maxFps
        self.asset = AVURLAsset(url: url)
        self.layer.videoGravity = .resizeAspectFill
        let center = NotificationCenter.default
        let names: [Notification.Name] = [
            AyuGramSilentVideoGate.didChange,
            ProcessInfo.thermalStateDidChangeNotification
        ]
        for name in names {
            self.observers.append(center.addObserver(forName: name, object: nil, queue: .main, using: { [weak self] _ in
                guard let self, self.wantsPlayback else {
                    return
                }
                if AyuGramSilentVideoGate.isSuspended() || self.isBlockedByPower {
                    self.stopDecoding()
                } else {
                    self.startDecoding()
                }
            }))
        }
    }

    deinit {
        for observer in self.observers {
            NotificationCenter.default.removeObserver(observer)
        }
        self.timer?.cancel()
        self.reader?.cancelReading()
        self.highRateToken = nil
    }

    func start() {
        AyuGramSilentVideoRenderer.refreshScreenInfo()
        self.wantsPlayback = true
        self.retryCount = 0
        if AyuGramSilentVideoGate.isSuspended() || self.isBlockedByPower {
            return
        }
        self.startDecoding()
    }

    func stop() {
        self.wantsPlayback = false
        self.updateHighRateLink(false)
        self.stopDecoding()
    }

    private func startDecoding() {
        if self.layer.status == .failed || self.layer.requiresFlushToResumeDecoding {
            self.layer.flush()
        }
        self.queue.async { [weak self] in
            guard let self, self.timer == nil else { return }
            guard self.restartLoop() else {
                self.scheduleRetry()
                return
            }
            let timer = DispatchSource.makeTimerSource(queue: self.queue)
            timer.schedule(deadline: .now(), repeating: self.trackFrameInterval, leeway: .milliseconds(8))
            timer.setEventHandler { [weak self] in
                self?.tick()
            }
            self.timer = timer
            timer.resume()
        }
    }

    private func scheduleRetry() {
        DispatchQueue.main.async { [weak self] in
            guard let self, self.wantsPlayback, self.retryCount < 3 else {
                return
            }
            self.retryCount += 1
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
                guard let self, self.wantsPlayback else {
                    return
                }
                if !AyuGramSilentVideoGate.isSuspended() && !self.isBlockedByPower {
                    self.startDecoding()
                }
            }
        }
    }

    private func stopDecoding() {
        self.queue.async { [weak self] in
            guard let self else { return }
            self.timer?.cancel()
            self.timer = nil
            self.reader?.cancelReading()
            self.reader = nil
            self.output = nil
            self.pending = nil
        }
    }

    private func restartLoop() -> Bool {
        self.reader?.cancelReading()
        self.reader = nil
        self.output = nil
        self.pending = nil
        self.loopStartTimestamp = nil
        self.loopHasFrames = false
        if self.asset.tracks(withMediaType: .video).isEmpty {
            self.asset = AVURLAsset(url: self.url)
        }
        guard let track = self.asset.tracks(withMediaType: .video).first, let reader = try? AVAssetReader(asset: self.asset) else {
            return false
        }
        let nominal = Double(track.nominalFrameRate)
        let budget = AyuGramSilentVideoGate.frameBudget()
        let budgetFps = budget.fps
        let constrained = budget.constrained
        let screenLimit = max(30.0, AyuGramSilentVideoRenderer.screenLimit)
        let limit = constrained ? min(budgetFps, self.maxFps, screenLimit) : min(self.maxFps, screenLimit)
        let cappedFps = nominal > 1.0 ? min(limit, max(15.0, nominal)) : min(30.0, limit)
        let interval = 1.0 / cappedFps
        let wantsHighRate = cappedFps > 60.5
        DispatchQueue.main.async { [weak self] in
            self?.updateHighRateLink(wantsHighRate)
        }
        if abs(interval - self.trackFrameInterval) > 0.0001 {
            self.trackFrameInterval = interval
            self.timer?.schedule(deadline: .now(), repeating: interval, leeway: .milliseconds(4))
        }
        let output = AVAssetReaderTrackOutput(track: track, outputSettings: [
            kCVPixelBufferPixelFormatTypeKey as String: NSNumber(value: kCVPixelFormatType_420YpCbCr8BiPlanarFullRange),
            kCVPixelBufferIOSurfacePropertiesKey as String: [String: Any]()
        ])
        output.alwaysCopiesSampleData = false
        guard reader.canAdd(output) else { return false }
        reader.add(output)
        guard reader.startReading() else { return false }
        self.reader = reader
        self.output = output
        self.loopStartTime = CACurrentMediaTime()
        if let loopStarted = self.loopStarted {
            DispatchQueue.main.async(execute: loopStarted)
        }
        return true
    }

    private func tick() {
        guard let output = self.output else { return }
        if self.reader?.status == .failed {
            if !self.restartLoop() {
                self.timer?.cancel()
                self.timer = nil
                self.scheduleRetry()
            }
            return
        }
        let now = CACurrentMediaTime()
        var elapsed = now - self.loopStartTime
        if let audio = self.clockTime(), audio >= 0.0, abs(audio - elapsed) < 1.5 {
            elapsed = audio
            self.loopStartTime = now - audio
        }
        var frame: CMSampleBuffer?
        var frameOffset: Double = 0.0
        var reachedEnd = false
        var decodedFrames = 0
        while true {
            if decodedFrames >= 16 {
                break
            }
            let sample: CMSampleBuffer
            if let pending = self.pending {
                self.pending = nil
                sample = pending
            } else if let next = output.copyNextSampleBuffer() {
                sample = next
            } else {
                reachedEnd = true
                break
            }
            if CMSampleBufferGetNumSamples(sample) == 0 {
                continue
            }
            let timestamp = CMSampleBufferGetPresentationTimeStamp(sample)
            guard timestamp.isValid else { continue }
            let start = self.loopStartTimestamp ?? timestamp
            self.loopStartTimestamp = start
            let offset = CMTimeGetSeconds(CMTimeSubtract(timestamp, start))
            if offset > elapsed {
                self.pending = sample
                break
            }
            frame = sample
            frameOffset = offset
            decodedFrames += 1
        }
        if frame != nil, elapsed - frameOffset > 0.6 {
            self.loopStartTime += elapsed - frameOffset
        }
        if let frame {
            self.loopHasFrames = true
            self.display(frame)
        }
        if reachedEnd {
            if !self.loopHasFrames || !self.restartLoop() {
                self.timer?.cancel()
                self.timer = nil
                self.scheduleRetry()
            }
        }
    }

    private func display(_ sample: CMSampleBuffer) {
        if let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: true) {
            if let dictionary = (attachments as NSArray).firstObject as? NSMutableDictionary {
                dictionary[kCMSampleAttachmentKey_DisplayImmediately as NSString] = true as NSNumber
            }
        }
        DispatchQueue.main.async { [weak self] in
            guard let self, self.wantsPlayback else { return }
            if self.layer.status == .failed || self.layer.requiresFlushToResumeDecoding {
                self.layer.flush()
            }
            guard self.layer.isReadyForMoreMediaData else { return }
            if self.notifiedFirstFrame {
                guard !self.layer.isHidden, self.layer.opacity > 0.01 else { return }
            }
            self.layer.enqueue(sample)
            if !self.notifiedFirstFrame {
                self.notifiedFirstFrame = true
                self.firstFrameDisplayed?()
            }
        }
    }
}
