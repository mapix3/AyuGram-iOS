import Foundation
import UIKit
import AVFoundation
import AudioToolbox
import SwiftSignalKit
import AccountContext
import TelegramAudio
import ConvertOpusToAAC

private protocol AyuGramPluginSound: AnyObject {
    var isActive: Bool { get }
    var state: [String: Any] { get }
    func play()
    func pause()
    func seek(_ seconds: Double)
    func change(_ name: String, _ value: Double)
    func close()
}

private final class AyuGramPluginPlayback: NSObject, AyuGramPluginSound {
    let player: AVPlayer
    private let item: AVPlayerItem
    private let report: (String, [String: Any]) -> Void
    private var ready: (([String: Any]?, String) -> Void)?
    private var observers: [NSKeyValueObservation] = []
    private var ending: NSObjectProtocol?
    private var rate: Float = 1.0
    private var isLooped = false
    private(set) var isActive = false

    init(url: URL, headers: [String: String], report: @escaping (String, [String: Any]) -> Void, ready: @escaping ([String: Any]?, String) -> Void) {
        let asset = AVURLAsset(url: url, options: headers.isEmpty ? nil : ["AVURLAssetHTTPHeaderFieldsKey": headers])
        self.item = AVPlayerItem(asset: asset)
        self.item.audioTimePitchAlgorithm = .timeDomain
        self.player = AVPlayer(playerItem: self.item)
        self.player.actionAtItemEnd = .pause
        self.report = report
        self.ready = ready
        super.init()
        self.observers = [
            self.item.observe(\.status, options: [.initial, .new], changeHandler: { [weak self] _, _ in
                DispatchQueue.main.async { [weak self] in
                    self?.settle()
                }
            }),
            self.player.observe(\.timeControlStatus, options: [.new], changeHandler: { [weak self] _, _ in
                DispatchQueue.main.async { [weak self] in
                    self?.moved()
                }
            })
        ]
        self.ending = NotificationCenter.default.addObserver(forName: .AVPlayerItemDidPlayToEndTime, object: self.item, queue: .main, using: { [weak self] _ in
            self?.ended()
        })
    }

    private static func seconds(_ time: CMTime) -> Double {
        let value = time.seconds
        return value.isFinite ? max(0.0, value) : 0.0
    }

    var state: [String: Any] {
        return ["position": AyuGramPluginPlayback.seconds(self.player.currentTime()), "duration": AyuGramPluginPlayback.seconds(self.item.duration), "playing": self.isActive && self.player.timeControlStatus == .playing, "rate": Double(self.rate)]
    }

    private func settle() {
        switch self.item.status {
        case .readyToPlay:
            var state = self.state
            state["width"] = Double(self.item.presentationSize.width)
            state["height"] = Double(self.item.presentationSize.height)
            self.ready?(state, "")
            self.ready = nil
        case .failed:
            let text = self.item.error?.localizedDescription ?? "the file cannot be played"
            if let ready = self.ready {
                self.ready = nil
                ready(nil, text)
            } else {
                self.isActive = false
                self.report("failed", ["text": text])
            }
        default:
            break
        }
    }

    private func moved() {
        guard self.isActive else {
            return
        }
        switch self.player.timeControlStatus {
        case .playing:
            self.report("playing", self.state)
        case .waitingToPlayAtSpecifiedRate:
            self.report("waiting", self.state)
        default:
            break
        }
    }

    private func ended() {
        if self.isLooped {
            self.player.seek(to: .zero)
            self.player.playImmediately(atRate: self.rate)
            self.report("looped", self.state)
        } else {
            self.isActive = false
            self.report("ended", self.state)
        }
    }

    func play() {
        self.isActive = true
        if self.item.status == .readyToPlay, self.item.duration.isNumeric, self.player.currentTime() >= self.item.duration {
            self.player.seek(to: .zero)
        }
        self.player.play()
        self.player.rate = self.rate
    }

    func pause() {
        self.isActive = false
        self.player.pause()
        self.report("paused", self.state)
    }

    func seek(_ seconds: Double) {
        self.player.seek(to: CMTime(seconds: max(0.0, seconds), preferredTimescale: 1000), toleranceBefore: .zero, toleranceAfter: .zero, completionHandler: { [weak self] _ in
            DispatchQueue.main.async { [weak self] in
                if let self {
                    self.report("seeked", self.state)
                }
            }
        })
    }

