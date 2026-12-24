import Foundation

public enum AyuGramNotificationPolicy {
    public static func allows(accountId: Int64, primaryId: Int64?, allAccounts: Bool) -> Bool {
        return allAccounts || accountId == primaryId
    }
}

public struct AyuGramPrivacySettings: Codable, Equatable {
    public var ghostMode = false
    public var antiRead = false
    public var antiOnline = false
    public var antiTyping = false
    public var antiRecording = false
    public var antiUploading = false
    public var storyPrivacy = false
    public var messageHistory = true

    public init() {}

    private enum CodingKeys: String, CodingKey {
        case ghostMode, antiRead, antiOnline, antiTyping, antiRecording, antiUploading, storyPrivacy, messageHistory
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.ghostMode = try container.decodeIfPresent(Bool.self, forKey: .ghostMode) ?? false
        self.antiRead = try container.decodeIfPresent(Bool.self, forKey: .antiRead) ?? false
        self.antiOnline = try container.decodeIfPresent(Bool.self, forKey: .antiOnline) ?? false
        self.antiTyping = try container.decodeIfPresent(Bool.self, forKey: .antiTyping) ?? false
        self.antiRecording = try container.decodeIfPresent(Bool.self, forKey: .antiRecording) ?? false
        self.antiUploading = try container.decodeIfPresent(Bool.self, forKey: .antiUploading) ?? false
        self.storyPrivacy = try container.decodeIfPresent(Bool.self, forKey: .storyPrivacy) ?? false
        self.messageHistory = try container.decodeIfPresent(Bool.self, forKey: .messageHistory) ?? true
    }

    private var hasResolvedException = false
    private var hideAll: Bool { ghostMode && !hasResolvedException }
    public var suppressRead: Bool { hideAll || antiRead }
    public var suppressOnline: Bool { hideAll || antiOnline }
    public var suppressTyping: Bool { hideAll || antiTyping }
    public var suppressRecording: Bool { hideAll || antiRecording }
    public var suppressUploading: Bool { hideAll || antiUploading }
    public var suppressStoryViews: Bool { hideAll || storyPrivacy }

    public func applying(_ exception: AyuGramGhostException) -> AyuGramPrivacySettings {
        var result = self
        result.antiRead = self.suppressRead && exception.hideRead
        result.antiOnline = self.suppressOnline && exception.hideOnline
        result.antiTyping = self.suppressTyping && exception.hideTyping
        result.antiRecording = self.suppressRecording && exception.hideRecording
        result.antiUploading = self.suppressUploading && exception.hideUploading
        result.storyPrivacy = self.suppressStoryViews && exception.hideStories
        result.hasResolvedException = true
        result.ghostMode = self.ghostMode && result.antiRead && result.antiOnline && result.antiTyping
        result.messageHistory = exception.saveDeleted
        return result
    }
}

public struct AyuGramGhostException: Codable, Equatable {
    public var hideRead = false
    public var hideOnline = false
    public var hideTyping = false
    public var hideRecording = false
    public var hideUploading = false
    public var hideStories = false
    public var saveDeleted = true
    public var title = ""
    public var isGroup = false

    public init() {}

    private enum CodingKeys: String, CodingKey {
        case hideRead, hideOnline, hideTyping, hideRecording, hideUploading, hideStories, saveDeleted, title, isGroup
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.hideRead = try container.decodeIfPresent(Bool.self, forKey: .hideRead) ?? false
        self.hideOnline = try container.decodeIfPresent(Bool.self, forKey: .hideOnline) ?? false
        self.hideTyping = try container.decodeIfPresent(Bool.self, forKey: .hideTyping) ?? false
        self.hideRecording = try container.decodeIfPresent(Bool.self, forKey: .hideRecording) ?? false
        self.hideUploading = try container.decodeIfPresent(Bool.self, forKey: .hideUploading) ?? false
        self.hideStories = try container.decodeIfPresent(Bool.self, forKey: .hideStories) ?? false
        self.saveDeleted = try container.decodeIfPresent(Bool.self, forKey: .saveDeleted) ?? true
        self.title = try container.decodeIfPresent(String.self, forKey: .title) ?? ""
        self.isGroup = try container.decodeIfPresent(Bool.self, forKey: .isGroup) ?? false
    }
}

