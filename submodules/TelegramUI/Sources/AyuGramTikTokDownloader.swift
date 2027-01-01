import Foundation
import UIKit
import AVFoundation
import SwiftSignalKit

enum AyuTikTokDownloadError {
    case notFound
    case photoPost
    case network
}

enum AyuTikTokDownloadEvent {
    case progress(Float)
    case done(AyuTikTokDownloadedVideo)
}

struct AyuTikTokDownloadedVideo {
    let id: String
    let path: String
    let size: Int64
    let dimensions: CGSize
    let duration: Double
    let thumbnail: UIImage?
}

func ayuTikTokLink(in text: String) -> String? {
    guard let regex = try? NSRegularExpression(pattern: "(?:https?://)?(?:[a-z0-9-]+\\.)?tiktok\\.com/[^\\s]+", options: [.caseInsensitive]) else {
        return nil
    }
    let nsText = text as NSString
    for match in regex.matches(in: text, options: [], range: NSRange(location: 0, length: nsText.length)) {
        var candidate = nsText.substring(with: match.range)
        while let last = candidate.last, ".,;:!?)]}>\"'»".contains(last) {
            candidate.removeLast()
        }
        var normalized = candidate
        if !normalized.lowercased().hasPrefix("http") {
            normalized = "https://" + normalized
        }
        guard let url = URL(string: normalized), let host = url.host?.lowercased() else {
            continue
        }
        let path = url.path
        if host.hasPrefix("vm.") || host.hasPrefix("vt.") {
            if path.count > 1 {
                return candidate
            }
        } else if path.contains("/video/") || path.hasPrefix("/t/") || path.hasPrefix("/v/") {
            return candidate
        }
    }
    return nil
}

private let ayuTikTokUserAgent = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"

private final class AyuTikTokFileDownload: NSObject, URLSessionDownloadDelegate {
    private let progress: (Float) -> Void
    private let completion: (String?) -> Void
    private var finished = false

    init(progress: @escaping (Float) -> Void, completion: @escaping (String?) -> Void) {
        self.progress = progress
        self.completion = completion
    }

    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didWriteData bytesWritten: Int64, totalBytesWritten: Int64, totalBytesExpectedToWrite: Int64) {
        if totalBytesExpectedToWrite > 0 {
            self.progress(Float(totalBytesWritten) / Float(totalBytesExpectedToWrite))
        }
    }

    func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didFinishDownloadingTo location: URL) {
        if let response = downloadTask.response as? HTTPURLResponse, !(200 ..< 300).contains(response.statusCode) {
            return
        }
        let destination = NSTemporaryDirectory() + "ayu_tiktok_\(Int64.random(in: 1 ... Int64.max)).mp4"
        do {
            try FileManager.default.moveItem(at: location, to: URL(fileURLWithPath: destination))
            self.finish(destination)
        } catch {
            self.finish(nil)
        }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        self.finish(nil)
        session.finishTasksAndInvalidate()
    }

    private func finish(_ path: String?) {
        if self.finished {
            return
        }
        self.finished = true
        self.completion(path)
    }
}

final class AyuTikTokDownloader {
    private let link: String
    private let session: URLSession
    private let progress: (Float) -> Void
    private let completion: (AyuTikTokDownloadedVideo?, AyuTikTokDownloadError) -> Void
    private var task: URLSessionTask?
    private var fileSession: URLSession?
    private var cancelled = false

    init(link: String, progress: @escaping (Float) -> Void, completion: @escaping (AyuTikTokDownloadedVideo?, AyuTikTokDownloadError) -> Void) {
        self.link = link.lowercased().hasPrefix("http") ? link : "https://" + link
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 30.0
        configuration.timeoutIntervalForResource = 300.0
        configuration.httpCookieAcceptPolicy = .always
        configuration.httpShouldSetCookies = true
        self.session = URLSession(configuration: configuration)
        self.progress = progress
        self.completion = completion
    }

    func start() {
        self.progress(0.0)
        self.fetchTikwm()
    }

    func cancel() {
        self.cancelled = true
        self.task?.cancel()
        self.fileSession?.invalidateAndCancel()
        self.session.invalidateAndCancel()
    }

    private func fail(_ error: AyuTikTokDownloadError) {
        if self.cancelled {
            return
        }
        self.cancelled = true
        self.session.finishTasksAndInvalidate()
        self.completion(nil, error)
    }

