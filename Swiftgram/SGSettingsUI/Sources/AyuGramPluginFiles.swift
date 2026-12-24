import Foundation
import UIKit
import AVFoundation
import UniformTypeIdentifiers
import Display
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext

struct AyuGramPluginAttachment {
    let media: Media
    let isFile: Bool

    private static func temporary(_ name: String) -> URL? {
        let folder = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true).appendingPathComponent("ayugram-upload-" + UUID().uuidString, isDirectory: true)
        guard (try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)) != nil else {
            return nil
        }
        return folder.appendingPathComponent(name.isEmpty ? "file" : name)
    }

    static func kind(of url: URL) -> String {
        guard let type = UTType(filenameExtension: url.pathExtension.lowercased()) else {
            return "document"
        }
        if type.conforms(to: .gif) {
            return "gif"
        }
        if type.conforms(to: .image) {
            return "photo"
        }
        if type.conforms(to: .audiovisualContent) {
            return type.conforms(to: .audio) ? "audio" : "video"
        }
        return "document"
    }

    static func make(context: AccountContext, url: URL, kind: String, options: [String: Any]) -> AyuGramPluginAttachment? {
        if kind == "photo", let photo = AyuGramPluginAttachment.photo(context: context, url: url) {
            return AyuGramPluginAttachment(media: photo, isFile: false)
        }
        let name = (options.text("fileName") ?? url.lastPathComponent).replacingOccurrences(of: "/", with: "_")
        guard let copy = AyuGramPluginAttachment.temporary(name), (try? FileManager.default.copyItem(at: url, to: copy)) != nil else {
            return nil
        }
        let size = ((try? FileManager.default.attributesOfItem(atPath: copy.path))?[.size] as? NSNumber)?.int64Value ?? 0
        guard size > 0 else {
            return nil
        }
        var mime = options.text("mime") ?? UTType(filenameExtension: url.pathExtension.lowercased())?.preferredMIMEType ?? "application/octet-stream"
        var attributes: [TelegramMediaFileAttribute] = [.FileName(fileName: name)]
        var previews: [TelegramMediaImageRepresentation] = []
        let asset = AVURLAsset(url: url)
        let measured = CMTimeGetSeconds(asset.duration)
        let duration = options.real("duration") ?? (measured.isFinite ? measured : 0.0)
        switch kind {
        case "video", "round", "gif":
            if let track = asset.tracks(withMediaType: .video).first {
                let natural = track.naturalSize.applying(track.preferredTransform)
                let dimensions = CGSize(width: abs(natural.width), height: abs(natural.height))
                let flags: TelegramMediaVideoFlags = kind == "round" ? [.instantRoundVideo] : (kind == "gif" ? [] : [.supportsStreaming])
                attributes.append(.Video(duration: duration, size: PixelDimensions(dimensions), flags: flags, preloadSize: nil, coverTime: nil, videoCodec: nil))
                let generator = AVAssetImageGenerator(asset: asset)
                generator.appliesPreferredTrackTransform = true
                generator.maximumSize = CGSize(width: 320.0, height: 320.0)
                if let frame = try? generator.copyCGImage(at: CMTime(seconds: min(0.1, duration), preferredTimescale: 600), actualTime: nil) {
                    previews = AyuGramPluginAttachment.preview(context: context, image: UIImage(cgImage: frame))
                }
            } else if let image = UIImage(contentsOfFile: url.path) {
                attributes.append(.ImageSize(size: PixelDimensions(image.size)))
                previews = AyuGramPluginAttachment.preview(context: context, image: image)
            }
            if kind == "gif" {
                attributes.append(.Animated)
            }
        case "audio", "voice":
            var title = options.text("title")
            var performer = options.text("performer")
            for item in asset.commonMetadata {
                if title == nil, item.commonKey == .commonKeyTitle {
                    title = item.stringValue
                } else if performer == nil, item.commonKey == .commonKeyArtist {
                    performer = item.stringValue
                }
            }
            attributes.append(.Audio(isVoice: kind == "voice", duration: Int(duration.rounded()), title: kind == "voice" ? nil : title, performer: kind == "voice" ? nil : performer, waveform: nil))
            if kind == "voice" {
                mime = "audio/ogg"
            }
        default:
            if mime.hasPrefix("image/"), let image = UIImage(contentsOfFile: url.path) {
                attributes.append(.ImageSize(size: PixelDimensions(image.size)))
                previews = AyuGramPluginAttachment.preview(context: context, image: image)
            }
        }
        let id = Int64.random(in: Int64.min ... Int64.max)
        let resource = LocalFileReferenceMediaResource(localFilePath: copy.path, randomId: id, isUniquelyReferencedTemporaryFile: true, size: size)
        let file = TelegramMediaFile(fileId: MediaId(namespace: Namespaces.Media.LocalFile, id: id), partialReference: nil, resource: resource, previewRepresentations: previews, videoThumbnails: [], immediateThumbnailData: nil, mimeType: mime, size: size, attributes: attributes, alternativeRepresentations: [])
        return AyuGramPluginAttachment(media: file, isFile: true)
    }

    private static func render(_ image: UIImage, limit: CGFloat, quality: CGFloat) -> (CGSize, Data)? {
        guard image.size.width > 0.0, image.size.height > 0.0 else {
            return nil
        }
        let pixels = CGSize(width: image.size.width * image.scale, height: image.size.height * image.scale)
        let scale = min(1.0, limit / max(pixels.width, pixels.height))
        let target = CGSize(width: max(1.0, floor(pixels.width * scale)), height: max(1.0, floor(pixels.height * scale)))
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1.0
        format.opaque = true
        let rendered = UIGraphicsImageRenderer(size: target, format: format).image { context in
            UIColor.white.setFill()
            context.fill(CGRect(origin: .zero, size: target))
            image.draw(in: CGRect(origin: .zero, size: target))
        }
        return rendered.jpegData(compressionQuality: quality).map { (target, $0) }
    }

    private static func preview(context: AccountContext, image: UIImage) -> [TelegramMediaImageRepresentation] {
        guard let (size, data) = AyuGramPluginAttachment.render(image, limit: 320.0, quality: 0.6) else {
            return []
        }
        let resource = LocalFileMediaResource(fileId: Int64.random(in: Int64.min ... Int64.max))
        context.account.postbox.mediaBox.storeResourceData(resource.id, data: data)
        return [TelegramMediaImageRepresentation(dimensions: PixelDimensions(size), resource: resource, progressiveSizes: [], immediateThumbnailData: nil, hasVideo: false, isPersonal: false)]
    }

    private static func photo(context: AccountContext, url: URL) -> TelegramMediaImage? {
        guard let image = UIImage(contentsOfFile: url.path), let (size, data) = AyuGramPluginAttachment.render(image, limit: 2560.0, quality: 0.87) else {
            return nil
        }
        let id = Int64.random(in: Int64.min ... Int64.max)
        let resource = LocalFileMediaResource(fileId: id)
        context.account.postbox.mediaBox.storeResourceData(resource.id, data: data)
        return TelegramMediaImage(imageId: MediaId(namespace: Namespaces.Media.LocalImage, id: id), representations: [TelegramMediaImageRepresentation(dimensions: PixelDimensions(size), resource: resource, progressiveSizes: [], immediateThumbnailData: nil, hasVideo: false, isPersonal: false)], immediateThumbnailData: nil, reference: nil, partialReference: nil, flags: [])
    }
}