/// Device-wide preferences, owned by Swiftgram's existing settings store.
/// A single encoded snapshot makes updates atomic across networking queues.
public final class AyuGramSettings {
    public static var shared: AyuGramSettings { SGSimpleSettings.shared.ayuGram }
    public static let didChange = Notification.Name("Swiftgram.AyuGramSettings.didChange")
    private let defaults: UserDefaults
    /// App group copy of the privacy snapshot. App extensions cannot read the app's
    /// standard defaults; the notification service needs Save Deleted Messages.
    private let shared: UserDefaults?
    private let lock = NSLock()
    private let key = "swiftgram.ayuGram.privacy.v1"
    private let extraKey = "swiftgram.ayuGram.extra.v1"
    // Read on hot rendering paths (copy protection checks per message, every peer's
    // emoji status), so decoded values stay in memory until this store changes them.
    private var extraCache: AyuGramExtraSettings?
    private var privacyCache: AyuGramPrivacySettings?
    private var clientCache: AyuGramClientSettings?
    private var statusCache: [Int64: AyuGramLocalStatus?] = [:]
    private var fakeStatusCache: [Int64: AyuGramLocalStatus?] = [:]
    private let ghostExceptionsKey = "swiftgram.ayuGram.ghostExceptions.v1"
    private var ghostExceptionsCache: [Int64: AyuGramGhostException]?
    private var activeGhostPeers: [Int64] = []
    private var ghostLaunchPeer: Int64?

    public init(defaults: UserDefaults = .standard, shared: UserDefaults? = nil) {
        self.defaults = defaults
        self.shared = shared
    }

    public var snapshot: AyuGramPrivacySettings {
        lock.lock()
        defer { lock.unlock() }
        let value = readSnapshot()
        if let peerId = activeGhostPeers.last, let exception = readGhostExceptions()[peerId] {
            if value.ghostMode && ghostLaunchPeer == peerId {
                var protected = value
                protected.messageHistory = exception.saveDeleted
                return protected
            }
            return value.applying(exception)
        }
        return value
    }

    public var storedSnapshot: AyuGramPrivacySettings {
        lock.lock()
        defer { lock.unlock() }
        return readSnapshot()
    }

    private func readGhostExceptions() -> [Int64: AyuGramGhostException] {
        if let cached = ghostExceptionsCache {
            return cached
        }
        var result: [Int64: AyuGramGhostException] = [:]
        if let data = defaults.data(forKey: ghostExceptionsKey), let decoded = try? JSONDecoder().decode([String: AyuGramGhostException].self, from: data) {
            for (key, value) in decoded {
                if let id = Int64(key) {
                    result[id] = value
                }
            }
        }
        ghostExceptionsCache = result
        return result
    }

    public var ghostExceptions: [Int64: AyuGramGhostException] {
        lock.lock()
        defer { lock.unlock() }
        return readGhostExceptions()
    }

    public func ghostException(peerId: Int64) -> AyuGramGhostException? {
        lock.lock()
        defer { lock.unlock() }
        return readGhostExceptions()[peerId]
    }

    public var activeGhostExceptionPeer: Int64? {
        lock.lock()
        defer { lock.unlock() }
        guard let peerId = activeGhostPeers.last, readGhostExceptions()[peerId] != nil else {
            return nil
        }
        return peerId
    }

    public func updateGhostExceptions(_ transform: (inout [Int64: AyuGramGhostException]) -> Void) {
        lock.lock()
        var value = readGhostExceptions()
        transform(&value)
        var encoded: [String: AyuGramGhostException] = [:]
        for (key, item) in value {
            encoded["\(key)"] = item
        }
        if let data = try? JSONEncoder().encode(encoded) {
            defaults.set(data, forKey: ghostExceptionsKey)
        }
        ghostExceptionsCache = value
        lock.unlock()
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }

    public func openWithGhostMode() {
        update { settings in
            settings.ghostMode = true
            ghostLaunchPeer = activeGhostPeers.last
        }
    }

    public func enterGhostChat(peerId: Int64) {
        lock.lock()
        let exceptions = readGhostExceptions()
        let previous = activeGhostPeers.last
        if previous != peerId {
            ghostLaunchPeer = nil
        }
        activeGhostPeers.removeAll(where: { $0 == peerId })
        activeGhostPeers.append(peerId)
        if activeGhostPeers.count > 16 {
            activeGhostPeers.removeFirst(activeGhostPeers.count - 16)
        }
        let affected = previous != peerId && (exceptions[peerId] != nil || previous.flatMap { exceptions[$0] } != nil)
        lock.unlock()
        if affected {
            NotificationCenter.default.post(name: Self.didChange, object: self)
        }
    }