    func change(_ name: String, _ value: Double) {
        switch name {
        case "volume":
            self.player.volume = Float(max(0.0, min(1.0, value)))
        case "mute":
            self.player.isMuted = value != 0.0
        case "loop":
            self.isLooped = value != 0.0
        case "rate":
            self.rate = Float(max(0.1, min(4.0, value)))
            if self.isActive {
                self.player.rate = self.rate
            }
        case "pitch":
            self.item.audioTimePitchAlgorithm = value != 0.0 ? .varispeed : .timeDomain
        default:
            break
        }
    }

    func close() {
        self.isActive = false
        self.observers.forEach { $0.invalidate() }
        self.observers.removeAll()
        if let ending = self.ending {
            NotificationCenter.default.removeObserver(ending)
            self.ending = nil
        }
        self.player.pause()
        self.player.replaceCurrentItem(with: nil)
        let ready = self.ready
        self.ready = nil
        ready?(nil, "the player was released")
    }
}

private final class AyuGramPluginEffect: NSObject, AyuGramPluginSound, AVAudioPlayerDelegate {
    private let player: AVAudioPlayer
    private let report: (String, [String: Any]) -> Void
    private(set) var isActive = false

    init(url: URL, report: @escaping (String, [String: Any]) -> Void) throws {
        self.player = try AVAudioPlayer(contentsOf: url)
        self.report = report
        super.init()
        self.player.enableRate = true
        self.player.delegate = self
        self.player.prepareToPlay()
    }

    var state: [String: Any] {
        return ["position": self.player.currentTime, "duration": self.player.duration, "playing": self.isActive, "rate": Double(self.player.rate)]
    }

    func play() {
        self.isActive = self.player.play()
        self.report(self.isActive ? "playing" : "failed", self.state)
    }

    func pause() {
        self.isActive = false
        self.player.pause()
        self.report("paused", self.state)
    }

    func seek(_ seconds: Double) {
        self.player.currentTime = max(0.0, min(self.player.duration, seconds))
        self.report("seeked", self.state)
    }

    func change(_ name: String, _ value: Double) {
        switch name {
        case "volume":
            self.player.volume = Float(max(0.0, min(1.0, value)))
        case "pan":
            self.player.pan = Float(max(-1.0, min(1.0, value)))
        case "loop":
            self.player.numberOfLoops = Int(max(-1.0, min(10000.0, value)))
        case "rate":
            self.player.rate = Float(max(0.5, min(2.0, value)))
        default:
            break
        }
    }

    func close() {
        self.isActive = false
        self.player.delegate = nil
        self.player.stop()
    }

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        self.isActive = false
        self.report("ended", self.state)
    }
}

private final class AyuGramPluginDictation: NSObject, AVSpeechSynthesizerDelegate {
    let synthesizer = AVSpeechSynthesizer()
    private let path: String
    private let lock = NSLock()
    private var file: AVAudioFile?
    private var isClosed = false
    private var completion: ((String?) -> Void)?

    init(path: String, completion: @escaping (String?) -> Void) {
        self.path = path
        self.completion = completion
        super.init()
        self.synthesizer.delegate = self
    }

    func run(_ utterance: AVSpeechUtterance) {
        self.synthesizer.write(utterance, toBufferCallback: { [weak self] buffer in
            guard let self, let buffer = buffer as? AVAudioPCMBuffer else {
                return
            }
            if buffer.frameLength == 0 {
                DispatchQueue.main.async { [weak self] in
                    self?.finish(nil)
                }
                return
            }
            do {
                self.lock.lock()
                defer {
                    self.lock.unlock()
                }
                guard !self.isClosed else {
                    return
                }
                if self.file == nil {
                    let settings: [String: Any] = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: buffer.format.sampleRate, AVNumberOfChannelsKey: buffer.format.channelCount, AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey: false]
                    self.file = try AVAudioFile(forWriting: URL(fileURLWithPath: self.path), settings: settings, commonFormat: buffer.format.commonFormat, interleaved: buffer.format.isInterleaved)
                }
                try self.file?.write(from: buffer)
            } catch {
                let text = error.localizedDescription
                DispatchQueue.main.async { [weak self] in
                    self?.finish(text)
                }
            }
        })
        DispatchQueue.main.asyncAfter(deadline: .now() + 180.0, execute: { [weak self] in
            self?.finish("the speech took too long")
        })
    }

    func finish(_ failure: String?) {
        guard let completion = self.completion else {
            return
        }
        self.completion = nil
        self.lock.lock()
        self.isClosed = true
        let isWritten = self.file != nil
        self.file = nil
        self.lock.unlock()
        completion(failure ?? (isWritten ? nil : "nothing was spoken"))
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: { [weak self] in
            self?.finish(nil)
        })
    }
}

