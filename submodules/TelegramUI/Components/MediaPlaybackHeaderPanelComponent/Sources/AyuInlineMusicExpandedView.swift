import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import Postbox
import AccountContext
import TelegramPresentationData
import TelegramStringFormatting
import UniversalMediaPlayer
import PhotoResources

struct AyuInlineMusicState: Equatable {
    let trackId: String
    let title: String
    let subtitle: String
    let isPlaying: Bool
    let duration: Double
    let timestamp: Double
    let generationTimestamp: Double
    let baseRate: Double
    let canSeek: Bool
    let hasPrevious: Bool
    let hasNext: Bool
    let isDark: Bool
    let primaryTextColor: UIColor
    let secondaryTextColor: UIColor
    let controlColor: UIColor
    let glassTintColor: UIColor

    func livePosition(at now: Double = CACurrentMediaTime()) -> Double {
        guard self.duration > 0.0 else {
            return max(0.0, self.timestamp)
        }
        if self.isPlaying && self.generationTimestamp > 0.0 {
            let elapsed = max(0.0, now - self.generationTimestamp) * max(0.1, self.baseRate)
            return max(0.0, min(self.duration, self.timestamp + elapsed))
        }
        return max(0.0, min(self.duration, self.timestamp))
    }
}

private func ayuInlineFormatTime(_ seconds: Double, negative: Bool = false) -> String {
    let clamped = max(0, Int(seconds.rounded(.down)))
    let hours = clamped / 3600
    let minutes = (clamped % 3600) / 60
    let secs = clamped % 60
    let prefix = negative ? "-" : ""
    if hours > 0 {
        return String(format: "%@%d:%02d:%02d", prefix, hours, minutes, secs)
    }
    return String(format: "%@%d:%02d", prefix, minutes, secs)
}

private func ayuInlineIsThermallyConstrained() -> Bool {
    let info = ProcessInfo.processInfo
    return info.isLowPowerModeEnabled || info.thermalState.rawValue >= ProcessInfo.ThermalState.serious.rawValue
}

func ayuInlineMakeFallbackArtwork(title: String, isVoiceOrVideo: Bool, isDark: Bool) -> UIImage {
    let size = CGSize(width: 76.0, height: 76.0)
    let renderer = UIGraphicsImageRenderer(size: size)
    return renderer.image { ctx in
        let rect = CGRect(origin: .zero, size: size)
        let bgColor = isDark ? UIColor.white.withAlphaComponent(0.14) : UIColor.black.withAlphaComponent(0.08)
        let fgColor = isDark ? UIColor.white.withAlphaComponent(0.82) : UIColor.black.withAlphaComponent(0.65)
        bgColor.setFill()
        ctx.fill(rect)

        if isVoiceOrVideo {
            let trimmed = title.trimmingCharacters(in: .whitespacesAndNewlines)
            let words = trimmed.split(separator: " ")
            let initials: String
            if words.count >= 2, let first = words[0].first, let second = words[1].first {
                initials = String([first, second]).uppercased()
            } else if let first = trimmed.first {
                initials = String(first).uppercased()
            } else {
                initials = ""
            }
            if !initials.isEmpty {
                let attrs: [NSAttributedString.Key: Any] = [
                    .font: (AyuGramFontOverride.font(size: 28.0, weight: .semibold) ?? UIFont.systemFont(ofSize: 28.0, weight: .semibold)),
                    .foregroundColor: fgColor
                ]
                let textSize = (initials as NSString).size(withAttributes: attrs)
                let point = CGPoint(x: (size.width - textSize.width) * 0.5, y: (size.height - textSize.height) * 0.5)
                (initials as NSString).draw(at: point, withAttributes: attrs)
                return
            }
        }

        let config = UIImage.SymbolConfiguration(pointSize: 24.0, weight: .medium)
        if let symbol = UIImage(systemName: "music.note", withConfiguration: config)?.withTintColor(fgColor, renderingMode: .alwaysOriginal) {
            let symbolSize = symbol.size
            let origin = CGPoint(x: (size.width - symbolSize.width) * 0.5, y: (size.height - symbolSize.height) * 0.5)
            symbol.draw(in: CGRect(origin: origin, size: symbolSize))
        }
    }
}