    public func leaveGhostChat(peerId: Int64) {
        lock.lock()
        let exceptions = readGhostExceptions()
        let wasActive = activeGhostPeers.last == peerId
        if ghostLaunchPeer == peerId {
            ghostLaunchPeer = nil
        }
        activeGhostPeers.removeAll(where: { $0 == peerId })
        let affected = wasActive && (exceptions[peerId] != nil || activeGhostPeers.last.flatMap { exceptions[$0] } != nil)
        lock.unlock()
        if affected {
            NotificationCenter.default.post(name: Self.didChange, object: self)
        }
    }

    /// Caller holds the lock.
    private func readSnapshot() -> AyuGramPrivacySettings {
        if let cached = privacyCache {
            return cached
        }
        guard let data = defaults.data(forKey: key) else {
            // An app extension has only the app group copy. It is read again every
            // time: the extension process outlives changes made in the app.
            return shared?.data(forKey: key).flatMap { try? JSONDecoder().decode(AyuGramPrivacySettings.self, from: $0) } ?? AyuGramPrivacySettings()
        }
        // Settings saved before the copy existed reach the app group on first read.
        if let shared, shared.data(forKey: key) != data {
            shared.set(data, forKey: key)
        }
        let value = (try? JSONDecoder().decode(AyuGramPrivacySettings.self, from: data)) ?? AyuGramPrivacySettings()
        privacyCache = value
        return value
    }

    public func update(_ transform: (inout AyuGramPrivacySettings) -> Void) {
        lock.lock()
        var value = readSnapshot()
        transform(&value)
        if !value.ghostMode {
            ghostLaunchPeer = nil
        }
        if let data = try? JSONEncoder().encode(value) {
            defaults.set(data, forKey: key)
            shared?.set(data, forKey: key)
        }
        privacyCache = value
        lock.unlock()
        // Notify outside the lock: observers are allowed to read the snapshot.
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }
}

public struct AyuGramClientSettings: Codable, Equatable {
    public var localPremium = false
    public init() {}
    public var pinnedChatLimit: Int32 { 2000 }
}

public extension AyuGramSettings {
    var client: AyuGramClientSettings {
        lock.lock()
        defer { lock.unlock() }
        return readClient()
    }
    /// Caller holds the lock.
    private func readClient() -> AyuGramClientSettings {
        if let cached = clientCache {
            return cached
        }
        let value = defaults.data(forKey: "swiftgram.ayuGram.client.v1").flatMap { try? JSONDecoder().decode(AyuGramClientSettings.self, from: $0) } ?? AyuGramClientSettings()
        clientCache = value
        return value
    }
    func updateClient(_ transform: (inout AyuGramClientSettings) -> Void) {
        lock.lock()
        var value = readClient()
        transform(&value)
        if let encoded = try? JSONEncoder().encode(value) {
            defaults.set(encoded, forKey: "swiftgram.ayuGram.client.v1")
        }
        clientCache = value
        lock.unlock()
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }
}

public struct AyuGramLocalStatus: Codable, Equatable {
    public var fileId: Int64?
    public var expirationDate: Int32?
    public var giftId: Int64?
    public var giftTitle: String?
    public var giftSlug: String?
    public var patternFileId: Int64?
    public var innerColor: Int32?
    public var outerColor: Int32?
    public var patternColor: Int32?
    public var textColor: Int32?
    public init(fileId: Int64?, expirationDate: Int32?) {
        self.fileId = fileId
        self.expirationDate = expirationDate
    }
    public init(giftId: Int64, fileId: Int64, title: String, slug: String, patternFileId: Int64, innerColor: Int32, outerColor: Int32, patternColor: Int32, textColor: Int32, expirationDate: Int32?) {
        self.fileId = fileId
        self.expirationDate = expirationDate
        self.giftId = giftId
        self.giftTitle = title
        self.giftSlug = slug
        self.patternFileId = patternFileId
        self.innerColor = innerColor
        self.outerColor = outerColor
        self.patternColor = patternColor
        self.textColor = textColor
    }
}