final class AyuGramPluginAudio: NSObject, AVSpeechSynthesizerDelegate {
    private weak var runtime: AyuGramPythonRuntime?
    private var sounds: [Int64: AyuGramPluginSound] = [:]
    private var starts: [() -> Void] = []
    private var session: Disposable?
    private var isSessionActive = false
    private var isExclusive = false
    private var pauses = 0
    private var speaker: AVSpeechSynthesizer?
    private var speeches: [ObjectIdentifier: Int64] = [:]
    private var dictations: [Int64: AyuGramPluginDictation] = [:]

    init(runtime: AyuGramPythonRuntime) {
        self.runtime = runtime
        super.init()
    }

    private func report(_ id: Int64, _ name: String, _ data: [String: Any] = [:]) {
        self.runtime?.sound(id, name, data)
        self.rest()
    }

    private func prepare(_ body: @escaping () -> Void) {
        self.pauses += 1
        if self.isSessionActive {
            body()
            return
        }
        self.starts.append(body)
        guard self.session == nil else {
            return
        }
        guard let audioSession = self.runtime?.manager?.context?.sharedContext.mediaManager.audioSession else {
            self.starts.removeAll()
            return
        }
        self.session = audioSession.push(audioSessionType: .play(mixWithOthers: !self.isExclusive), activate: { [weak self] _ in
            DispatchQueue.main.async { [weak self] in
                self?.activated()
            }
        }, deactivate: { [weak self] _ in
            return Signal { subscriber in
                DispatchQueue.main.async { [weak self] in
                    self?.interrupted()
                    subscriber.putCompletion()
                }
                return EmptyDisposable
            }
        })
    }

    private func activated() {
        guard self.session != nil else {
            return
        }
        self.isSessionActive = true
        let starts = self.starts
        self.starts.removeAll()
        for start in starts {
            start()
        }
        self.rest()
    }

    private func leave() {
        let session = self.session
        self.session = nil
        self.isSessionActive = false
        self.starts.removeAll()
        session?.dispose()
    }

    private func interrupted() {
        for sound in self.sounds.values where sound.isActive {
            sound.pause()
        }
        self.speaker?.stopSpeaking(at: .immediate)
        self.leave()
    }

