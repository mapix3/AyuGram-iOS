import Foundation

enum AyuGramServer {
    static let address = "https://relay.invalid"
    static var isEnabled = true

    static func url(_ path: String) -> URL? {
        return AyuGramServer.isEnabled ? URL(string: AyuGramServer.address + path) : nil
    }
}

final class AyuGramSettings {
    static let shared = AyuGramSettings()
    var extra = Extra()
    struct Extra {
        var profileNowPlaying = true
    }
}

enum Queue {
    static func mainQueue() -> Int { 0 }
}

enum SwiftSignalKit {
    final class Timer {
        let fire: () -> Void
        init(timeout: Double, repeat: Bool, completion: @escaping () -> Void, queue: Int) {
            self.fire = completion
        }
        func invalidate() {}
        func start() {}
    }
}

public final class AyuGramProfileRelay {
    static let shared = AyuGramProfileRelay()
    private let lock = NSLock()
    private var entries: [Int64: AyuGramProfileEntry] = [:]
    private var fetchedAt: [Int64: Double] = [:]
    private var pending = Set<Int64>()
    private var inFlight = Set<Int64>()
    private var supersededLayoutReads = Set<Int64>()
    private var etags: [String: String] = [:]
    private let freshInterval = 120.0
    private let retryInterval = 30.0
    private var previews: [Int64: AyuGramProfileLocalMedia] = [:]
    private var listPreviews: [Int64: AyuGramProfileLocalMedia] = [:]
    private var avatarBlurPreview: (rawId: Int64, enabled: Bool, background: AyuGramProfileBackground?)?
    var requests: [String] = []
    var failedSlot: String?
    var holdUpdate = false
    var dropLayout = false
    var updateCompletion: (() -> Void)?
    var nowPlayingCompletion: ((Bool) -> Void)?
    var lastPatch: AyuGramProfilePatch?
    var stickers: [String: AyuGramProfileBackground] = [:]

    private func notify(_ ids: [Int64]) {}
    private func scheduleSave() {}
    private func cachedMedia(background: AyuGramProfileBackground?, rawId: Int64) -> AyuGramProfileLocalMedia? { nil }

    private func profile(_ accountId: Int64, style: AyuGramProfileStyle? = nil) -> AyuGramOwnProfile {
        let entry = AyuGramProfileEntry(id: accountId, nfts: [], usernames: [], background: nil, bubbles: false, style: style, stickers: self.stickers, updatedAt: 0)
        return AyuGramOwnProfile(entry: entry, claimed: true, verified: true, limits: .standard)
    }

    func uploadBackground(accountId: Int64, slot: AyuGramProfileMediaSlot, file: URL, mime: String, width: Int, height: Int, progress: @escaping (Double) -> Void, completion: @escaping (Result<AyuGramOwnProfile, AyuGramProfileError>) -> Void) {
        self.requests.append("upload " + slot.rawValue)
        precondition(FileManager.default.fileExists(atPath: file.path))
        if self.failedSlot == slot.rawValue {
            completion(.failure(.network))
            return
        }
        self.stickers[slot.rawValue] = AyuGramProfileBackground(isVideo: mime == "video/mp4", url: file.path, width: width, height: height, mime: mime, size: 1, duration: nil, updatedAt: 1)
        progress(1)
        completion(.success(self.profile(accountId)))
    }

    func updateOwn(accountId: Int64, patch: AyuGramProfilePatch, completion: @escaping (Result<AyuGramOwnProfile, AyuGramProfileError>) -> Void) {
        self.requests.append("layout")
        self.lastPatch = patch
        precondition(JSONSerialization.isValidJSONObject(patch.jsonObject))
        let finish = {
            for slot in patch.removedStickers {
                self.stickers.removeValue(forKey: slot)
            }
            let style = self.dropLayout ? nil : AyuGramProfileStyle.from(json: patch.jsonObject["style"])
            completion(.success(self.profile(accountId, style: style)))
        }
        if self.holdUpdate {
            self.updateCompletion = finish
        } else {
            finish()
        }
    }

    func setNowPlaying(accountId: Int64, value: AyuGramProfileNowPlaying?, completion: @escaping (Bool) -> Void) {
        self.requests.append("\(accountId) " + (value?.title ?? "DELETE"))
        if value != nil {
            self.nowPlayingCompletion = completion
        } else {
            completion(true)
        }
    }
}
