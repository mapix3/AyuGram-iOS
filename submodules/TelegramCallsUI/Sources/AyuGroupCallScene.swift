import Foundation
import UIKit
import AVFoundation
import Photos
import SwiftSignalKit
import TelegramCore
import AccountContext
import AvatarNode
import LocalizedPeerData

final class AyuGroupCallScene {
    fileprivate struct Snapshot: Equatable {
        var time: Double
        var order: [EnginePeer.Id]
        var speaking: Set<EnginePeer.Id>
        var others: Int

        func sameState(as other: Snapshot) -> Bool {
            return self.order == other.order && self.speaking == other.speaking && self.others == other.others
        }
    }

    private static var current: AyuGroupCallScene?

    private static let slots = 4

    private let account: Account
    private let title: String
    private let othersFormat: String
    private let startTime = CACurrentMediaTime()
    private var disposable: Disposable?
    private var peers: [EnginePeer.Id: EnginePeer] = [:]
    private var visible: [EnginePeer.Id] = []
    private var snapshots: [Snapshot] = []

    private init(account: Account, title: String, languageCode: String) {
        self.account = account
        self.title = title
        if languageCode == "uk" {
            self.othersFormat = "і ще %d"
        } else if languageCode == "ru" || languageCode == "be" {
            self.othersFormat = "и ещё %d"
        } else {
            self.othersFormat = "and %d others"
        }
    }

    static func start(call: PresentationGroupCall, title: String, languageCode: String) {
        AyuGroupCallScene.current?.disposable?.dispose()
        let scene = AyuGroupCallScene(account: call.accountContext.account, title: title, languageCode: languageCode)
        AyuGroupCallScene.current = scene
        scene.disposable = (call.members
        |> deliverOnMainQueue).startStrict(next: { [weak scene] members in
            guard let scene, let members else {
                return
            }
            scene.update(members: members)
        })
    }

    static func takeCurrent() -> AyuGroupCallScene? {
        guard let scene = AyuGroupCallScene.current else {
            return nil
        }
        AyuGroupCallScene.current = nil
        scene.disposable?.dispose()
        scene.disposable = nil
        return scene
    }

    private func update(members: PresentationGroupCallMembers) {
        var order: [EnginePeer.Id] = []
        for participant in members.participants {
            guard let peer = participant.peer else {
                continue
            }
            self.peers[peer.id] = peer
            order.append(peer.id)
        }
        let present = Set(order)
        self.visible.removeAll(where: { !present.contains($0) })
        for id in order where self.visible.count < AyuGroupCallScene.slots && !self.visible.contains(id) {
            self.visible.append(id)
        }
        let speakers = order.filter { members.speakingParticipants.contains($0) }
        for id in speakers.reversed() where !self.visible.contains(id) {
            if self.visible.count >= AyuGroupCallScene.slots {
                if let index = self.visible.lastIndex(where: { !members.speakingParticipants.contains($0) }) {
                    self.visible.remove(at: index)
                } else {
                    self.visible.removeLast()
                }
            }
            self.visible.insert(id, at: 0)
        }
        let total = max(members.totalCount, order.count)
        let snapshot = Snapshot(time: CACurrentMediaTime() - self.startTime, order: self.visible, speaking: members.speakingParticipants.intersection(Set(self.visible)), others: max(0, total - self.visible.count))
        if let last = self.snapshots.last, last.sameState(as: snapshot) {
            return
        }
        self.snapshots.append(snapshot)
    }