struct AyuGramPluginDownload {
    let resource: MediaResource
    let reference: MediaResourceReference
    let name: String
    let type: MediaResourceUserContentType
    var sticker: TelegramMediaFile?

    static func find(context: AccountContext, transaction: Transaction, source: [String: Any], isPreview: Bool = false) -> AyuGramPluginDownload? {
        if let avatar = source.number("avatar") {
            guard let peerId = AyuGramPluginDialogs.peerId(avatar, transaction: transaction), let peer = transaction.getPeer(peerId), let reference = PeerReference(peer), let photo = largestImageRepresentation(peer.profileImageRepresentations) else {
                return nil
            }
            return AyuGramPluginDownload(resource: photo.resource, reference: .avatar(peer: reference, resource: photo.resource), name: "avatar.jpg", type: .avatar)
        }
        if let data = (source.text("document") ?? source.text("photo")).flatMap({ Data(base64Encoded: $0) }), let media = ayuPluginMedia(data) {
            return AyuGramPluginDownload.media(media, reference: .standalone(media: media), isPreview: isPreview)
        }
        guard let dialogId = source.number("dialogId"), let id = source.number("messageId"), let message = AyuGramPluginDialogs.message(dialogId, id, transaction: transaction) else {
            return nil
        }
        for media in message.media {
            var candidates = [media]
            if let page = media as? TelegramMediaWebpage, case let .Loaded(content) = page.content {
                let found: [Media?] = [content.file, content.image]
                candidates = found.compactMap { $0 }
            } else if let invoice = media as? TelegramMediaInvoice, case let .full(full) = invoice.extendedMedia {
                candidates = [full]
            }
            for candidate in candidates {
                if let found = AyuGramPluginDownload.media(candidate, reference: .message(message: MessageReference(message), media: media), isPreview: isPreview) {
                    return found
                }
            }
        }
        return nil
    }