public extension AyuGramSettings {
    func localStatus(peerId: Int64) -> AyuGramLocalStatus? {
        lock.lock()
        defer { lock.unlock() }
        guard readClient().localPremium else { return nil }
        let status: AyuGramLocalStatus?
        if let cached = statusCache[peerId] {
            status = cached
        } else {
            status = defaults.data(forKey: "swiftgram.ayuGram.status.v1.\(peerId)").flatMap { try? JSONDecoder().decode(AyuGramLocalStatus.self, from: $0) }
            statusCache[peerId] = .some(status)
        }
        guard let status else { return nil }
        if let expiry = status.expirationDate, Int64(expiry) <= Int64(Date().timeIntervalSince1970) { return nil }
        return status
    }
    func fakeStatus(peerId: Int64) -> AyuGramLocalStatus? {
        lock.lock()
        defer { lock.unlock() }
        if let cached = fakeStatusCache[peerId] {
            return cached
        }
        let status = defaults.data(forKey: "swiftgram.ayuGram.fakeStatus.v1.\(peerId)").flatMap { try? JSONDecoder().decode(AyuGramLocalStatus.self, from: $0) }
        fakeStatusCache[peerId] = .some(status)
        return status
    }

    func setFakeStatus(peerId: Int64, status: AyuGramLocalStatus?) {
        lock.lock()
        let key = "swiftgram.ayuGram.fakeStatus.v1.\(peerId)"
        let previous: AyuGramLocalStatus?
        if let cached = fakeStatusCache[peerId] {
            previous = cached
        } else {
            previous = defaults.data(forKey: key).flatMap { try? JSONDecoder().decode(AyuGramLocalStatus.self, from: $0) }
        }
        if previous == status {
            fakeStatusCache[peerId] = .some(status)
            lock.unlock()
            return
        }
        if let status, let data = try? JSONEncoder().encode(status) { defaults.set(data, forKey: key) }
        else { defaults.removeObject(forKey: key) }
        fakeStatusCache[peerId] = .some(status)
        lock.unlock()
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }

    func setLocalStatus(peerId: Int64, status: AyuGramLocalStatus?) {
        lock.lock()
        let key = "swiftgram.ayuGram.status.v1.\(peerId)"
        if let status, let data = try? JSONEncoder().encode(status) { defaults.set(data, forKey: key) }
        else { defaults.removeObject(forKey: key) }
        statusCache[peerId] = .some(status)
        lock.unlock()
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }
}

public extension AyuGramSettings {
    func folderTitleData(id: Int32) -> Data? {
        lock.lock()
        defer { lock.unlock() }
        return defaults.data(forKey: "swiftgram.ayuGram.folderTitle.v1.\(id)")
    }
    func setFolderTitleData(id: Int32, data: Data?) {
        lock.lock()
        let key = "swiftgram.ayuGram.folderTitle.v1.\(id)"
        if let data { defaults.set(data, forKey: key) }
        else { defaults.removeObject(forKey: key) }
        lock.unlock()
    }
}

/// Options added after the original privacy/client snapshots. Decoding keeps
/// defaults for missing keys, so future fields never reset stored choices.
public struct AyuGramExtraSettings: Codable, Equatable {
    /// Save, copy, share and forward content of protected chats.
    public var ignoreCopyProtection = true
    public var ignoreIOSRestrictions = true
    /// Screenshots and screen recordings of protected and secret content.
    public var allowScreenshots = true
    /// While online status is hidden, report offline after each sent message.
    public var offlineAfterSending = true
    /// While read receipts are hidden, a sent message still reads that chat.
    public var readOnSend = true
    /// Ghost Mode item in the Chats tab long-press menu.
    public var ghostQuickToggle = true
    public var silentSending: Int32 = 0
    public var scheduleInGhost = false
    public var disableAds = true
    public var searchEngine: Int32 = 0
    public var assistantBubble = true
    public var disableLiquidGlass = false
    public var androidInterface = false
    public var virtualKeyboard = false
    public var disableLinkWarning = false
    public var disableGreetingSticker = false
    public var dimDeletedMessages = false
    public var repeatMessage = true
    public var confirmStickers = false
    public var confirmGifs = false
    public var linkedPostMedia = false
    public var localEdit = false
    public var confirmReadReceipt = true
    /// Daily anonymous ping with the build, install source and signing certificate.
    public var anonymousStats = true
    public var chatCopilot = true
    public var profileV2 = true
    public var chatListV2 = false
    public var legacyPlayer = false
    public var lyricsRomanization = true
    public var musicLinkCards = true
    public var musicIsland = true
    public var profileNowPlaying = false
    public var sensitiveContent = false
    public var nsfwFilter = false
    public var loudWarning = true
    public var stripMediaMetadata = false
    public var randomFileNames = false
    public var cleanTrackingLinks = false
    public var blurAppSwitcher = false
    public var hidePhoneWhileRecording = true
    public var noVoiceAutoplay = false
    public var rememberPlaybackSpeed = false
    public var playerKeepScreenOn = false
    public var disableHaptics = false
    public var accentPerAccount = false
    public var hidePaidReactionGlow = false
    public var translateInputButton = false
    /// Keeps the app running in the background with silent audio and posts local notifications: 0 off, -1 always, else minutes after leaving the app.