func ayuInlineLoadTelegramArtwork(
    account: Account,
    item: SharedMediaPlaylistItem,
    completion: @escaping (UIImage?) -> Void
) -> (Disposable?, Disposable?) {
    guard let displayData = item.displayData else {
        completion(nil)
        return (nil, nil)
    }

    func fetchResource(
        resource: MediaResource,
        reference: MediaResourceReference,
        contentType: MediaResourceUserContentType
    ) -> (Disposable?, Disposable?) {
        let fetchDisposable = fetchedMediaResource(
            mediaBox: account.postbox.mediaBox,
            userLocation: .other,
            userContentType: contentType,
            reference: reference
        ).start()
        let dataDisposable = (account.postbox.mediaBox.resourceData(resource)
        |> map { data -> UIImage? in
            guard data.complete else {
                return nil
            }
            return UIImage(contentsOfFile: data.path)
        }
        |> deliverOnMainQueue).start(next: { image in
            if let image {
                completion(image)
            }
        })
        return (dataDisposable, fetchDisposable)
    }

    switch displayData {
    case let .music(_, _, albumArt, _, _):
        guard let albumArt else {
            completion(nil)
            return (nil, nil)
        }
        let side = CGSize(width: 168.0, height: 168.0)
        let artDisposable = (playerAlbumArt(engine: TelegramEngine(account: account), fileReference: nil, albumArt: albumArt, thumbnail: false, drawPlaceholderWhenEmpty: false)
        |> map { generator -> UIImage? in
            return generator(TransformImageArguments(corners: ImageCorners(), imageSize: side, boundingSize: side, intrinsicInsets: UIEdgeInsets()))?.generateImage()
        }
        |> deliverOnMainQueue).start(next: { image in
            if let image {
                completion(image)
            }
        })
        return (artDisposable, nil)

    case let .voice(author, peer):
        if let targetPeer = author ?? peer, let representation = targetPeer.smallProfileImage {
            let reference: MediaResourceReference
            if let peerRef = PeerReference(targetPeer._asPeer()) {
                reference = .avatar(peer: peerRef, resource: representation.resource)
            } else {
                reference = .standalone(resource: representation.resource)
            }
            return fetchResource(resource: representation.resource, reference: reference, contentType: .avatar)
        }
        completion(nil)
        return (nil, nil)

    case let .instantVideo(author, peer, _):
        if let itemId = item.id as? PeerMessagesMediaPlaylistItemId {
            let metaData = MetaDisposable()
            let metaFetch = MetaDisposable()
            let txDisposable = (account.postbox.transaction { transaction -> (Message, TelegramMediaFile, TelegramMediaImageRepresentation)? in
                guard let message = transaction.getMessage(itemId.messageId) else {
                    return nil
                }
                for media in message.media {
                    if let file = media as? TelegramMediaFile, let rep = file.previewRepresentations.last ?? file.previewRepresentations.first {
                        return (message, file, rep)
                    }
                }
                return nil
            }
            |> deliverOnMainQueue).start(next: { found in
                if let (message, file, rep) = found {
                    let ref = FileMediaReference.message(message: MessageReference(message), media: file).resourceReference(rep.resource)
                    let (d, f) = fetchResource(resource: rep.resource, reference: ref, contentType: .image)
                    metaData.set(d)
                    metaFetch.set(f)
                } else if let targetPeer = author ?? peer, let representation = targetPeer.smallProfileImage {
                    let reference: MediaResourceReference
                    if let peerRef = PeerReference(targetPeer._asPeer()) {
                        reference = .avatar(peer: peerRef, resource: representation.resource)
                    } else {
                        reference = .standalone(resource: representation.resource)
                    }
                    let (d, f) = fetchResource(resource: representation.resource, reference: reference, contentType: .avatar)
                    metaData.set(d)
                    metaFetch.set(f)
                } else {
                    completion(nil)
                }
            })
            metaData.set(txDisposable)
            return (metaData, metaFetch)
        }
        if let targetPeer = author ?? peer, let representation = targetPeer.smallProfileImage {
            let reference: MediaResourceReference
            if let peerRef = PeerReference(targetPeer._asPeer()) {
                reference = .avatar(peer: peerRef, resource: representation.resource)
            } else {
                reference = .standalone(resource: representation.resource)
            }
            return fetchResource(resource: representation.resource, reference: reference, contentType: .avatar)
        }
        completion(nil)
        return (nil, nil)
    }
}

private final class AyuInlineEqualizerView: UIView {
    private var barLayers: [CALayer] = []
    private let weights: [CGFloat] = [0.55, 0.85, 1.0, 0.82, 0.52]
    private let speeds: [Double] = [5.2, 6.8, 7.6, 6.1, 4.9]
    private let offsets: [Double] = [0.0, 1.1, 2.3, 3.6, 4.7]
    private var barColor: UIColor = .white
    private var lastActive = false
    private var lastPhase: Double = 0.0

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        for _ in 0..<5 {
            let bar = CALayer()
            bar.cornerRadius = 1.25
            self.layer.addSublayer(bar)
            self.barLayers.append(bar)
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.render(phase: self.lastPhase, active: self.lastActive, animated: false)
    }

    func setColor(_ color: UIColor) {
        self.barColor = color
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for bar in self.barLayers {
            bar.backgroundColor = color.cgColor
        }
        CATransaction.commit()
    }

    func render(phase: Double, active: Bool, animated: Bool) {
        self.lastPhase = phase
        self.lastActive = active
        let count = self.barLayers.count
        guard count > 0, self.bounds.width > 0.0, self.bounds.height > 0.0 else {
            return
        }
        let barWidth: CGFloat = 2.5
        let spacing: CGFloat = 3.0
        let totalWidth = CGFloat(count) * barWidth + CGFloat(count - 1) * spacing
        let startX = floor((self.bounds.width - totalWidth) * 0.5)
        let maxHeight = self.bounds.height
        let minHeight: CGFloat = 3.5

        CATransaction.begin()
        CATransaction.setDisableActions(!animated)
        if animated {
            CATransaction.setAnimationDuration(0.2)
        }
        for i in 0..<count {
            let height: CGFloat
            if active {
                let primary = sin(phase * self.speeds[i] + self.offsets[i])
                let secondary = sin(phase * (self.speeds[i] * 0.63) + self.offsets[i] * 1.7)
                let normalized = CGFloat((primary * 0.65 + secondary * 0.35 + 1.0) * 0.5)
                let targetMax = minHeight + (maxHeight - minHeight) * self.weights[i]
                height = minHeight + (targetMax - minHeight) * normalized
            } else {
                height = minHeight
            }
            let x = startX + CGFloat(i) * (barWidth + spacing)
            let y = (maxHeight - height) * 0.5
            self.barLayers[i].frame = CGRect(x: x, y: y, width: barWidth, height: height)
        }
        CATransaction.commit()
    }
}