    func render(audioURL: URL, duration: Double) {
        let ids = Array(Set(self.snapshots.flatMap { $0.order }))
        let avatarSide: CGFloat = 220.0
        let signals: [Signal<(EnginePeer.Id, UIImage?), NoError>] = ids.compactMap { id in
            guard let peer = self.peers[id] else {
                return nil
            }
            return peerAvatarCompleteImage(account: self.account, peer: peer, size: CGSize(width: avatarSide, height: avatarSide), font: avatarPlaceholderFont(size: 80.0))
            |> filter { $0 != nil }
            |> take(1)
            |> timeout(5.0, queue: Queue.mainQueue(), alternate: .single(nil))
            |> map { image in
                return (id, image)
            }
        }
        let names = self.peers.mapValues { $0.compactDisplayTitle }
        let snapshots = self.snapshots
        let title = self.title
        let othersFormat = self.othersFormat
        let _ = (combineLatest(signals)
        |> take(1)
        |> deliverOn(Queue.concurrentDefaultQueue())).startStandalone(next: { pairs in
            var avatars: [EnginePeer.Id: UIImage] = [:]
            for (id, image) in pairs {
                if let image {
                    avatars[id] = image
                }
            }
            let renderer = AyuGroupCallSceneRenderer(title: title, othersFormat: othersFormat, names: names, avatars: avatars, snapshots: snapshots)
            renderer.run(audioURL: audioURL, duration: duration)
        })
    }
}

private final class AyuGroupCallSceneRenderer {
    private let side = 720
    private let fps: Int32 = 30
    private let transition: Double = 0.35
    private let title: String
    private let othersFormat: String
    private let names: [EnginePeer.Id: String]
    private let avatars: [EnginePeer.Id: UIImage]
    private let snapshots: [AyuGroupCallScene.Snapshot]

    init(title: String, othersFormat: String, names: [EnginePeer.Id: String], avatars: [EnginePeer.Id: UIImage], snapshots: [AyuGroupCallScene.Snapshot]) {
        self.title = title
        self.othersFormat = othersFormat
        self.names = names
        self.avatars = avatars
        self.snapshots = snapshots
    }

