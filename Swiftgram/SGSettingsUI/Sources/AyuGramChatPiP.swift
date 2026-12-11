import Foundation
import UIKit
import AVKit
import AVFoundation
import CoreMedia
import CoreVideo
import Display
import SwiftSignalKit
import Postbox
import TelegramCore
import AccountContext
import TelegramPresentationData
import TelegramUIPreferences
import TelegramStringFormatting
import LocalizedPeerData
import SGStrings

private struct AyuGramChatPiPItem: Equatable {
    let id: EngineMessage.Id
    let incoming: Bool
    let author: String
    let text: String
    let time: String
    let service: Bool
}

private final class AyuGramChatPiPPlaybackProxy: NSObject, AVPictureInPictureSampleBufferPlaybackDelegate {
    weak var owner: AyuGramChatPiP?

    func pictureInPictureController(_ pictureInPictureController: AVPictureInPictureController, setPlaying playing: Bool) {
        self.owner?.setFollowing(playing)
    }

    func pictureInPictureControllerTimeRangeForPlayback(_ pictureInPictureController: AVPictureInPictureController) -> CMTimeRange {
        return CMTimeRange(start: .zero, duration: CMTime(seconds: 86400.0, preferredTimescale: 1))
    }

    func pictureInPictureControllerIsPlaybackPaused(_ pictureInPictureController: AVPictureInPictureController) -> Bool {
        return !(self.owner?.following ?? true)
    }

    func pictureInPictureController(_ pictureInPictureController: AVPictureInPictureController, didTransitionToRenderSize newRenderSize: CMVideoDimensions) {
    }

    func pictureInPictureController(_ pictureInPictureController: AVPictureInPictureController, skipByInterval skipInterval: CMTime, completion completionHandler: @escaping () -> Void) {
        self.owner?.scroll(by: skipInterval.seconds < 0.0 ? 3 : -3)
        completionHandler()
    }
}

final class AyuGramChatPiP: NSObject, AVPictureInPictureControllerDelegate {
    static var current: AyuGramChatPiP?

    private let context: AccountContext
    private let peerId: EnginePeer.Id
    private let title: String
    private let isGroup: Bool
    private let openChat: () -> Void
    private let theme: PresentationTheme
    private let strings: PresentationStrings
    private let dateTimeFormat: PresentationDateTimeFormat
    private let nameDisplayOrder: PresentationPersonNameOrder
    private let displayLayer = AVSampleBufferDisplayLayer()
    private let hostView = UIView()
    private let playback = AyuGramChatPiPPlaybackProxy()
    private var controller: AVPictureInPictureController?
    private var possibleObservation: NSKeyValueObservation?
    private var disposable: Disposable?
    private var keepAlive: Foundation.Timer?
    private var items: [AyuGramChatPiPItem] = []
    private var unseen = 0
    private var offset = 0
    private(set) var following = true
    private var pixelBuffer: CVPixelBuffer?
    private var started = false
    private let pointSize = CGSize(width: 320.0, height: 480.0)
    private let scale: CGFloat = 2.0
    private let timeFormatter: DateFormatter