private final class AyuInlineScrubberView: UIView {
    private let elapsedLabel = UILabel()
    private let remainingLabel = UILabel()
    private let trackBackground = UIView()
    private let trackFill = UIView()

    private var duration: Double = 0.0
    private var currentTime: Double = 0.0
    private var scrubbingTime: Double = 0.0
    private var isTracking = false
    private var canSeek = true
    private var fillBaseColor: UIColor = .white

    var onSeek: ((Double) -> Void)?

    override init(frame: CGRect) {
        super.init(frame: frame)

        let font = (AyuGramFontOverride.font(size: 11.0, weight: .medium) ?? UIFont.monospacedDigitSystemFont(ofSize: 11.0, weight: .medium))
        self.elapsedLabel.font = font
        self.elapsedLabel.textAlignment = .left
        self.elapsedLabel.text = "0:00"

        self.remainingLabel.font = font
        self.remainingLabel.textAlignment = .right
        self.remainingLabel.text = "-0:00"

        self.trackBackground.clipsToBounds = true
        self.trackBackground.layer.cornerCurve = .continuous

        self.trackFill.layer.cornerCurve = .continuous

        self.addSubview(self.elapsedLabel)
        self.addSubview(self.remainingLabel)
        self.addSubview(self.trackBackground)
        self.trackBackground.addSubview(self.trackFill)

        let pan = UIPanGestureRecognizer(target: self, action: #selector(self.handlePan(_:)))
        pan.maximumNumberOfTouches = 1
        self.addGestureRecognizer(pan)

        let tap = UITapGestureRecognizer(target: self, action: #selector(self.handleTap(_:)))
        self.addGestureRecognizer(tap)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func applyColors(primary: UIColor, secondary: UIColor) {
        self.fillBaseColor = primary
        self.elapsedLabel.textColor = secondary
        self.remainingLabel.textColor = secondary
        self.trackBackground.backgroundColor = secondary.withAlphaComponent(0.22)
        self.trackFill.backgroundColor = primary.withAlphaComponent(self.isTracking ? 1.0 : 0.85)
    }

    func update(currentTime: Double, duration: Double, canSeek: Bool) {
        self.canSeek = canSeek && duration > 0.0
        self.duration = max(0.0, duration)
        if !self.isTracking {
            self.currentTime = max(0.0, min(self.duration, currentTime))
            self.updateLabelsAndTrack(animated: false)
        }
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.layoutTrack(height: self.isTracking ? 7.0 : 4.0)
    }

    private func layoutTrack(height: CGFloat) {
        let labelWidth: CGFloat = 40.0
        let spacing: CGFloat = 8.0
        self.elapsedLabel.frame = CGRect(x: 0.0, y: 0.0, width: labelWidth, height: self.bounds.height)
        self.remainingLabel.frame = CGRect(x: self.bounds.width - labelWidth, y: 0.0, width: labelWidth, height: self.bounds.height)

        let trackX = labelWidth + spacing
        let trackWidth = max(0.0, self.bounds.width - (labelWidth + spacing) * 2.0)
        let trackY = (self.bounds.height - height) * 0.5
        self.trackBackground.frame = CGRect(x: trackX, y: trackY, width: trackWidth, height: height)
        self.trackBackground.layer.cornerRadius = height * 0.5

        let displayedTime = self.isTracking ? self.scrubbingTime : self.currentTime
        let progress = self.duration > 0.0 ? CGFloat(max(0.0, min(1.0, displayedTime / self.duration))) : 0.0
        self.trackFill.frame = CGRect(x: 0.0, y: 0.0, width: trackWidth * progress, height: height)
        self.trackFill.layer.cornerRadius = height * 0.5
    }

    private func updateLabelsAndTrack(animated: Bool) {
        let displayedTime = self.isTracking ? self.scrubbingTime : self.currentTime
        let remaining = max(0.0, self.duration - displayedTime)
        self.elapsedLabel.text = ayuInlineFormatTime(displayedTime, negative: false)
        self.remainingLabel.text = ayuInlineFormatTime(remaining, negative: true)
        let targetHeight: CGFloat = self.isTracking ? 7.0 : 4.0
        if animated && !UIAccessibility.isReduceMotionEnabled {
            UIView.animate(withDuration: 0.2, delay: 0.0, usingSpringWithDamping: 0.82, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
                self.layoutTrack(height: targetHeight)
                self.trackFill.backgroundColor = self.fillBaseColor.withAlphaComponent(self.isTracking ? 1.0 : 0.85)
            }, completion: nil)
        } else {
            self.layoutTrack(height: targetHeight)
            self.trackFill.backgroundColor = self.fillBaseColor.withAlphaComponent(self.isTracking ? 1.0 : 0.85)
        }
    }

    private func time(for locationX: CGFloat) -> Double {
        let trackFrame = self.trackBackground.frame
        guard trackFrame.width > 0.0, self.duration > 0.0 else {
            return 0.0
        }
        let fraction = max(0.0, min(1.0, (locationX - trackFrame.minX) / trackFrame.width))
        return Double(fraction) * self.duration
    }

    @objc private func handleTap(_ recognizer: UITapGestureRecognizer) {
        guard self.canSeek, recognizer.state == .ended else {
            return
        }
        let target = self.time(for: recognizer.location(in: self).x)
        self.currentTime = target
        self.updateLabelsAndTrack(animated: false)
        self.onSeek?(target)
    }

    @objc private func handlePan(_ recognizer: UIPanGestureRecognizer) {
        guard self.canSeek else {
            return
        }
        let location = recognizer.location(in: self)
        switch recognizer.state {
        case .began:
            self.isTracking = true
            self.scrubbingTime = self.time(for: location.x)
            self.updateLabelsAndTrack(animated: true)
        case .changed:
            self.scrubbingTime = self.time(for: location.x)
            self.updateLabelsAndTrack(animated: false)
        case .ended:
            let target = self.time(for: location.x)
            self.isTracking = false
            self.currentTime = target
            self.updateLabelsAndTrack(animated: true)
            self.onSeek?(target)
        case .cancelled, .failed:
            self.isTracking = false
            self.updateLabelsAndTrack(animated: true)
        default:
            break
        }
    }
}

public final class AyuMusicIslandStore {
    public private(set) static var version: Int = 0

    static func bump() {
        AyuMusicIslandStore.version += 1
    }
}

final class AyuMusicIslandView: UIView, UIGestureRecognizerDelegate {
    static let collapsedHeight: CGFloat = 40.0
    static let expandedHeight: CGFloat = 156.0

    private let artworkView = UIImageView()
    private let titleContainer = UIView()
    private let titleLabel = UILabel()
    private let subtitleLabel = UILabel()
    private let miniPlayButton = UIButton(type: .custom)
    private let closeButton = UIButton(type: .custom)
    private let miniTrack = UIView()
    private let miniFill = UIView()

    private let expandedContainer = UIView()
    private let scrubberView = AyuInlineScrubberView()
    private let previousButton = UIButton(type: .custom)
    private let playButton = UIButton(type: .custom)
    private let nextButton = UIButton(type: .custom)
    private let equalizerView = AyuInlineEqualizerView()

    private var panRecognizer: UIPanGestureRecognizer?
    private var panMode: PanMode = .none
    private var scrubbingTime: Double?
    private var hapticGenerator: UIImpactFeedbackGenerator?

    private enum PanMode {
        case none
        case track
        case scrub
        case collapse
    }

    private(set) var state: AyuInlineMusicState?
    private(set) var isExpanded = false
    private var displayLink: CADisplayLink?
    private var eqPhase: Double = 0.0
    private var lastTick: Double = 0.0
    private var currentArtworkKey: String?
    private var isPlayingIcon: Bool?

    var onTap: (() -> Void)?
    var onLongPress: (() -> Void)?
    var onRequestCollapse: (() -> Void)?
    var onTogglePlayPause: (() -> Void)?
    var onPrevious: (() -> Void)?
    var onNext: (() -> Void)?
    var onSeek: ((Double) -> Void)?
    var onHide: (() -> Void)?

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.clipsToBounds = true

        self.artworkView.contentMode = .scaleAspectFill
        self.artworkView.clipsToBounds = true
        self.artworkView.layer.cornerCurve = .continuous
        self.artworkView.layer.cornerRadius = 6.0
        self.artworkView.isUserInteractionEnabled = false
        self.addSubview(self.artworkView)

        self.titleContainer.isUserInteractionEnabled = false
        self.titleLabel.font = Font.semibold(14.0)
        self.titleLabel.lineBreakMode = .byTruncatingTail
        self.subtitleLabel.font = Font.regular(12.0)
        self.subtitleLabel.lineBreakMode = .byTruncatingTail
        self.titleContainer.addSubview(self.titleLabel)
        self.titleContainer.addSubview(self.subtitleLabel)
        self.addSubview(self.titleContainer)

        self.miniTrack.isUserInteractionEnabled = false
        self.miniTrack.addSubview(self.miniFill)
        self.addSubview(self.miniTrack)

        self.miniPlayButton.addTarget(self, action: #selector(self.playPausePressed), for: .touchUpInside)
        self.addSubview(self.miniPlayButton)

        self.closeButton.addTarget(self, action: #selector(self.closePressed), for: .touchUpInside)
        self.addSubview(self.closeButton)

        self.expandedContainer.alpha = 0.0
        self.expandedContainer.isHidden = true
        self.addSubview(self.expandedContainer)

        self.scrubberView.onSeek = { [weak self] seconds in
            self?.onSeek?(seconds)
        }
        self.expandedContainer.addSubview(self.scrubberView)

        self.previousButton.addTarget(self, action: #selector(self.previousPressed), for: .touchUpInside)
        self.playButton.addTarget(self, action: #selector(self.playPausePressed), for: .touchUpInside)
        self.nextButton.addTarget(self, action: #selector(self.nextPressed), for: .touchUpInside)
        for button in [self.previousButton, self.playButton, self.nextButton] {
            self.expandedContainer.addSubview(button)
        }
        for button in [self.miniPlayButton, self.closeButton, self.previousButton, self.playButton, self.nextButton] {
            button.addTarget(self, action: #selector(self.buttonPressDown(_:)), for: [.touchDown, .touchDragEnter])
            button.addTarget(self, action: #selector(self.buttonPressUp(_:)), for: [.touchUpInside, .touchUpOutside, .touchDragExit, .touchCancel])
        }
        self.expandedContainer.addSubview(self.equalizerView)

        let tap = UITapGestureRecognizer(target: self, action: #selector(self.handleTap(_:)))
        tap.delegate = self
        self.addGestureRecognizer(tap)

        let longPress = UILongPressGestureRecognizer(target: self, action: #selector(self.handleLongPress(_:)))
        longPress.minimumPressDuration = 0.35
        longPress.delegate = self
        self.addGestureRecognizer(longPress)

        let pan = UIPanGestureRecognizer(target: self, action: #selector(self.handlePan(_:)))
        pan.maximumNumberOfTouches = 1
        pan.delegate = self
        self.panRecognizer = pan
        self.addGestureRecognizer(pan)

        self.isAccessibilityElement = false
        self.miniPlayButton.accessibilityTraits = [.button]
        self.closeButton.accessibilityTraits = [.button]
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.displayLink?.invalidate()
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if self.window != nil && self.bounds.width > 0.0 {
            self.resetPendingAnimations(size: self.bounds.size)
        }
        self.updateDisplayLink()
    }

    private func symbol(_ name: String, size: CGFloat, weight: UIImage.SymbolWeight, color: UIColor) -> UIImage? {
        let config = UIImage.SymbolConfiguration(pointSize: size, weight: weight)
        return UIImage(systemName: name, withConfiguration: config)?.withTintColor(color, renderingMode: .alwaysOriginal)
    }

    func apply(state: AyuInlineMusicState, strings: (hide: String, stop: String, play: String, pause: String, previous: String, next: String)) {
        let previous = self.state
        self.state = state

        if previous?.title != state.title || previous?.subtitle != state.subtitle || previous?.primaryTextColor != state.primaryTextColor {
            self.titleLabel.text = state.title
            self.subtitleLabel.text = state.subtitle
            self.titleLabel.textColor = state.primaryTextColor
            self.subtitleLabel.textColor = state.secondaryTextColor
            self.titleContainer.accessibilityLabel = "\(state.title), \(state.subtitle)"
        }
        if previous?.controlColor != state.controlColor || previous == nil {
            let color = state.controlColor
            self.closeButton.setImage(self.symbol("xmark", size: 13.0, weight: .semibold, color: color), for: .normal)
            self.previousButton.setImage(self.symbol("backward.fill", size: 22.0, weight: .regular, color: color), for: .normal)
            self.nextButton.setImage(self.symbol("forward.fill", size: 22.0, weight: .regular, color: color), for: .normal)
            self.miniTrack.backgroundColor = state.secondaryTextColor.withAlphaComponent(0.2)
            self.miniFill.backgroundColor = color
            self.equalizerView.setColor(color)
            self.scrubberView.applyColors(primary: state.primaryTextColor, secondary: state.secondaryTextColor)
            self.isPlayingIcon = nil
            self.artworkView.backgroundColor = state.secondaryTextColor.withAlphaComponent(0.15)
        }
        if self.isPlayingIcon != state.isPlaying {
            self.isPlayingIcon = state.isPlaying
            let name = state.isPlaying ? "pause.fill" : "play.fill"
            self.miniPlayButton.setImage(self.symbol(name, size: 17.0, weight: .regular, color: state.controlColor), for: .normal)
            self.playButton.setImage(self.symbol(name, size: 30.0, weight: .regular, color: state.controlColor), for: .normal)
            let label = state.isPlaying ? strings.pause : strings.play
            self.miniPlayButton.accessibilityLabel = label
            self.playButton.accessibilityLabel = label
        }
        self.closeButton.accessibilityLabel = strings.hide
        self.previousButton.accessibilityLabel = strings.previous
        self.nextButton.accessibilityLabel = strings.next

        self.previousButton.isEnabled = state.hasPrevious
        self.previousButton.alpha = state.hasPrevious ? 1.0 : 0.35
        self.nextButton.isEnabled = state.hasNext
        self.nextButton.alpha = state.hasNext ? 1.0 : 0.35

        self.renderProgress()
        self.updateDisplayLink()
    }

    func applyArtwork(_ image: UIImage?, key: String, animated: Bool) {
        if self.currentArtworkKey == key && self.artworkView.image != nil && image == nil {
            return
        }
        self.currentArtworkKey = key
        if animated && self.artworkView.image != nil {
            UIView.transition(with: self.artworkView, duration: 0.2, options: [.transitionCrossDissolve, .allowUserInteraction], animations: {
                self.artworkView.image = image
            }, completion: nil)
        } else {
            self.artworkView.image = image
        }
    }

    func setExpanded(_ expanded: Bool) {
        guard self.isExpanded != expanded else {
            return
        }
        self.isExpanded = expanded
        if expanded {
            self.expandedContainer.isHidden = false
        }
        self.updateDisplayLink()
    }

    func layout(size: CGSize, animated: Bool) {
        let apply = {
            self.layoutContent(size: size)
        }
        let reduceMotion = UIAccessibility.isReduceMotionEnabled
        if animated && !reduceMotion {
            UIView.animate(withDuration: 0.45, delay: 0.0, usingSpringWithDamping: 0.82, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: apply, completion: nil)
        } else {
            apply()
        }

        let expanded = self.isExpanded
        let contentAnimations = {
            self.expandedContainer.alpha = expanded ? 1.0 : 0.0
            self.expandedContainer.transform = expanded ? .identity : CGAffineTransform(scaleX: 0.92, y: 0.92)
            self.miniPlayButton.alpha = expanded ? 0.0 : 1.0
            self.miniTrack.alpha = expanded ? 0.0 : 1.0
        }
        let contentCompletion: (Bool) -> Void = { _ in
            if !self.isExpanded {
                self.expandedContainer.isHidden = true
            }
        }
        if animated {
            if reduceMotion {
                UIView.animate(withDuration: 0.2, delay: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: contentAnimations, completion: contentCompletion)
            } else if expanded {
                self.expandedContainer.transform = CGAffineTransform(scaleX: 0.92, y: 0.92)
                UIView.animate(withDuration: 0.32, delay: 0.08, options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState], animations: contentAnimations, completion: contentCompletion)
            } else {
                UIView.animate(withDuration: 0.2, delay: 0.0, options: [.curveEaseIn, .allowUserInteraction, .beginFromCurrentState], animations: contentAnimations, completion: contentCompletion)
            }
        } else {
            contentAnimations()
            contentCompletion(true)
        }
    }

    private func layoutContent(size: CGSize) {
        let width = size.width
        let expanded = self.isExpanded

        let closeFrame: CGRect
        let artworkFrame: CGRect
        let titleFrame: CGRect
        if expanded {
            artworkFrame = CGRect(x: 14.0, y: 12.0, width: 56.0, height: 56.0)
            closeFrame = CGRect(x: width - 46.0, y: 10.0, width: 40.0, height: 40.0)
            let titleX = artworkFrame.maxX + 12.0
            titleFrame = CGRect(x: titleX, y: 19.0, width: max(0.0, closeFrame.minX - titleX - 4.0), height: 42.0)
        } else {
            artworkFrame = CGRect(x: 10.0, y: 6.0, width: 28.0, height: 28.0)
            closeFrame = CGRect(x: width - 42.0, y: 0.0, width: 40.0, height: 40.0)
            let titleX = artworkFrame.maxX + 10.0
            titleFrame = CGRect(x: titleX, y: 2.0, width: max(0.0, closeFrame.minX - 40.0 - titleX), height: 36.0)
        }
        self.artworkView.frame = artworkFrame
        self.artworkView.layer.cornerRadius = expanded ? 10.0 : 6.0
        self.closeButton.bounds = CGRect(origin: CGPoint(), size: closeFrame.size)
        self.closeButton.center = CGPoint(x: closeFrame.midX, y: closeFrame.midY)
        self.miniPlayButton.bounds = CGRect(x: 0.0, y: 0.0, width: 40.0, height: 40.0)
        self.miniPlayButton.center = CGPoint(x: width - 62.0, y: 20.0)

        self.titleContainer.bounds = CGRect(origin: CGPoint(), size: titleFrame.size)
        self.titleContainer.center = CGPoint(x: titleFrame.midX, y: titleFrame.midY)
        self.titleContainer.transform = .identity
        self.titleContainer.alpha = 1.0
        let titleFont = expanded ? Font.semibold(16.0) : Font.semibold(14.0)
        let subtitleFont = expanded ? Font.regular(14.0) : Font.regular(12.0)
        self.titleLabel.font = titleFont
        self.subtitleLabel.font = subtitleFont
        let titleHeight = ceil(titleFont.lineHeight)
        let subtitleHeight = ceil(subtitleFont.lineHeight)
        let spacing: CGFloat = expanded ? 3.0 : 1.0
        let totalHeight = titleHeight + spacing + subtitleHeight
        let textY = floor((titleFrame.height - totalHeight) * 0.5)
        self.titleLabel.frame = CGRect(x: 0.0, y: textY, width: titleFrame.width, height: titleHeight)
        self.subtitleLabel.frame = CGRect(x: 0.0, y: textY + titleHeight + spacing, width: titleFrame.width, height: subtitleHeight)

        self.miniTrack.frame = CGRect(x: 0.0, y: AyuMusicIslandView.collapsedHeight - 2.0, width: width, height: 2.0)

        self.expandedContainer.bounds = CGRect(x: 0.0, y: 0.0, width: width, height: AyuMusicIslandView.expandedHeight - 72.0)
        self.expandedContainer.center = CGPoint(x: width * 0.5, y: 72.0 + (AyuMusicIslandView.expandedHeight - 72.0) * 0.5)
        self.scrubberView.frame = CGRect(x: 14.0, y: 6.0, width: width - 28.0, height: 22.0)
        let rowY: CGFloat = 34.0
        let rowHeight: CGFloat = 46.0
        let centerX = floor(width * 0.5)
        self.playButton.bounds = CGRect(x: 0.0, y: 0.0, width: 52.0, height: rowHeight)
        self.playButton.center = CGPoint(x: centerX, y: rowY + rowHeight * 0.5)
        self.previousButton.bounds = CGRect(x: 0.0, y: 0.0, width: 52.0, height: rowHeight)
        self.previousButton.center = CGPoint(x: centerX - 64.0, y: rowY + rowHeight * 0.5)
        self.nextButton.bounds = CGRect(x: 0.0, y: 0.0, width: 52.0, height: rowHeight)
        self.nextButton.center = CGPoint(x: centerX + 64.0, y: rowY + rowHeight * 0.5)
        self.equalizerView.frame = CGRect(x: width - 14.0 - 34.0, y: rowY + 11.0, width: 34.0, height: 24.0)
        self.renderProgress()
    }

    private func currentPosition() -> Double {
        if let scrubbingTime = self.scrubbingTime {
            return scrubbingTime
        }
        return self.state?.livePosition() ?? 0.0
    }

    private func renderProgress() {
        guard let state = self.state else {
            return
        }
        let position = self.currentPosition()
        let fraction = state.duration > 0.0 ? CGFloat(max(0.0, min(1.0, position / state.duration))) : 0.0
        let trackHeight: CGFloat = self.panMode == .scrub ? 4.0 : 2.0
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.miniTrack.frame = CGRect(x: 0.0, y: AyuMusicIslandView.collapsedHeight - trackHeight, width: self.bounds.width, height: trackHeight)
        self.miniFill.frame = CGRect(x: 0.0, y: 0.0, width: self.bounds.width * fraction, height: trackHeight)
        CATransaction.commit()
        if self.isExpanded {
            self.scrubberView.update(currentTime: position, duration: state.duration, canSeek: state.canSeek)
        }
    }

    private func shouldAnimateEqualizer() -> Bool {
        guard let state = self.state else {
            return false
        }
        return state.isPlaying && !ayuInlineIsThermallyConstrained() && !UIAccessibility.isReduceMotionEnabled
    }

    private func updateDisplayLink() {
        let playing = self.state?.isPlaying ?? false
        let needsLink = self.window != nil && (playing || self.scrubbingTime != nil)
        if needsLink {
            let fps = self.isExpanded ? 30 : 10
            if let link = self.displayLink {
                link.preferredFramesPerSecond = fps
            } else {
                let link = CADisplayLink(target: AyuMusicIslandWeakTarget(self), selector: #selector(AyuMusicIslandWeakTarget.tick(_:)))
                link.preferredFramesPerSecond = fps
                link.add(to: .main, forMode: .common)
                self.displayLink = link
            }
        } else if let link = self.displayLink {
            link.invalidate()
            self.displayLink = nil
        }
        if !self.shouldAnimateEqualizer() {
            self.equalizerView.render(phase: self.eqPhase, active: false, animated: true)
        }
        self.renderProgress()
    }

    fileprivate func tick() {
        let now = CACurrentMediaTime()
        let delta = self.lastTick > 0.0 ? min(0.1, now - self.lastTick) : 0.0
        self.lastTick = now
        self.renderProgress()
        if self.isExpanded && self.shouldAnimateEqualizer() {
            self.eqPhase += delta
            self.equalizerView.render(phase: self.eqPhase, active: true, animated: false)
        }
    }

    @objc private func closePressed() {
        if self.isExpanded {
            self.onRequestCollapse?()
        } else {
            self.onHide?()
        }
    }

    @objc private func buttonPressDown(_ sender: UIButton) {
        UIView.animate(withDuration: 0.12, delay: 0.0, options: [.curveEaseOut, .allowUserInteraction, .beginFromCurrentState], animations: {
            sender.transform = CGAffineTransform(scaleX: 0.8, y: 0.8)
        }, completion: nil)
    }

    @objc private func buttonPressUp(_ sender: UIButton) {
        if sender.transform != .identity {
            UISelectionFeedbackGenerator().selectionChanged()
        }
        UIView.animate(withDuration: 0.4, delay: 0.0, usingSpringWithDamping: 0.5, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
            sender.transform = .identity
        }, completion: nil)
    }

    func resetPendingAnimations(size: CGSize) {
        for view in [self, self.expandedContainer, self.artworkView, self.titleContainer, self.closeButton, self.miniPlayButton, self.miniTrack] as [UIView] {
            view.layer.removeAllAnimations()
        }
        self.layout(size: size, animated: false)
    }

    @objc private func previousPressed() {
        self.onPrevious?()
    }

    @objc private func nextPressed() {
        self.onNext?()
    }

    @objc private func playPausePressed() {
        self.onTogglePlayPause?()
    }

    @objc private func handleTap(_ recognizer: UITapGestureRecognizer) {
        guard recognizer.state == .ended else {
            return
        }
        if self.isExpanded {
            let location = recognizer.location(in: self)
            if self.artworkView.frame.insetBy(dx: -6.0, dy: -6.0).contains(location) {
                self.onTap?()
            }
        } else {
            self.onTap?()
        }
    }

    @objc private func handleLongPress(_ recognizer: UILongPressGestureRecognizer) {
        if recognizer.state == .began {
            self.onLongPress?()
        }
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldReceive touch: UITouch) -> Bool {
        var view: UIView? = touch.view
        while let current = view, current !== self {
            if current is UIControl || current === self.scrubberView {
                return false
            }
            view = current.superview
        }
        if self.isExpanded, gestureRecognizer is UILongPressGestureRecognizer {
            return touch.location(in: self).y < 72.0
        }
        return true
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        guard gestureRecognizer === self.panRecognizer, let pan = self.panRecognizer else {
            return super.gestureRecognizerShouldBegin(gestureRecognizer)
        }
        let velocity = pan.velocity(in: self)
        let location = pan.location(in: self)
        if self.isExpanded {
            if location.y > 72.0 {
                return false
            }
            if velocity.y < 0.0 && abs(velocity.y) > abs(velocity.x) {
                return true
            }
            return abs(velocity.x) > abs(velocity.y) * 1.3
        }
        return abs(velocity.x) > abs(velocity.y) * 1.3
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldRequireFailureOf otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        return false
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldBeRequiredToFailBy otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer === self.panRecognizer {
            return otherGestureRecognizer.view !== self && otherGestureRecognizer is UIPanGestureRecognizer
        }
        return false
    }

    @objc private func handlePan(_ recognizer: UIPanGestureRecognizer) {
        let translation = recognizer.translation(in: self)
        let velocity = recognizer.velocity(in: self)
        switch recognizer.state {
        case .began:
            let location = recognizer.location(in: self)
            if self.isExpanded && velocity.y < 0.0 && abs(velocity.y) > abs(velocity.x) {
                self.panMode = .collapse
            } else if !self.isExpanded && location.y >= AyuMusicIslandView.collapsedHeight - 14.0 && (self.state?.canSeek ?? false) {
                self.panMode = .scrub
                self.scrubbingTime = self.scrubTime(at: location.x)
                self.hapticGenerator = UIImpactFeedbackGenerator(style: .light)
                self.hapticGenerator?.impactOccurred()
                self.showScrubbingLabel()
                self.updateDisplayLink()
            } else {
                self.panMode = .track
            }
        case .changed:
            switch self.panMode {
            case .track:
                var offset = translation.x
                let canGo = offset < 0.0 ? (self.state?.hasNext ?? false) : (self.state?.hasPrevious ?? false)
                if !canGo {
                    offset = offset * 0.25
                }
                self.titleContainer.transform = CGAffineTransform(translationX: offset, y: 0.0)
                self.titleContainer.alpha = max(0.25, 1.0 - abs(offset) / max(1.0, self.titleContainer.bounds.width))
            case .scrub:
                self.scrubbingTime = self.scrubTime(at: recognizer.location(in: self).x)
                self.showScrubbingLabel()
                self.renderProgress()
            case .collapse, .none:
                break
            }
        case .ended, .cancelled, .failed:
            let mode = self.panMode
            self.panMode = .none
            switch mode {
            case .track:
                let goNext = translation.x < -50.0 || velocity.x < -500.0
                let goPrevious = translation.x > 50.0 || velocity.x > 500.0
                let cancelled = recognizer.state != .ended
                if !cancelled && goNext && (self.state?.hasNext ?? false) {
                    self.finishTrackSwipe(direction: -1.0, action: self.onNext)
                } else if !cancelled && goPrevious && (self.state?.hasPrevious ?? false) {
                    self.finishTrackSwipe(direction: 1.0, action: self.onPrevious)
                } else {
                    UIView.animate(withDuration: 0.35, delay: 0.0, usingSpringWithDamping: 0.8, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
                        self.titleContainer.transform = .identity
                        self.titleContainer.alpha = 1.0
                    }, completion: nil)
                }
            case .scrub:
                let target = self.scrubbingTime
                self.scrubbingTime = nil
                self.restoreSubtitle()
                if recognizer.state == .ended, let target {
                    self.onSeek?(target)
                }
                self.hapticGenerator = nil
                self.updateDisplayLink()
            case .collapse:
                if recognizer.state == .ended && (translation.y < -24.0 || velocity.y < -400.0) {
                    self.onRequestCollapse?()
                }
            case .none:
                break
            }
        default:
            break
        }
    }

    private func finishTrackSwipe(direction: CGFloat, action: (() -> Void)?) {
        let width = max(1.0, self.titleContainer.bounds.width)
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        UIView.animate(withDuration: 0.16, delay: 0.0, options: [.curveEaseIn, .allowUserInteraction, .beginFromCurrentState], animations: {
            self.titleContainer.transform = CGAffineTransform(translationX: direction * width * 0.6, y: 0.0)
            self.titleContainer.alpha = 0.0
        }, completion: { _ in
            action?()
            self.titleContainer.transform = CGAffineTransform(translationX: -direction * width * 0.4, y: 0.0)
            UIView.animate(withDuration: 0.3, delay: 0.05, usingSpringWithDamping: 0.85, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
                self.titleContainer.transform = .identity
                self.titleContainer.alpha = 1.0
            }, completion: nil)
        })
    }

    private func scrubTime(at x: CGFloat) -> Double {
        guard let state = self.state, state.duration > 0.0, self.bounds.width > 0.0 else {
            return 0.0
        }
        let fraction = max(0.0, min(1.0, x / self.bounds.width))
        return Double(fraction) * state.duration
    }

    private func showScrubbingLabel() {
        guard let state = self.state, let time = self.scrubbingTime else {
            return
        }
        self.subtitleLabel.text = "\(ayuInlineFormatTime(time)) / \(ayuInlineFormatTime(state.duration))"
    }

    private func restoreSubtitle() {
        self.subtitleLabel.text = self.state?.subtitle
    }
}

private final class AyuMusicIslandWeakTarget: NSObject {
    private weak var target: AyuMusicIslandView?

    init(_ target: AyuMusicIslandView) {
        self.target = target
    }

    @objc func tick(_ link: CADisplayLink) {
        if let target = self.target {
            target.tick()
        } else {
            link.invalidate()
        }
    }
}
