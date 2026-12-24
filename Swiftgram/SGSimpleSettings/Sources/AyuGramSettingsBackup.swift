import Foundation

public enum AyuGramSettingsBackupError: Error {
    case unreadable
    case wrongFormat
    case newerVersion
    case writeFailed
}

public struct AyuGramSettingsBackupSummary {
    public let settings: Int
    public let files: Int
    public let skippedFiles: Int
}

public enum AyuGramSettingsBackup {
    public static let fileExtension = "ayugramconfig"
    private static let format = "ayugram.settings"
    private static let version = 1
    private static let maxFileSize = 60 * 1024 * 1024
    private static let maxTotalSize = 250 * 1024 * 1024
    private static let maxArchiveSize = maxTotalSize + 8 * 1024 * 1024
    private static let maxFiles = 4096
    private static let fileDirectories = ["AyuGramAppearance", "AyuBadges", "AyuFonts", "AyuRoundDesign", "AyuCustomIcon"]

    private static let messageStyleKey = "ayugram.messageStyle.v1"
    private static let messageStyles = 0 ... 2

    public static var messageStyle: Int32? {
        get {
            return (UserDefaults.standard.object(forKey: messageStyleKey) as? NSNumber)?.int32Value
        }
        set {
            UserDefaults.standard.set(newValue.map { Int($0) }, forKey: messageStyleKey)
        }
    }

    public static var messageStyleRestored: ((Int32) -> Void)?

    private static let portableSimpleKeys: Set<SGSimpleSettings.Keys> = [
        .showTabNames, .startTelescopeWithRearCam, .accountColorsSaturation, .uploadSpeedBoost, .downloadSpeedBoost,
        .bottomTabStyle, .rememberLastFolder, .sendLargePhotos, .outgoingPhotoQuality, .disableSwipeToRecordStory,
        .quickTranslateButton, .hideReactions, .showRepostToStory, .showRepostToStoryV2, .contextShowSelectFromUser,
        .contextShowSaveToCloud, .contextShowRestrict, .contextShowHideForwardName, .contextShowReport,
        .contextShowReply, .contextShowPin, .contextShowSaveMedia, .contextShowMessageReplies, .contextShowJson,
        .disableScrollToNextChannel, .disableScrollToNextTopic, .disableChatSwipeOptions,
        .disableDeleteChatSwipeOption, .disableGalleryCamera, .disableGalleryCameraPreview, .disableSendAsButton,
        .disableSnapDeletionEffect, .stickerSize, .stickerTimestamp, .hideRecordingButton, .hideTabBar, .showDC,
        .showCreationDate, .showRegDate, .compactChatList, .chatListLines, .compactFolderNames,
        .allChatsTitleLengthOverride, .allChatsHidden, .defaultEmojisFirst, .messageDoubleTapActionOutgoing,
        .wideChannelPosts, .forceEmojiTab, .forceBuiltInMic, .secondsInMessages, .hideChannelBottomButton,
        .forceSystemSharing, .videoPIPSwipeDirection, .legacyNotificationsFix, .inputToolbar,
        .pinnedMessageNotifications, .mentionsAndRepliesNotifications, .customAppBadge, .nyStyle, .wideTabBar,
        .tabBarSearchEnabled, .hideStories, .showProfileId, .sendWithReturnKey, .videoControlsInFooter,
        .combinedMediaViewer
    ]

    private static let portableDataKeys: Set<String> = [
        "swiftgram.ayuGram.appearance.v1", "swiftgram.ayuGram.effects.v1", "swiftgram.ayuGram.personalization.v1",
        "swiftgram.ayuGram.video.v1", "ayugram.tabBarLayout.v1", "ayuGram.power.rules.v1", "swiftgram.ayuGram.voiceFx.v1",
        "swiftgram.ayuGram.notifications.v1"
    ]

    private static let portableStringKeys: Set<String> = ["swiftgram.ayuGram.iconSelection.v1", "ayugram.assistant.language"]