    init(context: AccountContext, peerId: EnginePeer.Id, title: String, isGroup: Bool, openChat: @escaping () -> Void) {
        self.context = context
        self.peerId = peerId
        self.title = title
        self.isGroup = isGroup
        self.openChat = openChat
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        self.theme = presentationData.theme
        self.strings = presentationData.strings
        self.dateTimeFormat = presentationData.dateTimeFormat
        self.nameDisplayOrder = presentationData.nameDisplayOrder
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: presentationData.strings.baseLanguageCode)
        formatter.dateFormat = presentationData.dateTimeFormat.timeFormat == .military ? "HH:mm" : "h:mm a"
        self.timeFormatter = formatter
        super.init()
        self.playback.owner = self
    }

    deinit {
        self.disposable?.dispose()
        self.keepAlive?.invalidate()
        self.possibleObservation?.invalidate()
    }

    func start(failed: @escaping (String) -> Void) {
        guard AVPictureInPictureController.isPictureInPictureSupported() else {
            failed(i18n("Ayu.PiP.Unsupported", self.strings.baseLanguageCode))
            return
        }
        let windows = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap { $0.windows }
        guard let window = windows.first(where: { $0.isKeyWindow }) ?? windows.first else {
            failed(i18n("Ayu.PiP.Failed", self.strings.baseLanguageCode))
            return
        }
        let session = AVAudioSession.sharedInstance()
        if session.category != .playback && session.category != .playAndRecord {
            try? session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
        }
        try? session.setActive(true, options: [])

        self.hostView.frame = CGRect(x: 0.0, y: 0.0, width: 32.0, height: 48.0)
        self.hostView.isUserInteractionEnabled = false
        self.hostView.alpha = 0.02
        self.displayLayer.frame = self.hostView.bounds
        self.displayLayer.videoGravity = .resizeAspect
        self.hostView.layer.addSublayer(self.displayLayer)
        window.insertSubview(self.hostView, at: 0)

        self.render()

        let source = AVPictureInPictureController.ContentSource(sampleBufferDisplayLayer: self.displayLayer, playbackDelegate: self.playback)
        let controller = AVPictureInPictureController(contentSource: source)
        controller.delegate = self
        controller.requiresLinearPlayback = false
        controller.canStartPictureInPictureAutomaticallyFromInline = false
        self.controller = controller

        let begin: () -> Void = { [weak self] in
            guard let self, !self.started, let controller = self.controller else {
                return
            }
            self.started = true
            self.possibleObservation?.invalidate()
            self.possibleObservation = nil
            controller.startPictureInPicture()
        }
        if controller.isPictureInPicturePossible {
            DispatchQueue.main.async(execute: begin)
        } else {
            self.possibleObservation = controller.observe(\.isPictureInPicturePossible, options: [.new]) { controller, _ in
                if controller.isPictureInPicturePossible {
                    DispatchQueue.main.async(execute: begin)
                }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 4.0) { [weak self] in
                guard let self, !self.started else {
                    return
                }
                failed(i18n("Ayu.PiP.Failed", self.strings.baseLanguageCode))
                self.teardown()
            }
        }

        let accountPeerId = self.context.account.peerId
        let contentSettings = self.context.currentContentSettings.with { $0 }
        let strings = self.strings
        let nameDisplayOrder = self.nameDisplayOrder
        let dateTimeFormat = self.dateTimeFormat
        let formatter = self.timeFormatter
        self.disposable = (self.context.account.viewTracker.aroundMessageHistoryViewForLocation(.peer(peerId: self.peerId, threadId: nil), index: .upperBound, anchorIndex: .upperBound, count: 60, fixedCombinedReadStates: nil)
        |> map { view, _, _ -> [AyuGramChatPiPItem] in
            return view.entries.map { entry -> AyuGramChatPiPItem in
                let message = EngineMessage(entry.message)
                let description = descriptionStringForMessage(contentSettings: contentSettings, message: message, strings: strings, nameDisplayOrder: nameDisplayOrder, dateTimeFormat: dateTimeFormat, accountPeerId: accountPeerId).0.string
                let service = entry.message.media.contains(where: { $0 is TelegramMediaAction })
                let author = message.author?.compactDisplayTitle ?? ""
                return AyuGramChatPiPItem(id: message.id, incoming: message.flags.contains(.Incoming), author: author, text: description, time: formatter.string(from: Date(timeIntervalSince1970: TimeInterval(message.timestamp))), service: service)
            }
        }
        |> distinctUntilChanged
        |> deliverOnMainQueue).startStrict(next: { [weak self] items in
            self?.update(items)
        })

        let timer = Foundation.Timer(timeInterval: 2.0, repeats: true, block: { [weak self] _ in
            self?.enqueue()
        })
        RunLoop.main.add(timer, forMode: .common)
        self.keepAlive = timer
    }

    private func update(_ items: [AyuGramChatPiPItem]) {
        let previousLast = self.items.last?.id
        let added: Int
        if let previousLast, let index = items.firstIndex(where: { $0.id == previousLast }) {
            added = items.count - 1 - index
        } else {
            added = 0
        }
        self.items = items
        if !self.following && added > 0 {
            self.offset += added
            self.unseen += added
        }
        self.offset = max(0, min(self.offset, max(0, items.count - 1)))
        self.render()
    }

    func setFollowing(_ following: Bool) {
        self.following = following
        if following {
            self.offset = 0
            self.unseen = 0
        }
        self.render()
        self.controller?.invalidatePlaybackState()
    }

    func scroll(by delta: Int) {
        let next = max(0, min(max(0, self.items.count - 1), self.offset + delta))
        self.offset = next
        self.following = next == 0
        if next == 0 {
            self.unseen = 0
        }
        self.render()
        self.controller?.invalidatePlaybackState()
    }

    func stop() {
        if let controller = self.controller, controller.isPictureInPictureActive {
            controller.stopPictureInPicture()
        } else {
            self.teardown()
        }
    }

    private func teardown() {
        self.disposable?.dispose()
        self.disposable = nil
        self.keepAlive?.invalidate()
        self.keepAlive = nil
        self.possibleObservation?.invalidate()
        self.possibleObservation = nil
        self.displayLayer.flushAndRemoveImage()
        self.hostView.removeFromSuperview()
        self.controller = nil
        if AyuGramChatPiP.current === self {
            AyuGramChatPiP.current = nil
        }
    }

    func pictureInPictureController(_ pictureInPictureController: AVPictureInPictureController, restoreUserInterfaceForPictureInPictureStopWithCompletionHandler completionHandler: @escaping (Bool) -> Void) {
        self.openChat()
        completionHandler(true)
    }

    func pictureInPictureControllerDidStopPictureInPicture(_ pictureInPictureController: AVPictureInPictureController) {
        self.teardown()
    }

    func pictureInPictureController(_ pictureInPictureController: AVPictureInPictureController, failedToStartPictureInPictureWithError error: Error) {
        self.teardown()
    }

    private func makePixelBuffer() -> CVPixelBuffer? {
        if let pixelBuffer = self.pixelBuffer {
            return pixelBuffer
        }
        let width = Int(self.pointSize.width * self.scale)
        let height = Int(self.pointSize.height * self.scale)
        let attributes: [String: Any] = [
            kCVPixelBufferCGImageCompatibilityKey as String: true,
            kCVPixelBufferCGBitmapContextCompatibilityKey as String: true,
            kCVPixelBufferIOSurfacePropertiesKey as String: [String: Any]()
        ]
        var buffer: CVPixelBuffer?
        CVPixelBufferCreate(kCFAllocatorDefault, width, height, kCVPixelFormatType_32BGRA, attributes as CFDictionary, &buffer)
        self.pixelBuffer = buffer
        return buffer
    }

    private func render() {
        guard let buffer = self.makePixelBuffer() else {
            return
        }
        CVPixelBufferLockBaseAddress(buffer, [])
        defer {
            CVPixelBufferUnlockBaseAddress(buffer, [])
        }
        let width = CVPixelBufferGetWidth(buffer)
        let height = CVPixelBufferGetHeight(buffer)
        guard let context = CGContext(data: CVPixelBufferGetBaseAddress(buffer), width: width, height: height, bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(buffer), space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else {
            return
        }
        context.translateBy(x: 0.0, y: CGFloat(height))
        context.scaleBy(x: self.scale, y: -self.scale)
        UIGraphicsPushContext(context)
        self.draw(size: self.pointSize)
        UIGraphicsPopContext()
        self.enqueue()
    }

    private func enqueue() {
        guard let buffer = self.pixelBuffer else {
            return
        }
        if self.displayLayer.status == .failed {
            self.displayLayer.flush()
        }
        var format: CMVideoFormatDescription?
        CMVideoFormatDescriptionCreateForImageBuffer(allocator: kCFAllocatorDefault, imageBuffer: buffer, formatDescriptionOut: &format)
        guard let format else {
            return
        }
        var timing = CMSampleTimingInfo(duration: CMTime(value: 1, timescale: 30), presentationTimeStamp: CMClockGetTime(CMClockGetHostTimeClock()), decodeTimeStamp: .invalid)
        var sample: CMSampleBuffer?
        CMSampleBufferCreateReadyWithImageBuffer(allocator: kCFAllocatorDefault, imageBuffer: buffer, formatDescription: format, sampleTiming: &timing, sampleBufferOut: &sample)
        guard let sample else {
            return
        }
        if let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: true), CFArrayGetCount(attachments) > 0 {
            let dictionary = unsafeBitCast(CFArrayGetValueAtIndex(attachments, 0), to: CFMutableDictionary.self)
            CFDictionarySetValue(dictionary, Unmanaged.passUnretained(kCMSampleAttachmentKey_DisplayImmediately).toOpaque(), Unmanaged.passUnretained(kCFBooleanTrue).toOpaque())
        }
        self.displayLayer.enqueue(sample)
    }

    private func bubbleColor(_ incoming: Bool) -> UIColor {
        let parted = incoming ? self.theme.chat.message.incoming : self.theme.chat.message.outgoing
        return parted.bubble.withoutWallpaper.fill.first ?? (incoming ? self.theme.list.itemBlocksBackgroundColor : self.theme.list.itemAccentColor)
    }

    private func draw(size: CGSize) {
        let theme = self.theme
        let dark = theme.overallDarkAppearance
        let background = theme.list.plainBackgroundColor
        background.setFill()
        UIRectFill(CGRect(origin: .zero, size: size))

        let barHeight: CGFloat = 40.0
        let side: CGFloat = 10.0
        let maxBubble = floor(size.width * 0.78)
        let textFont = (AyuGramFontOverride.font(size: 15.0, weight: .regular) ?? UIFont.systemFont(ofSize: 15.0))
        let nameFont = (AyuGramFontOverride.font(size: 12.5, weight: .semibold) ?? UIFont.systemFont(ofSize: 12.5, weight: .semibold))
        let timeFont = (AyuGramFontOverride.font(size: 10.5, weight: .regular) ?? UIFont.systemFont(ofSize: 10.5))
        let serviceFont = (AyuGramFontOverride.font(size: 12.5, weight: .medium) ?? UIFont.systemFont(ofSize: 12.5, weight: .medium))

        var y = size.height - 10.0
        if !self.following && self.unseen > 0 {
            y -= 30.0
        }
        let visible = self.items.count - self.offset
        var index = visible - 1
        while index >= 0 && y > barHeight {
            let item = self.items[index]
            index -= 1
            if item.service {
                let paragraph = NSMutableParagraphStyle()
                paragraph.alignment = .center
                let text = NSAttributedString(string: item.text, attributes: [.font: serviceFont, .foregroundColor: UIColor.white, .paragraphStyle: paragraph])
                let bounds = text.boundingRect(with: CGSize(width: size.width - 60.0, height: 60.0), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
                let pill = CGRect(x: floor((size.width - bounds.width) / 2.0) - 10.0, y: y - ceil(bounds.height) - 8.0, width: ceil(bounds.width) + 20.0, height: ceil(bounds.height) + 8.0)
                UIColor(white: 0.0, alpha: dark ? 0.35 : 0.22).setFill()
                UIBezierPath(roundedRect: pill, cornerRadius: min(12.0, pill.height / 2.0)).fill()
                text.draw(with: pill.insetBy(dx: 10.0, dy: 4.0), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
                y = pill.minY - 8.0
                continue
            }
            let parted = item.incoming ? theme.chat.message.incoming : theme.chat.message.outgoing
            let textColor = parted.primaryTextColor
            let secondary = parted.secondaryTextColor
            let showName = self.isGroup && item.incoming && !item.author.isEmpty
            let contentWidth = maxBubble - 24.0
            let body = NSAttributedString(string: item.text.isEmpty ? " " : item.text, attributes: [.font: textFont, .foregroundColor: textColor])
            let bodyBounds = body.boundingRect(with: CGSize(width: contentWidth, height: 18.0 * 10.0), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
            let name = NSAttributedString(string: item.author, attributes: [.font: nameFont, .foregroundColor: parted.accentTextColor])
            let nameBounds = showName ? name.boundingRect(with: CGSize(width: contentWidth, height: 16.0), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil) : .zero
            let time = NSAttributedString(string: item.time, attributes: [.font: timeFont, .foregroundColor: secondary])
            let timeSize = time.size()
            var bubbleWidth = max(ceil(bodyBounds.width), showName ? ceil(nameBounds.width) : 0.0)
            let lastLineFits = bubbleWidth + timeSize.width + 8.0 <= contentWidth
            var bubbleHeight = ceil(bodyBounds.height) + 14.0 + (showName ? ceil(nameBounds.height) + 2.0 : 0.0)
            if lastLineFits {
                bubbleWidth += timeSize.width + 8.0
            } else {
                bubbleHeight += timeSize.height
            }
            bubbleWidth = min(maxBubble, max(bubbleWidth + 24.0, 54.0))
            let x = item.incoming ? side : size.width - side - bubbleWidth
            let frame = CGRect(x: x, y: y - bubbleHeight, width: bubbleWidth, height: bubbleHeight)
            self.bubbleColor(item.incoming).setFill()
            UIBezierPath(roundedRect: frame, cornerRadius: 16.0).fill()
            var textY = frame.minY + 7.0
            if showName {
                name.draw(with: CGRect(x: frame.minX + 12.0, y: textY, width: contentWidth, height: ceil(nameBounds.height)), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
                textY += ceil(nameBounds.height) + 2.0
            }
            body.draw(with: CGRect(x: frame.minX + 12.0, y: textY, width: contentWidth, height: ceil(bodyBounds.height)), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
            time.draw(at: CGPoint(x: frame.maxX - 10.0 - timeSize.width, y: frame.maxY - 5.0 - timeSize.height))
            y = frame.minY - 6.0
        }

        if self.items.isEmpty {
            let paragraph = NSMutableParagraphStyle()
            paragraph.alignment = .center
            let text = NSAttributedString(string: i18n("Ayu.PiP.Empty", self.strings.baseLanguageCode), attributes: [.font: (AyuGramFontOverride.font(size: 14.0, weight: .regular) ?? UIFont.systemFont(ofSize: 14.0)), .foregroundColor: theme.list.itemSecondaryTextColor, .paragraphStyle: paragraph])
            text.draw(with: CGRect(x: 20.0, y: size.height / 2.0 - 10.0, width: size.width - 40.0, height: 40.0), options: [.usesLineFragmentOrigin], context: nil)
        }

        if !self.following && self.unseen > 0 {
            let paragraph = NSMutableParagraphStyle()
            paragraph.alignment = .center
            let text = NSAttributedString(string: "↓ " + i18n("Ayu.PiP.New", self.strings.baseLanguageCode, "\(self.unseen)"), attributes: [.font: (AyuGramFontOverride.font(size: 12.5, weight: .semibold) ?? UIFont.systemFont(ofSize: 12.5, weight: .semibold)), .foregroundColor: UIColor.white, .paragraphStyle: paragraph])
            let textSize = text.size()
            let pill = CGRect(x: floor((size.width - textSize.width) / 2.0) - 12.0, y: size.height - 34.0, width: ceil(textSize.width) + 24.0, height: 24.0)
            theme.list.itemAccentColor.setFill()
            UIBezierPath(roundedRect: pill, cornerRadius: 12.0).fill()
            text.draw(with: CGRect(x: pill.minX, y: pill.minY + floor((24.0 - textSize.height) / 2.0), width: pill.width, height: textSize.height), options: [.usesLineFragmentOrigin], context: nil)
        }

        let barRect = CGRect(x: 0.0, y: 0.0, width: size.width, height: barHeight)
        (dark ? UIColor(white: 0.12, alpha: 0.96) : UIColor(white: 0.97, alpha: 0.96)).setFill()
        UIRectFill(barRect)
        UIColor(white: dark ? 1.0 : 0.0, alpha: 0.1).setFill()
        UIRectFill(CGRect(x: 0.0, y: barHeight - 0.5, width: size.width, height: 0.5))
        theme.list.itemSecondaryTextColor.withAlphaComponent(0.5).setFill()
        UIBezierPath(roundedRect: CGRect(x: size.width / 2.0 - 18.0, y: 6.0, width: 36.0, height: 4.0), cornerRadius: 2.0).fill()
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        paragraph.lineBreakMode = .byTruncatingTail
        let titleText = NSAttributedString(string: self.title, attributes: [.font: (AyuGramFontOverride.font(size: 13.0, weight: .semibold) ?? UIFont.systemFont(ofSize: 13.0, weight: .semibold)), .foregroundColor: theme.list.itemPrimaryTextColor, .paragraphStyle: paragraph])
        titleText.draw(with: CGRect(x: 16.0, y: 15.0, width: size.width - 32.0, height: 18.0), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
    }
}

public func ayuGramOpenChatPiP(context: AccountContext, peerId: EnginePeer.Id, title: String, isGroup: Bool, present: @escaping (String) -> Void, openChat: @escaping () -> Void) {
    if let current = AyuGramChatPiP.current {
        current.stop()
    }
    let pip = AyuGramChatPiP(context: context, peerId: peerId, title: title, isGroup: isGroup, openChat: openChat)
    AyuGramChatPiP.current = pip
    pip.start(failed: { text in
        present(text)
        if AyuGramChatPiP.current === pip {
            AyuGramChatPiP.current = nil
        }
    })
}