    private func fetchTikwm() {
        var components = URLComponents(string: "https://www.tikwm.com/api/")!
        components.queryItems = [URLQueryItem(name: "url", value: self.link), URLQueryItem(name: "hd", value: "1")]
        guard let url = components.url else {
            self.fetchWebPage()
            return
        }
        var request = URLRequest(url: url)
        request.setValue(ayuTikTokUserAgent, forHTTPHeaderField: "User-Agent")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        let task = self.session.dataTask(with: request, completionHandler: { [weak self] data, _, _ in
            guard let self, !self.cancelled else {
                return
            }
            guard let data, let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], (json["code"] as? NSNumber)?.intValue == 0, let item = json["data"] as? [String: Any] else {
                self.fetchWebPage()
                return
            }
            let id = (item["id"] as? String) ?? (item["id"] as? NSNumber)?.stringValue ?? "video"
            var playUrl: String?
            for key in ["hdplay", "play"] {
                if let value = item[key] as? String, !value.isEmpty {
                    playUrl = value.hasPrefix("/") ? "https://www.tikwm.com" + value : value
                    break
                }
            }
            if let images = item["images"] as? [Any], !images.isEmpty {
                self.fail(.photoPost)
                return
            }
            guard let playUrl, let videoUrl = URL(string: playUrl) else {
                self.fetchWebPage()
                return
            }
            self.downloadFile(id: id, url: videoUrl, referer: nil, fallback: { [weak self] in
                self?.fetchWebPage()
            })
        })
        self.task = task
        task.resume()
    }

    private func fetchWebPage() {
        guard !self.cancelled, let url = URL(string: self.link) else {
            self.fail(.notFound)
            return
        }
        var request = URLRequest(url: url)
        request.setValue(ayuTikTokUserAgent, forHTTPHeaderField: "User-Agent")
        request.setValue("text/html,application/xhtml+xml", forHTTPHeaderField: "Accept")
        request.setValue("en-US,en;q=0.9", forHTTPHeaderField: "Accept-Language")
        let task = self.session.dataTask(with: request, completionHandler: { [weak self] data, response, error in
            guard let self, !self.cancelled else {
                return
            }
            guard let data, let html = String(data: data, encoding: .utf8) else {
                self.fail(error == nil ? .notFound : .network)
                return
            }
            let finalUrl = response?.url?.absoluteString ?? self.link
            guard let video = self.parseWebPage(html: html) else {
                self.fail(finalUrl.contains("/photo/") ? .photoPost : .notFound)
                return
            }
            var id = "video"
            if let range = finalUrl.range(of: "/video/") {
                id = String(finalUrl[range.upperBound...].prefix(while: { $0.isNumber }))
            }
            self.downloadFile(id: id, url: video, referer: "https://www.tiktok.com/", fallback: { [weak self] in
                self?.fail(.network)
            })
        })
        self.task = task
        task.resume()
    }

    private func parseWebPage(html: String) -> URL? {
        let marker = "id=\"__UNIVERSAL_DATA_FOR_REHYDRATION__\""
        guard let markerRange = html.range(of: marker), let start = html.range(of: ">", range: markerRange.upperBound ..< html.endIndex), let end = html.range(of: "</script>", range: start.upperBound ..< html.endIndex) else {
            return nil
        }
        let jsonString = String(html[start.upperBound ..< end.lowerBound])
        guard let jsonData = jsonString.data(using: .utf8), let root = (try? JSONSerialization.jsonObject(with: jsonData)) as? [String: Any] else {
            return nil
        }
        guard let scope = root["__DEFAULT_SCOPE__"] as? [String: Any], let detail = scope["webapp.video-detail"] as? [String: Any], let itemInfo = detail["itemInfo"] as? [String: Any], let itemStruct = itemInfo["itemStruct"] as? [String: Any], let video = itemStruct["video"] as? [String: Any] else {
            return nil
        }
        var best: (url: String, bitrate: Int, h264: Bool)?
        if let bitrates = video["bitrateInfo"] as? [[String: Any]] {
            for info in bitrates {
                guard let playAddr = info["PlayAddr"] as? [String: Any], let urls = playAddr["UrlList"] as? [String], let first = urls.first else {
                    continue
                }
                let bitrate = (info["Bitrate"] as? NSNumber)?.intValue ?? 0
                let codec = ((info["CodecType"] as? String) ?? "").lowercased()
                let h264 = codec.contains("264") || codec.isEmpty
                if let current = best {
                    if (h264 && !current.h264) || (h264 == current.h264 && bitrate > current.bitrate) {
                        best = (url: first, bitrate: bitrate, h264: h264)
                    }
                } else {
                    best = (url: first, bitrate: bitrate, h264: h264)
                }
            }
        }
        if let best, let url = URL(string: best.url) {
            return url
        }
        if let playAddr = video["playAddr"] as? String, let url = URL(string: playAddr) {
            return url
        }
        return nil
    }

    private func downloadFile(id: String, url: URL, referer: String?, fallback: @escaping () -> Void) {
        if self.cancelled {
            return
        }
        guard url.scheme?.lowercased() == "https", url.host != nil else {
            fallback()
            return
        }
        var request = URLRequest(url: url)
        request.setValue(ayuTikTokUserAgent, forHTTPHeaderField: "User-Agent")
        if let referer {
            request.setValue(referer, forHTTPHeaderField: "Referer")
        }
        if let cookies = self.session.configuration.httpCookieStorage?.cookies(for: url), !cookies.isEmpty {
            for (key, value) in HTTPCookie.requestHeaderFields(with: cookies) {
                request.setValue(value, forHTTPHeaderField: key)
            }
        }
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 30.0
        configuration.timeoutIntervalForResource = 300.0
        let delegate = AyuTikTokFileDownload(progress: { [weak self] value in
            self?.progress(max(0.02, min(value, 1.0)))
        }, completion: { [weak self] path in
            guard let self, !self.cancelled else {
                if let path {
                    let _ = try? FileManager.default.removeItem(atPath: path)
                }
                return
            }
            guard let path else {
                fallback()
                return
            }
            guard let video = ayuTikTokInspectVideo(id: id, path: path) else {
                let _ = try? FileManager.default.removeItem(atPath: path)
                fallback()
                return
            }
            self.cancelled = true
            self.session.finishTasksAndInvalidate()
            self.completion(video, .network)
        })
        let fileSession = URLSession(configuration: configuration, delegate: delegate, delegateQueue: nil)
        self.fileSession = fileSession
        let task = fileSession.downloadTask(with: request)
        self.task = task
        task.resume()
    }
}