    private func rest() {
        self.pauses += 1
        let mark = self.pauses
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5, execute: { [weak self] in
            guard let self, self.pauses == mark, self.starts.isEmpty, self.session != nil, !self.sounds.values.contains(where: { $0.isActive }), self.speaker?.isSpeaking != true else {
                return
            }
            self.leave()
        })
    }

    func player(_ id: Int64) -> AVPlayer? {
        return (self.sounds[id] as? AyuGramPluginPlayback)?.player
    }

    func open(_ options: [String: Any], completion: @escaping AyuGramPluginCompletion) {
        guard let id = options.number("id") else {
            completion(.arguments)
            return
        }
        self.sounds.removeValue(forKey: id)?.close()
        let url: URL
        if let path = options.text("path") {
            guard AyuGramPythonHost.Configuration.shares(path), FileManager.default.fileExists(atPath: path) else {
                completion(.failure("the file cannot be read"))
                return
            }
            url = URL(fileURLWithPath: path)
        } else if let link = options.text("url").flatMap({ URL(string: $0) }), ["http", "https"].contains(link.scheme?.lowercased() ?? "") {
            url = link
        } else {
            completion(.arguments)
            return
        }
        let report: (String, [String: Any]) -> Void = { [weak self] name, data in
            self?.report(id, name, data)
        }
        if options.flag("short"), url.isFileURL {
            do {
                let effect = try AyuGramPluginEffect(url: url, report: report)
                self.sounds[id] = effect
                completion(.value(effect.state))
            } catch {
                completion(.failure(error.localizedDescription))
            }
            return
        }
        self.sounds[id] = AyuGramPluginPlayback(url: url, headers: options["headers"] as? [String: String] ?? [:], report: report, ready: { state, failure in
            if let state {
                completion(.value(state))
            } else {
                completion(.failure(failure))
            }
        })
    }

    func act(_ id: Int64, _ name: String, _ value: Double) {
        guard let sound = self.sounds[id] else {
            return
        }
        switch name {
        case "play":
            self.prepare({ [weak self] in
                self?.sounds[id]?.play()
            })
        case "pause":
            sound.pause()
        case "stop":
            sound.pause()
            sound.seek(0.0)
        case "seek":
            sound.seek(value)
        case "close":
            self.sounds.removeValue(forKey: id)
            sound.close()
            self.rest()
        default:
            sound.change(name, value)
        }
    }

    func focus(_ isExclusive: Bool) {
        guard self.isExclusive != isExclusive else {
            return
        }
        self.isExclusive = isExclusive
        guard self.session != nil else {
            return
        }
        let active = self.sounds.filter { $0.value.isActive }.map { $0.key }
        self.leave()
        for id in active {
            self.act(id, "play", 0.0)
        }
    }

    private func utterance(_ options: [String: Any]) -> AVSpeechUtterance {
        let utterance = AVSpeechUtterance(string: String((options.text("text") ?? "").prefix(20000)))
        if let identifier = options.text("voice"), let voice = AVSpeechSynthesisVoice(identifier: identifier) {
            utterance.voice = voice
        } else if let language = options.text("language") {
            utterance.voice = AVSpeechSynthesisVoice(language: language) ?? AVSpeechSynthesisVoice(language: String(language.prefix(2)))
        }
        if let rate = (options["rate"] as? NSNumber)?.floatValue {
            utterance.rate = max(AVSpeechUtteranceMinimumSpeechRate, min(AVSpeechUtteranceMaximumSpeechRate, rate))
        }
        if let pitch = (options["pitch"] as? NSNumber)?.floatValue {
            utterance.pitchMultiplier = max(0.5, min(2.0, pitch))
        }
        if let volume = (options["volume"] as? NSNumber)?.floatValue {
            utterance.volume = max(0.0, min(1.0, volume))
        }
        return utterance
    }

    func speak(_ options: [String: Any]) {
        guard let id = options.number("id") else {
            return
        }
        let utterance = self.utterance(options)
        self.speeches[ObjectIdentifier(utterance)] = id
        self.prepare({ [weak self] in
            guard let self else {
                return
            }
            let speaker = self.speaker ?? AVSpeechSynthesizer()
            speaker.delegate = self
            self.speaker = speaker
            speaker.speak(utterance)
        })
    }

    func hush() {
        self.speaker?.stopSpeaking(at: .immediate)
        self.rest()
    }

    func dictate(_ options: [String: Any], completion: @escaping AyuGramPluginCompletion) {
        guard let id = options.number("id"), let path = options.text("path"), AyuGramPythonHost.Configuration.shares(path) else {
            completion(.failure("the file cannot be written"))
            return
        }
        let dictation = AyuGramPluginDictation(path: path, completion: { [weak self] failure in
            self?.dictations.removeValue(forKey: id)
            completion(failure.map { .failure($0) } ?? .value(true))
        })
        self.dictations[id] = dictation
        dictation.run(self.utterance(options))
    }

    static func voices() -> [[String: Any]] {
        return AVSpeechSynthesisVoice.speechVoices().map { ["id": $0.identifier, "name": $0.name, "language": $0.language, "quality": $0.quality.rawValue] }
    }

    static func convert(_ path: String, completion: @escaping AyuGramPluginCompletion) {
        guard AyuGramPythonHost.Configuration.shares(path) else {
            completion(.failure("the file cannot be read"))
            return
        }
        let folder = NSTemporaryDirectory() + "ayugram-python"
        try? FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true)
        let pending = AyuGramPluginBox(completion)
        let _ = convertOpusToAAC(sourcePath: path, allocateTempFile: {
            return folder + "/" + UUID().uuidString + ".m4a"
        }).startStandalone(next: { result in
            pending.take()?(result.map { .value($0) } ?? .failure("the sound cannot be decoded"))
        }, completed: {
            pending.take()?(.failure("the sound cannot be decoded"))
        })
    }

    func close() {
        for sound in self.sounds.values {
            sound.close()
        }
        self.sounds.removeAll()
        for dictation in self.dictations.values {
            dictation.synthesizer.stopSpeaking(at: .immediate)
            dictation.finish("the plugin was stopped")
        }
        self.dictations.removeAll()
        self.speaker?.delegate = nil
        self.speaker?.stopSpeaking(at: .immediate)
        self.speaker = nil
        self.speeches.removeAll()
        self.leave()
    }

    private func spoken(_ utterance: AVSpeechUtterance, _ name: String, _ data: [String: Any] = [:]) {
        let key = ObjectIdentifier(utterance)
        DispatchQueue.main.async { [weak self] in
            guard let self, let id = self.speeches[key] else {
                return
            }
            if ["spoken", "hushed"].contains(name) {
                self.speeches.removeValue(forKey: key)
            }
            self.report(id, name, data)
        }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        self.spoken(utterance, "speaking")
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        self.spoken(utterance, "spoken")
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        self.spoken(utterance, "hushed")
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, willSpeakRangeOfSpeechString characterRange: NSRange, utterance: AVSpeechUtterance) {
        self.spoken(utterance, "word", ["start": characterRange.location, "end": characterRange.location + characterRange.length])
    }
}