    private static let portableNumberKeys: Set<String> = [
        "ayu.glass.opacity.v1", "ayu.legacySettingsLayout.v1", "ayugram.adaptiveIcons.enabled",
        "ayugram.adaptiveIcons.custom", "ayugram.adaptiveIcons.accent", "ayugram.oledMode.enabled",
        "ayuGram.profileExtras.showBubbles", "ayuGram.power.cap60", "ayuGram.power.backgroundPause",
        "ayuGram.power.lowPowerAsHeat", "ayuGram.power.thermalAdaptive", messageStyleKey
    ]

    private static let portableFlags: [String: Set<String>] = [
        "swiftgram.ayuGram.extra.v1": [
            "ghostQuickToggle", "disableAds", "assistantBubble", "disableLiquidGlass", "androidInterface", "virtualKeyboard",
            "disableGreetingSticker", "dimDeletedMessages", "repeatMessage", "profileV2", "chatListV2",
            "legacyPlayer", "lyricsRomanization", "musicLinkCards", "musicIsland", "linkedPostMedia", "localEdit",
            "stripMediaMetadata", "randomFileNames", "cleanTrackingLinks", "blurAppSwitcher", "hidePhoneWhileRecording", "noVoiceAutoplay",
            "rememberPlaybackSpeed", "playerKeepScreenOn", "disableHaptics", "accentPerAccount", "hidePaidReactionGlow",
            "translateInputButton"
        ],
        "ayuGram.sending.v1": ["antiCaps", "capitalizeFirst", "tidySpaces", "keepInlineCaption"]
    ]

    static func isTransferable(_ key: String, group: Bool) -> Bool {
        if let simple = SGSimpleSettings.Keys(rawValue: key) {
            return portableSimpleKeys.contains(simple) && (!group || SGSimpleSettings.groupDefaultValues[key] != nil)
        }
        return !group && (portableDataKeys.contains(key) || portableStringKeys.contains(key)
            || portableNumberKeys.contains(key) || portableFlags[key] != nil)
    }

    private static func portableValue(_ value: Any, key: String, group: Bool, merging defaults: UserDefaults? = nil) -> Any? {
        guard isTransferable(key, group: group) else { return nil }
        if let fields = portableFlags[key] {
            guard let data = value as? Data, data.count < 1024 * 1024,
                  let incoming = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
            var result: [String: Any] = [:]
            if let existing = defaults?.object(forKey: key) {
                guard let data = existing as? Data,
                      let original = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
                result = original
            }
            var count = 0
            for field in fields {
                if let flag = incoming[field] as? Bool {
                    result[field] = flag
                    count += 1
                }
            }
            guard count > 0 else { return nil }
            return try? JSONSerialization.data(withJSONObject: result)
        }
        if portableDataKeys.contains(key) {
            guard let data = value as? Data, data.count <= 1024 * 1024,
                  (try? JSONSerialization.jsonObject(with: data)) is [String: Any] else { return nil }
            if key == "swiftgram.ayuGram.personalization.v1" {
                guard let settings = try? JSONDecoder().decode(AyuGramPersonalizationSettings.self, from: data),
                      settings.customFontFile.isEmpty || AyuGramPersonalization.isValidAsset(settings.customFontFile, badge: false),
                      settings.appBadgeImageFile.isEmpty || AyuGramPersonalization.isValidAsset(settings.appBadgeImageFile, badge: true) else { return nil }
            }
            return data
        }
        let expected = SGSimpleSettings.defaultValues[key] ?? SGSimpleSettings.groupDefaultValues[key]
        if portableStringKeys.contains(key) || expected is String {
            guard let string = value as? String, string.utf8.count <= 4096 else { return nil }
            return string
        }
        let maximum = key == "ayugram.adaptiveIcons.custom" || key == "ayugram.adaptiveIcons.accent" ? Double(UInt32.max) : Double(Int32.max)
        guard let number = value as? NSNumber, number.doubleValue.isFinite,
              number.doubleValue >= Double(Int32.min), number.doubleValue <= maximum else { return nil }
        if key == messageStyleKey {
            guard let style = Int(exactly: number.doubleValue), messageStyles.contains(style) else { return nil }
            return style
        }
        return number
    }