private func ayuTikTokInspectVideo(id: String, path: String) -> AyuTikTokDownloadedVideo? {
    guard let size = (try? FileManager.default.attributesOfItem(atPath: path)[.size]) as? NSNumber, size.int64Value > 1024 else {
        return nil
    }
    let asset = AVURLAsset(url: URL(fileURLWithPath: path))
    guard let track = asset.tracks(withMediaType: .video).first else {
        return nil
    }
    let transformed = track.naturalSize.applying(track.preferredTransform)
    let dimensions = CGSize(width: abs(transformed.width), height: abs(transformed.height))
    guard dimensions.width > 0.0, dimensions.height > 0.0 else {
        return nil
    }
    let duration = CMTimeGetSeconds(asset.duration)
    var thumbnail: UIImage?
    let generator = AVAssetImageGenerator(asset: asset)
    generator.appliesPreferredTrackTransform = true
    generator.maximumSize = CGSize(width: 320.0, height: 320.0)
    if let image = try? generator.copyCGImage(at: CMTime(seconds: min(0.5, max(duration / 2.0, 0.0)), preferredTimescale: 600), actualTime: nil) {
        thumbnail = UIImage(cgImage: image)
    }
    return AyuTikTokDownloadedVideo(id: id, path: path, size: size.int64Value, dimensions: dimensions, duration: duration.isFinite ? duration : 0.0, thumbnail: thumbnail)
}

final class AyuTikTokSendCenter {
    enum State: Equatable {
        case idle
        case downloading(Float)
    }

    static let shared = AyuTikTokSendCenter()

    private var states: [String: ValuePromise<State>] = [:]
    private var downloaders: [String: AyuTikTokDownloader] = [:]
    private(set) var dismissedLinks = Set<String>()

    private func promise(for link: String) -> ValuePromise<State> {
        if let current = self.states[link] {
            return current
        }
        let promise = ValuePromise<State>(.idle, ignoreRepeated: true)
        self.states[link] = promise
        return promise
    }

    func state(link: String) -> Signal<State, NoError> {
        return self.promise(for: link).get()
    }

    func isDownloading(link: String) -> Bool {
        return self.downloaders[link] != nil
    }

    func dismiss(link: String) {
        self.cancel(link: link)
        self.dismissedLinks.insert(link)
    }

    func cancel(link: String) {
        if let downloader = self.downloaders.removeValue(forKey: link) {
            downloader.cancel()
        }
        self.promise(for: link).set(.idle)
    }

    func start(link: String, completion: @escaping (Result<AyuTikTokDownloadedVideo, AyuTikTokDownloadErrorBox>) -> Void) {
        if self.downloaders[link] != nil {
            return
        }
        let promise = self.promise(for: link)
        promise.set(.downloading(0.0))
        let downloader = AyuTikTokDownloader(link: link, progress: { value in
            Queue.mainQueue().async {
                promise.set(.downloading(value))
            }
        }, completion: { [weak self] video, error in
            Queue.mainQueue().async {
                guard let self, self.downloaders[link] != nil else {
                    if let video {
                        let _ = try? FileManager.default.removeItem(atPath: video.path)
                    }
                    return
                }
                self.downloaders.removeValue(forKey: link)
                promise.set(.idle)
                if let video {
                    completion(.success(video))
                } else {
                    completion(.failure(AyuTikTokDownloadErrorBox(error: error)))
                }
            }
        })
        self.downloaders[link] = downloader
        downloader.start()
    }
}

struct AyuTikTokDownloadErrorBox: Error {
    let error: AyuTikTokDownloadError
}