    public var sendsSilently: Bool {
        return silentSending == 2 || (silentSending == 1 && AyuGramSettings.shared.snapshot.ghostMode)
    }

    public init() {}

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let defaults = AyuGramExtraSettings()
        self.ignoreCopyProtection = try container.decodeIfPresent(Bool.self, forKey: .ignoreCopyProtection) ?? defaults.ignoreCopyProtection
        self.ignoreIOSRestrictions = try container.decodeIfPresent(Bool.self, forKey: .ignoreIOSRestrictions) ?? defaults.ignoreIOSRestrictions
        self.allowScreenshots = try container.decodeIfPresent(Bool.self, forKey: .allowScreenshots) ?? defaults.allowScreenshots
        self.offlineAfterSending = try container.decodeIfPresent(Bool.self, forKey: .offlineAfterSending) ?? defaults.offlineAfterSending
        self.readOnSend = try container.decodeIfPresent(Bool.self, forKey: .readOnSend) ?? defaults.readOnSend
        self.ghostQuickToggle = try container.decodeIfPresent(Bool.self, forKey: .ghostQuickToggle) ?? defaults.ghostQuickToggle
        self.silentSending = try container.decodeIfPresent(Int32.self, forKey: .silentSending) ?? defaults.silentSending
        self.scheduleInGhost = try container.decodeIfPresent(Bool.self, forKey: .scheduleInGhost) ?? defaults.scheduleInGhost
        self.disableAds = try container.decodeIfPresent(Bool.self, forKey: .disableAds) ?? defaults.disableAds
        self.searchEngine = try container.decodeIfPresent(Int32.self, forKey: .searchEngine) ?? defaults.searchEngine
        self.assistantBubble = try container.decodeIfPresent(Bool.self, forKey: .assistantBubble) ?? defaults.assistantBubble
        self.disableLiquidGlass = try container.decodeIfPresent(Bool.self, forKey: .disableLiquidGlass) ?? defaults.disableLiquidGlass
        self.androidInterface = try container.decodeIfPresent(Bool.self, forKey: .androidInterface) ?? defaults.androidInterface
        self.virtualKeyboard = try container.decodeIfPresent(Bool.self, forKey: .virtualKeyboard) ?? defaults.virtualKeyboard
        self.disableLinkWarning = try container.decodeIfPresent(Bool.self, forKey: .disableLinkWarning) ?? defaults.disableLinkWarning
        self.disableGreetingSticker = try container.decodeIfPresent(Bool.self, forKey: .disableGreetingSticker) ?? defaults.disableGreetingSticker
        self.dimDeletedMessages = try container.decodeIfPresent(Bool.self, forKey: .dimDeletedMessages) ?? defaults.dimDeletedMessages
        self.repeatMessage = try container.decodeIfPresent(Bool.self, forKey: .repeatMessage) ?? defaults.repeatMessage
        self.confirmStickers = try container.decodeIfPresent(Bool.self, forKey: .confirmStickers) ?? defaults.confirmStickers
        self.confirmGifs = try container.decodeIfPresent(Bool.self, forKey: .confirmGifs) ?? defaults.confirmGifs
        self.linkedPostMedia = try container.decodeIfPresent(Bool.self, forKey: .linkedPostMedia) ?? defaults.linkedPostMedia
        self.localEdit = try container.decodeIfPresent(Bool.self, forKey: .localEdit) ?? defaults.localEdit
        self.confirmReadReceipt = try container.decodeIfPresent(Bool.self, forKey: .confirmReadReceipt) ?? defaults.confirmReadReceipt
        self.anonymousStats = try container.decodeIfPresent(Bool.self, forKey: .anonymousStats) ?? defaults.anonymousStats
        self.chatCopilot = try container.decodeIfPresent(Bool.self, forKey: .chatCopilot) ?? defaults.chatCopilot
        self.profileV2 = try container.decodeIfPresent(Bool.self, forKey: .profileV2) ?? defaults.profileV2
        self.chatListV2 = try container.decodeIfPresent(Bool.self, forKey: .chatListV2) ?? defaults.chatListV2
        self.legacyPlayer = try container.decodeIfPresent(Bool.self, forKey: .legacyPlayer) ?? defaults.legacyPlayer
        self.lyricsRomanization = try container.decodeIfPresent(Bool.self, forKey: .lyricsRomanization) ?? defaults.lyricsRomanization
        self.musicLinkCards = try container.decodeIfPresent(Bool.self, forKey: .musicLinkCards) ?? defaults.musicLinkCards
        self.musicIsland = try container.decodeIfPresent(Bool.self, forKey: .musicIsland) ?? defaults.musicIsland
        self.profileNowPlaying = try container.decodeIfPresent(Bool.self, forKey: .profileNowPlaying) ?? defaults.profileNowPlaying
        self.sensitiveContent = try container.decodeIfPresent(Bool.self, forKey: .sensitiveContent) ?? defaults.sensitiveContent
        self.nsfwFilter = try container.decodeIfPresent(Bool.self, forKey: .nsfwFilter) ?? defaults.nsfwFilter
        self.loudWarning = try container.decodeIfPresent(Bool.self, forKey: .loudWarning) ?? defaults.loudWarning
        self.stripMediaMetadata = try container.decodeIfPresent(Bool.self, forKey: .stripMediaMetadata) ?? defaults.stripMediaMetadata
        self.randomFileNames = try container.decodeIfPresent(Bool.self, forKey: .randomFileNames) ?? defaults.randomFileNames
        self.cleanTrackingLinks = try container.decodeIfPresent(Bool.self, forKey: .cleanTrackingLinks) ?? defaults.cleanTrackingLinks
        self.blurAppSwitcher = try container.decodeIfPresent(Bool.self, forKey: .blurAppSwitcher) ?? defaults.blurAppSwitcher
        self.hidePhoneWhileRecording = try container.decodeIfPresent(Bool.self, forKey: .hidePhoneWhileRecording) ?? defaults.hidePhoneWhileRecording
        self.noVoiceAutoplay = try container.decodeIfPresent(Bool.self, forKey: .noVoiceAutoplay) ?? defaults.noVoiceAutoplay
        self.rememberPlaybackSpeed = try container.decodeIfPresent(Bool.self, forKey: .rememberPlaybackSpeed) ?? defaults.rememberPlaybackSpeed
        self.playerKeepScreenOn = try container.decodeIfPresent(Bool.self, forKey: .playerKeepScreenOn) ?? defaults.playerKeepScreenOn
        self.disableHaptics = try container.decodeIfPresent(Bool.self, forKey: .disableHaptics) ?? defaults.disableHaptics
        self.accentPerAccount = try container.decodeIfPresent(Bool.self, forKey: .accentPerAccount) ?? defaults.accentPerAccount
        self.hidePaidReactionGlow = try container.decodeIfPresent(Bool.self, forKey: .hidePaidReactionGlow) ?? defaults.hidePaidReactionGlow
        self.translateInputButton = try container.decodeIfPresent(Bool.self, forKey: .translateInputButton) ?? defaults.translateInputButton
    }
}