    static func media(_ media: Media, reference: AnyMediaReference, isPreview: Bool = false) -> AyuGramPluginDownload? {
        if let file = media as? TelegramMediaFile, isPreview, file.isSticker || file.isAnimatedSticker || file.isVideoSticker || file.isCustomEmoji || !file.mimeType.hasPrefix("image/") {
            let isSticker = file.isSticker || file.isAnimatedSticker || file.isVideoSticker || file.isCustomEmoji
            guard let resource = largestImageRepresentation(file.previewRepresentations)?.resource ?? (isSticker ? file.resource : nil) else {
                return nil
            }
            return AyuGramPluginDownload(resource: resource, reference: .media(media: reference, resource: resource), name: "preview.jpg", type: .image, sticker: isSticker ? file : nil)
        }
        if let file = media as? TelegramMediaFile {
            let fallback = "file." + (UTType(mimeType: file.mimeType)?.preferredFilenameExtension ?? "bin")
            return AyuGramPluginDownload(resource: file.resource, reference: .media(media: reference, resource: file.resource), name: file.fileName ?? fallback, type: MediaResourceUserContentType(file: file))
        }
        if let image = media as? TelegramMediaImage, let photo = largestImageRepresentation(image.representations) {
            return AyuGramPluginDownload(resource: photo.resource, reference: .media(media: reference, resource: photo.resource), name: "photo.jpg", type: .image)
        }
        return nil
    }

    private var destination: URL {
        let folder = AyuGramPythonHost.Configuration.cacheDirectory.appendingPathComponent("media", isDirectory: true).appendingPathComponent(self.resource.id.stringRepresentation.replacingOccurrences(of: "/", with: "_"), isDirectory: true)
        let cleaned = self.name.replacingOccurrences(of: "/", with: "_").trimmingCharacters(in: CharacterSet(charactersIn: "."))
        return folder.appendingPathComponent(cleaned.isEmpty ? "file" : String(cleaned.suffix(120)))
    }

    func export(from storagePath: String) -> String? {
        let destination = self.destination
        if FileManager.default.fileExists(atPath: destination.path) {
            return destination.path
        }
        try? FileManager.default.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
        let partial = destination.deletingLastPathComponent().appendingPathComponent(UUID().uuidString)
        guard MediaBoxContent.export(path: storagePath, to: partial.path) else {
            return nil
        }
        do {
            try FileManager.default.moveItem(at: partial, to: destination)
        } catch {
            try? FileManager.default.removeItem(at: partial)
        }
        return FileManager.default.fileExists(atPath: destination.path) ? destination.path : nil
    }