    private static var groupDefaults: UserDefaults? {
        return UserDefaults(suiteName: APP_GROUP_IDENTIFIER)
    }

    private static func storedValues(_ defaults: UserDefaults, domain: String?, group: Bool) -> [String: Any] {
        let source: [String: Any]
        if let domain, let persistent = defaults.persistentDomain(forName: domain) {
            source = persistent
        } else {
            source = defaults.dictionaryRepresentation()
        }
        var result: [String: Any] = [:]
        for (key, value) in source {
            result[key] = portableValue(value, key: key, group: group)
        }
        return result
    }

    private static var applicationSupport: URL? {
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
    }

    private struct RoundDesignManifest: Decodable {
        struct Overlay: Decodable {
            let kind: Int
            let imageFile: String?
        }
        let overlays: [Overlay]

        static func imageFiles(_ data: Data) -> Set<String>? {
            guard data.count <= 1024 * 1024,
                  let manifest = try? JSONDecoder().decode(Self.self, from: data) else { return nil }
            let names = manifest.overlays.compactMap { $0.imageFile }
            guard names.allSatisfy({ $0.hasSuffix(".png") && isSafeRelativePath("AyuRoundDesign/" + $0) }) else { return nil }
            return Set(manifest.overlays.filter { $0.kind == 0 }.compactMap { $0.imageFile })
        }
    }