    func run(audioURL: URL, duration: Double) {
        let directory = URL(fileURLWithPath: NSTemporaryDirectory())
        let token = UUID().uuidString
        let videoURL = directory.appendingPathComponent("ayu-scene-\(token).mov")
        let outputURL = directory.appendingPathComponent("ayu-scene-\(token).mp4")
        guard duration > 0.5, self.writeVideo(to: videoURL, duration: duration) else {
            try? FileManager.default.removeItem(at: videoURL)
            return
        }
        self.mux(videoURL: videoURL, audioURL: audioURL, outputURL: outputURL, completion: { success in
            try? FileManager.default.removeItem(at: videoURL)
            guard success else {
                try? FileManager.default.removeItem(at: outputURL)
                return
            }
            PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
                guard status == .authorized || status == .limited else {
                    try? FileManager.default.removeItem(at: outputURL)
                    return
                }
                PHPhotoLibrary.shared().performChanges({
                    let _ = PHAssetChangeRequest.creationRequestForAssetFromVideo(atFileURL: outputURL)
                }, completionHandler: { _, _ in
                    try? FileManager.default.removeItem(at: outputURL)
                })
            }
        })
    }

    private func writeVideo(to url: URL, duration: Double) -> Bool {
        guard let writer = try? AVAssetWriter(outputURL: url, fileType: .mov) else {
            return false
        }
        let settings: [String: Any] = [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: self.side,
            AVVideoHeightKey: self.side,
            AVVideoCompressionPropertiesKey: [
                AVVideoAverageBitRateKey: 1_200_000,
                AVVideoMaxKeyFrameIntervalKey: Int(self.fps) * 2
            ]
        ]
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        input.expectsMediaDataInRealTime = false
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: self.side,
            kCVPixelBufferHeightKey as String: self.side
        ])
        guard writer.canAdd(input) else {
            return false
        }
        writer.add(input)
        guard writer.startWriting() else {
            return false
        }
        writer.startSession(atSourceTime: .zero)

        let frameCount = max(1, Int((duration * Double(self.fps)).rounded(.up)))
        var snapshotIndex = -1
        var currentBuffer: CVPixelBuffer?
        var bufferIsStatic = false
        for frame in 0 ..< frameCount {
            let time = Double(frame) / Double(self.fps)
            var nextIndex = snapshotIndex
            while nextIndex + 1 < self.snapshots.count && self.snapshots[nextIndex + 1].time <= time {
                nextIndex += 1
            }
            let changed = nextIndex != snapshotIndex
            snapshotIndex = nextIndex
            let progress = snapshotIndex >= 0 ? min(1.0, max(0.0, (time - self.snapshots[snapshotIndex].time) / self.transition)) : 1.0
            let animating = snapshotIndex > 0 && progress < 1.0
            if currentBuffer == nil || changed || animating || !bufferIsStatic {
                guard let pool = adaptor.pixelBufferPool else {
                    writer.cancelWriting()
                    return false
                }
                var buffer: CVPixelBuffer?
                CVPixelBufferPoolCreatePixelBuffer(nil, pool, &buffer)
                guard let buffer else {
                    writer.cancelWriting()
                    return false
                }
                let current = snapshotIndex >= 0 ? self.snapshots[snapshotIndex] : nil
                let previous = snapshotIndex > 0 ? self.snapshots[snapshotIndex - 1] : nil
                self.draw(previous: previous, current: current, progress: progress, into: buffer)
                currentBuffer = buffer
                bufferIsStatic = !animating
            }
            while !input.isReadyForMoreMediaData {
                if writer.status != .writing {
                    return false
                }
                usleep(2000)
            }
            guard let currentBuffer, adaptor.append(currentBuffer, withPresentationTime: CMTime(value: CMTimeValue(frame), timescale: self.fps)) else {
                writer.cancelWriting()
                return false
            }
        }
        input.markAsFinished()
        let semaphore = DispatchSemaphore(value: 0)
        writer.endSession(atSourceTime: CMTime(seconds: duration, preferredTimescale: 600))
        writer.finishWriting {
            semaphore.signal()
        }
        semaphore.wait()
        return writer.status == .completed
    }

    private func mux(videoURL: URL, audioURL: URL, outputURL: URL, completion: @escaping (Bool) -> Void) {
        let videoAsset = AVURLAsset(url: videoURL)
        let audioAsset = AVURLAsset(url: audioURL)
        let composition = AVMutableComposition()
        guard let videoTrack = videoAsset.tracks(withMediaType: .video).first, let compositionVideo = composition.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid) else {
            completion(false)
            return
        }
        let videoRange = CMTimeRange(start: .zero, duration: videoAsset.duration)
        guard (try? compositionVideo.insertTimeRange(videoRange, of: videoTrack, at: .zero)) != nil else {
            completion(false)
            return
        }
        if let audioTrack = audioAsset.tracks(withMediaType: .audio).first, let compositionAudio = composition.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) {
            let audioDuration = CMTimeMinimum(audioAsset.duration, videoAsset.duration)
            let _ = try? compositionAudio.insertTimeRange(CMTimeRange(start: .zero, duration: audioDuration), of: audioTrack, at: .zero)
        }
        guard let session = AVAssetExportSession(asset: composition, presetName: AVAssetExportPresetPassthrough) else {
            completion(false)
            return
        }
        session.outputURL = outputURL
        session.outputFileType = .mp4
        session.shouldOptimizeForNetworkUse = true
        session.exportAsynchronously {
            completion(session.status == .completed)
        }
    }

    private func tileFrames(count: Int) -> [CGRect] {
        guard count > 0 else {
            return []
        }
        let side = CGFloat(self.side)
        let gap: CGFloat = 28.0
        let top: CGFloat = 104.0
        let bottom: CGFloat = side - 88.0
        let columns = count == 1 ? 1 : 2
        let rows = (count + 1) / 2
        let width = count == 1 ? side * 0.56 : (side - gap * 3.0) / 2.0
        let areaHeight = bottom - top
        let height = min(rows == 1 ? width * 1.05 : (areaHeight - gap) / 2.0, width * 1.1)
        let totalHeight = CGFloat(rows) * height + CGFloat(rows - 1) * gap
        let startY = top + (areaHeight - totalHeight) / 2.0
        var frames: [CGRect] = []
        for index in 0 ..< count {
            let row = index / 2
            let column = index % 2
            let itemsInRow = (row == rows - 1 && count % 2 == 1) ? 1 : columns
            let rowWidth = CGFloat(itemsInRow) * width + CGFloat(itemsInRow - 1) * gap
            let startX = (side - rowWidth) / 2.0
            let x = startX + CGFloat(itemsInRow == 1 ? 0 : column) * (width + gap)
            frames.append(CGRect(x: x, y: startY + CGFloat(row) * (height + gap), width: width, height: height))
        }
        return frames
    }

    private struct Tile {
        var id: EnginePeer.Id
        var rect: CGRect
        var alpha: CGFloat
        var glow: CGFloat
    }

    private func ease(_ value: Double) -> CGFloat {
        let clamped = min(1.0, max(0.0, value))
        return CGFloat(1.0 - pow(1.0 - clamped, 3.0))
    }

    private func lerp(_ a: CGRect, _ b: CGRect, _ p: CGFloat) -> CGRect {
        return CGRect(x: a.minX + (b.minX - a.minX) * p, y: a.minY + (b.minY - a.minY) * p, width: a.width + (b.width - a.width) * p, height: a.height + (b.height - a.height) * p)
    }

    private func scaled(_ rect: CGRect, _ factor: CGFloat) -> CGRect {
        return CGRect(x: rect.midX - rect.width * factor / 2.0, y: rect.midY - rect.height * factor / 2.0, width: rect.width * factor, height: rect.height * factor)
    }

    private func tiles(previous: AyuGroupCallScene.Snapshot?, current: AyuGroupCallScene.Snapshot, progress: Double) -> [Tile] {
        let currentFrames = self.tileFrames(count: current.order.count)
        guard let previous, progress < 1.0 else {
            return current.order.enumerated().map { index, id in
                return Tile(id: id, rect: currentFrames[index], alpha: 1.0, glow: current.speaking.contains(id) ? 1.0 : 0.0)
            }
        }
        let previousFrames = self.tileFrames(count: previous.order.count)
        let move = self.ease(progress)
        let glowProgress = self.ease(progress * self.transition / 0.2)
        var result: [Tile] = []
        for (index, id) in previous.order.enumerated() where !current.order.contains(id) {
            result.append(Tile(id: id, rect: self.scaled(previousFrames[index], 1.0 - 0.25 * move), alpha: 1.0 - move, glow: 0.0))
        }
        for (index, id) in current.order.enumerated() {
            let wasSpeaking: CGFloat = previous.speaking.contains(id) ? 1.0 : 0.0
            let isSpeaking: CGFloat = current.speaking.contains(id) ? 1.0 : 0.0
            let glow = wasSpeaking + (isSpeaking - wasSpeaking) * glowProgress
            if let previousIndex = previous.order.firstIndex(of: id) {
                result.append(Tile(id: id, rect: self.lerp(previousFrames[previousIndex], currentFrames[index], move), alpha: 1.0, glow: glow))
            } else {
                result.append(Tile(id: id, rect: self.scaled(currentFrames[index], 0.75 + 0.25 * move), alpha: move, glow: isSpeaking * move))
            }
        }
        return result
    }

    private func draw(previous: AyuGroupCallScene.Snapshot?, current: AyuGroupCallScene.Snapshot?, progress: Double, into buffer: CVPixelBuffer) {
        CVPixelBufferLockBaseAddress(buffer, [])
        defer {
            CVPixelBufferUnlockBaseAddress(buffer, [])
        }
        guard let context = CGContext(data: CVPixelBufferGetBaseAddress(buffer), width: self.side, height: self.side, bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(buffer), space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else {
            return
        }
        let side = CGFloat(self.side)
        context.translateBy(x: 0.0, y: side)
        context.scaleBy(x: 1.0, y: -1.0)
        UIGraphicsPushContext(context)
        defer {
            UIGraphicsPopContext()
        }

        context.setFillColor(UIColor.black.cgColor)
        context.fill(CGRect(x: 0.0, y: 0.0, width: side, height: side))

        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        paragraph.lineBreakMode = .byTruncatingTail
        let titleAttributes: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 34.0, weight: .bold), .foregroundColor: UIColor.white, .paragraphStyle: paragraph]
        (self.title as NSString).draw(in: CGRect(x: 40.0, y: 34.0, width: side - 80.0, height: 44.0), withAttributes: titleAttributes)

        guard let current else {
            return
        }
        let green = UIColor(red: 0.37, green: 0.88, blue: 0.23, alpha: 1.0)
        let white = UIColor(white: 1.0, alpha: 0.9)
        for tile in self.tiles(previous: previous, current: current, progress: progress) {
            let frame = tile.rect
            let scale = frame.width / max(1.0, self.tileFrames(count: max(1, current.order.count)).first?.width ?? frame.width)
            context.saveGState()
            context.setAlpha(tile.alpha)
            context.beginTransparencyLayer(auxiliaryInfo: nil)

            let path = UIBezierPath(roundedRect: frame, cornerRadius: 30.0 * scale)
            context.setFillColor(UIColor(white: 0.11, alpha: 1.0).cgColor)
            context.addPath(path.cgPath)
            context.fillPath()

            let borderColor = self.mix(white, green, tile.glow)
            context.saveGState()
            if tile.glow > 0.01 {
                context.setShadow(offset: .zero, blur: 22.0 * tile.glow, color: green.withAlphaComponent(0.9 * tile.glow).cgColor)
            }
            context.setStrokeColor(borderColor.cgColor)
            context.setLineWidth(5.0 + 3.0 * tile.glow)
            context.addPath(path.cgPath)
            context.strokePath()
            context.restoreGState()

            let avatarSize = min(frame.width * 0.5, frame.height * 0.56)
            let avatarRect = CGRect(x: frame.midX - avatarSize / 2.0, y: frame.minY + frame.height * 0.12, width: avatarSize, height: avatarSize)
            if let avatar = self.avatars[tile.id] {
                avatar.draw(in: avatarRect)
            } else {
                context.setFillColor(UIColor(white: 0.3, alpha: 1.0).cgColor)
                context.fillEllipse(in: avatarRect)
            }
            if tile.glow > 0.01 {
                context.setStrokeColor(green.withAlphaComponent(tile.glow).cgColor)
                context.setLineWidth(4.0)
                context.strokeEllipse(in: avatarRect.insetBy(dx: -6.0, dy: -6.0))
            }

            let nameAttributes: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 26.0 * min(1.0, scale), weight: .semibold), .foregroundColor: self.mix(UIColor.white, green, tile.glow), .paragraphStyle: paragraph]
            let nameY = avatarRect.maxY + frame.height * 0.07
            ((self.names[tile.id] ?? "") as NSString).draw(in: CGRect(x: frame.minX + 14.0, y: nameY, width: frame.width - 28.0, height: 34.0), withAttributes: nameAttributes)

            context.endTransparencyLayer()
            context.restoreGState()
        }

        if current.others > 0 {
            let othersAttributes: [NSAttributedString.Key: Any] = [.font: UIFont.systemFont(ofSize: 30.0, weight: .semibold), .foregroundColor: UIColor(white: 1.0, alpha: 0.85), .paragraphStyle: paragraph]
            (String(format: self.othersFormat, current.others) as NSString).draw(in: CGRect(x: 40.0, y: side - 66.0, width: side - 80.0, height: 40.0), withAttributes: othersAttributes)
        }
    }

    private func mix(_ a: UIColor, _ b: UIColor, _ p: CGFloat) -> UIColor {
        var ar: CGFloat = 0.0, ag: CGFloat = 0.0, ab: CGFloat = 0.0, aa: CGFloat = 0.0
        var br: CGFloat = 0.0, bg: CGFloat = 0.0, bb: CGFloat = 0.0, ba: CGFloat = 0.0
        a.getRed(&ar, green: &ag, blue: &ab, alpha: &aa)
        b.getRed(&br, green: &bg, blue: &bb, alpha: &ba)
        let t = min(1.0, max(0.0, p))
        return UIColor(red: ar + (br - ar) * t, green: ag + (bg - ag) * t, blue: ab + (bb - ab) * t, alpha: aa + (ba - aa) * t)
    }
}