    func ready(context: AccountContext) -> String? {
        let destination = self.destination
        if FileManager.default.fileExists(atPath: destination.path) {
            return destination.path
        }
        return context.account.postbox.mediaBox.completedResourceStoragePath(self.resource).flatMap { self.export(from: $0) }
    }

    func fetch(context: AccountContext) -> Signal<String?, NoError> {
        let mediaBox = context.account.postbox.mediaBox
        let fetch = fetchedMediaResource(mediaBox: mediaBox, userLocation: .other, userContentType: self.type, reference: self.reference)
        |> map { _ -> String? in
            return nil
        }
        |> `catch` { _ -> Signal<String?, NoError> in
            return .single("")
        }
        |> mapToSignal { failure -> Signal<String?, NoError> in
            return failure == nil ? .never() : .single(nil)
        }
        let data = mediaBox.resourceData(self.resource)
        |> filter { $0.complete }
        |> take(1)
        |> deliverOn(Queue.concurrentDefaultQueue())
        |> map { data -> String? in
            return self.export(from: data.storagePath)
        }
        return Signal { subscriber in
            let disposables = DisposableSet()
            disposables.add(data.startStrict(next: { path in
                subscriber.putNext(path)
                subscriber.putCompletion()
            }))
            disposables.add(fetch.startStrict(next: { path in
                subscriber.putNext(path)
                subscriber.putCompletion()
            }))
            return disposables
        }
        |> take(1)
    }
}

enum AyuGramPluginMediaInfo {
    static func read(_ url: URL) -> [String: Any]? {
        guard FileManager.default.fileExists(atPath: url.path) else {
            return nil
        }
        if let type = UTType(filenameExtension: url.pathExtension.lowercased()), type.conforms(to: .image) {
            guard let image = UIImage(contentsOfFile: url.path) else {
                return nil
            }
            return ["width": Int(image.size.width * image.scale), "height": Int(image.size.height * image.scale), "mime": type.preferredMIMEType ?? "image/jpeg"]
        }
        let asset = AVURLAsset(url: url)
        var result: [String: Any] = [:]
        let duration = CMTimeGetSeconds(asset.duration)
        if duration.isFinite {
            result["duration"] = Int((duration * 1000.0).rounded())
        }
        for item in asset.commonMetadata {
            guard let text = item.stringValue, let key = item.commonKey else {
                continue
            }
            switch key {
            case .commonKeyTitle:
                result["title"] = text
            case .commonKeyArtist:
                result["artist"] = text
            case .commonKeyAlbumName:
                result["album"] = text
            case .commonKeyAuthor, .commonKeyCreator:
                result["author"] = text
            case .commonKeyCreationDate:
                result["date"] = text
            case .commonKeyType:
                result["genre"] = text
            default:
                break
            }
        }
        var bitrate: Float = 0.0
        for track in asset.tracks {
            bitrate += track.estimatedDataRate
        }
        if bitrate > 0.0 {
            result["bitrate"] = Int(bitrate)
        }
        result["audio"] = !asset.tracks(withMediaType: .audio).isEmpty
        if let track = asset.tracks(withMediaType: .video).first {
            let transform = track.preferredTransform
            result["video"] = true
            result["frames"] = Double(track.nominalFrameRate)
            result["width"] = Int(abs(track.naturalSize.width))
            result["height"] = Int(abs(track.naturalSize.height))
            result["rotation"] = (Int((atan2(transform.b, transform.a) * 180.0 / .pi).rounded()) + 360) % 360
        }
        if let mime = UTType(filenameExtension: url.pathExtension.lowercased())?.preferredMIMEType {
            result["mime"] = mime
        }
        return result
    }

    static func cover(_ url: URL) -> Data? {
        let items = AVMetadataItem.metadataItems(from: AVURLAsset(url: url).commonMetadata, filteredByIdentifier: .commonIdentifierArtwork)
        return items.lazy.compactMap { $0.dataValue }.first
    }
}