    private static func collectFiles() -> (files: [String: Data], skipped: Int) {
        guard let base = applicationSupport?.resolvingSymlinksInPath().standardizedFileURL else {
            return ([:], 0)
        }
        var files: [String: Data] = [:]
        var skipped = 0
        var total = 0
        let manager = FileManager.default
        for directory in fileDirectories {
            let root = base.appendingPathComponent(directory, isDirectory: true)
            guard let rootValues = try? root.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey]),
                  rootValues.isDirectory == true, rootValues.isSymbolicLink == false else {
                continue
            }
            var roundImages: Set<String>?
            if directory == "AyuRoundDesign" {
                let manifestURL = root.appendingPathComponent("design.json")
                guard manager.fileExists(atPath: manifestURL.path) else {
                    continue
                }
                guard let values = try? manifestURL.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]),
                      values.isRegularFile == true, values.isSymbolicLink == false,
                      let size = values.fileSize, size <= maxFileSize, total + size <= maxTotalSize, files.count < maxFiles,
                      let data = try? Data(contentsOf: manifestURL), data.count == size,
                      let names = RoundDesignManifest.imageFiles(data) else {
                    skipped += 1
                    continue
                }
                files[directory + "/design.json"] = data
                total += data.count
                roundImages = names
            }
            let rootComponents = root.pathComponents
            guard let enumerator = manager.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey], options: [.skipsHiddenFiles]) else {
                continue
            }
            for case let url as URL in enumerator {
                guard let values = try? url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey, .isSymbolicLinkKey]),
                      values.isRegularFile == true, values.isSymbolicLink == false else {
                    continue
                }
                let components = url.standardizedFileURL.pathComponents
                guard components.count > rootComponents.count, components.starts(with: rootComponents) else {
                    continue
                }
                let relative = ([directory] + components.dropFirst(rootComponents.count)).joined(separator: "/")
                if let roundImages {
                    guard url.pathExtension == "png", relative == directory + "/" + url.lastPathComponent,
                          roundImages.contains(url.lastPathComponent) else {
                        continue
                    }
                }
                guard isSafeRelativePath(relative), safeURL(relative, base: base) != nil else {
                    continue
                }
                guard let size = values.fileSize, size <= maxFileSize, total + size <= maxTotalSize, files.count < maxFiles else {
                    skipped += 1
                    continue
                }
                guard let data = try? Data(contentsOf: url), data.count == size else {
                    skipped += 1
                    continue
                }
                total += data.count
                files[relative] = data
            }
        }
        return (files, skipped)
    }

    public static func export(includeFiles: Bool, build: String) throws -> (URL, AyuGramSettingsBackupSummary) {
        let standard = storedValues(.standard, domain: Bundle.main.bundleIdentifier, group: false)
        var group: [String: Any] = [:]
        if let groupDefaults {
            group = storedValues(groupDefaults, domain: APP_GROUP_IDENTIFIER, group: true)
        }
        let collected: (files: [String: Data], skipped: Int) = includeFiles ? collectFiles() : (files: [:], skipped: 0)
        let payload: [String: Any] = [
            "format": format,
            "version": version,
            "build": build,
            "created": Date(),
            "standard": standard,
            "group": group,
            "files": collected.files
        ]
        guard let data = try? PropertyListSerialization.data(fromPropertyList: payload, format: .binary, options: 0), data.count <= maxArchiveSize else {
            throw AyuGramSettingsBackupError.writeFailed
        }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd-HHmm"
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent("AyuSettingsExport", isDirectory: true)
        let url = directory.appendingPathComponent("AyuGram-\(formatter.string(from: Date()))-\(UUID().uuidString.prefix(8)).\(fileExtension)")
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try data.write(to: url, options: [.atomic, .completeFileProtection])
        } catch {
            throw AyuGramSettingsBackupError.writeFailed
        }
        return (url, AyuGramSettingsBackupSummary(settings: standard.count + group.count, files: collected.files.count, skippedFiles: collected.skipped))
    }

    private static func isSafeRelativePath(_ path: String) -> Bool {
        guard path.utf8.count <= 512, !path.contains("\\"), path.rangeOfCharacter(from: .controlCharacters) == nil else {
            return false
        }
        let parts = path.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        guard parts.count >= 2, !parts.contains(where: { $0.isEmpty || $0.hasPrefix(".") || $0.utf8.count > 255 }) else { return false }
        let file = parts[1]
        let ext = (file as NSString).pathExtension.lowercased()
        switch parts[0] {
        case "AyuGramAppearance":
            return parts.count == 2 && ["jpg", "jpeg", "png", "heic", "heif", "gif", "webp", "bmp", "tiff", "tif", "avif", "mov", "mp4", "m4v", "avi"].contains(ext)
        case "AyuBadges":
            guard AyuBadgeStore.isValidId(file) else { return false }
            if parts.count == 3 { return parts[2] == "badge.json" }
            return parts.count == 4 && parts[2] == "assets" && AyuBadgeStore.isValidAsset(parts[3])
                && ["jpg", "jpeg", "png", "webp"].contains((parts[3] as NSString).pathExtension.lowercased())
        case "AyuFonts":
            return parts.count == 2 && (AyuGramPersonalization.isValidAsset(file, badge: false)
                || AyuGramPersonalization.isValidAsset(file, badge: true))
        case "AyuRoundDesign":
            return parts.count == 2 && (file == "design.json" || (file.hasPrefix("img-") && ext == "png"))
        case "AyuCustomIcon":
            return parts.count == 2 && (file == "state.json" || file == "photo.jpg"
                || (ext == "jpg" && UUID(uuidString: (file as NSString).deletingPathExtension) != nil))
        default:
            return false
        }
    }

    private static func safeURL(_ path: String, base: URL) -> URL? {
        var current = base
        for part in path.split(separator: "/") {
            current.appendPathComponent(String(part))
            if let attributes = try? FileManager.default.attributesOfItem(atPath: current.path),
               attributes[.type] as? FileAttributeType == .typeSymbolicLink {
                return nil
            }
        }
        return current
    }

    private static func acceptedFiles(_ payload: [String: Any]) -> (files: [String: Data], skipped: Int) {
        guard let stored = payload["files"] as? [String: Any] else { return ([:], 0) }
        let designPath = "AyuRoundDesign/design.json"
        let images = (stored[designPath] as? Data).flatMap(RoundDesignManifest.imageFiles)
        var result: [String: Data] = [:]
        var total = 0
        var seen = Set<String>()
        for path in stored.keys.sorted() {
            guard let data = stored[path] as? Data, isSafeRelativePath(path),
                  data.count <= maxFileSize, total + data.count <= maxTotalSize, result.count < maxFiles,
                  seen.insert(path.lowercased()).inserted else { continue }
            if path.hasPrefix("AyuRoundDesign/") {
                guard let images, path == designPath || images.contains((path as NSString).lastPathComponent) else { continue }
            }
            result[path] = data
            total += data.count
        }
        return (result, stored.count - result.count)
    }

    public static func read(_ url: URL) throws -> [String: Any] {
        let accessing = url.startAccessingSecurityScopedResource()
        defer {
            if accessing {
                url.stopAccessingSecurityScopedResource()
            }
        }
        guard url.isFileURL,
              let metadata = try? url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]),
              metadata.isRegularFile == true, metadata.isSymbolicLink == false,
              let size = metadata.fileSize, size > 0, size <= maxArchiveSize,
              let data = try? Data(contentsOf: url, options: .mappedIfSafe), data.count == size else {
            throw AyuGramSettingsBackupError.unreadable
        }
        guard let object = try? PropertyListSerialization.propertyList(from: data, options: [], format: nil), let payload = object as? [String: Any], payload["format"] as? String == format else {
            throw AyuGramSettingsBackupError.wrongFormat
        }
        guard let fileVersion = payload["version"] as? Int, fileVersion > 0 else {
            throw AyuGramSettingsBackupError.wrongFormat
        }
        if fileVersion > version {
            throw AyuGramSettingsBackupError.newerVersion
        }
        for (key, limit) in [("files", maxFiles), ("standard", 2048), ("group", 2048)] where payload[key] != nil {
            guard let values = payload[key] as? [String: Any], values.count <= limit else {
                throw AyuGramSettingsBackupError.wrongFormat
            }
        }
        return payload
    }

    public static func describe(_ payload: [String: Any]) -> AyuGramSettingsBackupSummary {
        let standard = (payload["standard"] as? [String: Any])?.filter { portableValue($0.value, key: $0.key, group: false) != nil }.count ?? 0
        let group = (payload["group"] as? [String: Any])?.filter { portableValue($0.value, key: $0.key, group: true) != nil }.count ?? 0
        let accepted = acceptedFiles(payload)
        return AyuGramSettingsBackupSummary(settings: standard + group, files: accepted.files.count, skippedFiles: accepted.skipped)
    }

    public static func apply(_ payload: [String: Any]) -> AyuGramSettingsBackupSummary {
        var settings = 0
        var files = 0
        var restoresMessageStyle = false
        let accepted = acceptedFiles(payload)
        for (section, defaults, isGroup) in [("standard", UserDefaults.standard, false), ("group", groupDefaults, true)] {
            guard let values = payload[section] as? [String: Any], let defaults else { continue }
            for (key, value) in values {
                guard let imported = portableValue(value, key: key, group: isGroup, merging: defaults) else { continue }
                defaults.set(imported, forKey: key)
                settings += 1
                if key == messageStyleKey {
                    restoresMessageStyle = true
                }
            }
        }
        if let base = applicationSupport {
            let manager = FileManager.default
            for (path, data) in accepted.files {
                guard let url = safeURL(path, base: base) else { continue }
                do {
                    try manager.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try data.write(to: url, options: .atomic)
                    files += 1
                } catch {
                    continue
                }
            }
        }
        let skipped = accepted.skipped + accepted.files.count - files
        UserDefaults.standard.synchronize()
        groupDefaults?.synchronize()
        AyuGramSending.reloadFromStore()
        AyuGramTabBarLayout.reloadFromStore()
        AyuGramNotificationRules.reloadFromStore()
        if restoresMessageStyle, let messageStyle {
            messageStyleRestored?(messageStyle)
        }
        NotificationCenter.default.post(name: AyuGramSettings.didChange, object: nil)
        return AyuGramSettingsBackupSummary(settings: settings, files: files, skippedFiles: skipped)
    }
}