public extension AyuGramSettings {
    /// UserDefaults mirror read by the Objective-C screenshot protection helper.
    static let allowScreenshotsDefaultsKey = "AyuGramAllowScreenshots"

    var extra: AyuGramExtraSettings {
        lock.lock()
        defer { lock.unlock() }
        if let cached = extraCache {
            return cached
        }
        let value = defaults.data(forKey: extraKey).flatMap { try? JSONDecoder().decode(AyuGramExtraSettings.self, from: $0) } ?? AyuGramExtraSettings()
        extraCache = value
        return value
    }

    func updateExtra(_ transform: (inout AyuGramExtraSettings) -> Void) {
        lock.lock()
        var value = extraCache ?? defaults.data(forKey: extraKey).flatMap { try? JSONDecoder().decode(AyuGramExtraSettings.self, from: $0) } ?? AyuGramExtraSettings()
        transform(&value)
        if let data = try? JSONEncoder().encode(value) {
            defaults.set(data, forKey: extraKey)
        }
        defaults.set(value.allowScreenshots, forKey: Self.allowScreenshotsDefaultsKey)
        extraCache = value
        lock.unlock()
        NotificationCenter.default.post(name: Self.didChange, object: self)
    }

    /// Ghost Mode switch used by quick toggles outside the settings screen.
    func setGhostMode(_ enabled: Bool) {
        update { $0.ghostMode = enabled }
    }

    static let chatListV2AtLaunch: Bool = AyuGramSettings.shared.extra.chatListV2
}