final class AyuGramPluginVideoElement: AyuGramPluginElement {
    private let picture = AVPlayerLayer()
    private var shown: Int64?

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        super.init(node: node, canvas: canvas)
        self.picture.videoGravity = .resizeAspect
        self.layer.addSublayer(self.picture)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        self.picture.videoGravity = self.node.text("fit") == "cover" ? .resizeAspectFill : self.node.text("fit") == "fill" ? .resize : .resizeAspect
        let id = (self.node.props["player"] as? NSNumber)?.int64Value
        if id != self.shown || self.picture.player == nil {
            self.shown = id
            self.picture.player = id.flatMap { self.canvas?.runtime?.audio.player($0) }
        }
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let across = width.limit ?? 320.0
        guard let shape = self.node.number("ratio") else {
            return CGSize(width: across, height: height.limit ?? across * 9.0 / 16.0)
        }
        let ratio = max(0.1, min(10.0, shape))
        let down = across / ratio
        if let limit = height.limit, down > limit || height.isExact {
            return CGSize(width: width.isExact ? across : min(across, limit * ratio), height: limit)
        }
        return CGSize(width: across, height: down)
    }

    override func arrange() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.picture.frame = self.bounds
        CATransaction.commit()
    }

    override func detached() {
        self.picture.player = nil
    }
}

extension AyuGramPythonRuntime {
    func audioCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        switch method {
        case "audio.act":
            guard let id = arguments.int64(0), let name = arguments.string(1) else {
                return .arguments
            }
            let value = arguments.values.count > 2 ? (arguments.values[2] as? NSNumber)?.doubleValue ?? 0.0 : 0.0
            DispatchQueue.main.async {
                self.audio.act(id, name, value)
            }
        case "audio.focus":
            let isExclusive = arguments.bool(0)
            DispatchQueue.main.async {
                self.audio.focus(isExclusive)
            }
        case "audio.system":
            AudioServicesPlaySystemSound(SystemSoundID(max(1000, min(1400, arguments.int64(0) ?? 1007))))
        case "speech.speak":
            let options = arguments.object(0)
            DispatchQueue.main.async {
                self.audio.speak(options)
            }
        case "speech.stop":
            DispatchQueue.main.async {
                self.audio.hush()
            }
        case "speech.voices":
            return .value(AyuGramPluginAudio.voices())
        default:
            return nil
        }
        return .value(true)
    }

    func audioPost(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) -> Bool {
        let options = arguments.object(0)
        switch method {
        case "audio.open":
            DispatchQueue.main.async {
                guard self.isRunning else {
                    completion(.unloaded)
                    return
                }
                self.audio.open(options, completion: completion)
            }
        case "audio.convert":
            AyuGramPluginAudio.convert(arguments.string(0) ?? "", completion: completion)
        case "speech.write":
            DispatchQueue.main.async {
                guard self.isRunning else {
                    completion(.unloaded)
                    return
                }
                self.audio.dictate(options, completion: completion)
            }
        default:
            return false
        }
        return true
    }
}
