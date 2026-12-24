import Foundation
import UIKit
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import MediaResources
import AccountContext
import WallpaperResources

public func storeChatWallpaper(accountManager: AccountManager<TelegramAccountManagerTypes>, autoNightModeTriggered: Bool, wallpaper: TelegramWallpaper?) -> Signal<Void, NoError> {
    return updatePresentationThemeSettingsInteractively(accountManager: accountManager, { current in
        var themeSpecificChatWallpapers = current.themeSpecificChatWallpapers
        let themeReference: PresentationThemeReference
        if autoNightModeTriggered {
            themeReference = current.automaticThemeSwitchSetting.theme
        } else {
            themeReference = current.theme
        }
        let accentColor = current.themeSpecificAccentColors[themeReference.index]
        if let accentColor, accentColor.baseColor == .custom {
            themeSpecificChatWallpapers[coloredThemeIndex(reference: themeReference, accentColor: accentColor)] = wallpaper
        } else {
            themeSpecificChatWallpapers[coloredThemeIndex(reference: themeReference, accentColor: accentColor)] = nil
            if accentColor == nil && themeReference == .builtin(.night) {
                themeSpecificChatWallpapers[coloredThemeIndex(reference: themeReference, accentColor: PresentationThemeAccentColor(baseColor: .blue))] = nil
            }
            themeSpecificChatWallpapers[themeReference.index] = wallpaper
        }
        return current.withUpdatedThemeSpecificChatWallpapers(themeSpecificChatWallpapers)
    })
}

private func wallpaperResource(_ wallpaper: TelegramWallpaper) -> TelegramMediaResource? {
    switch wallpaper {
    case let .file(file):
        return file.file.resource
    case let .image(representations, _):
        return largestImageRepresentation(representations)?.resource
    default:
        return nil
    }
}

private func wallpaperResourceData(context: AccountContext, resource: TelegramMediaResource) -> Data? {
    if let path = context.engine.resources.completedResourcePath(id: EngineMediaResource.Id(resource.id)), let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedRead) {
        return data
    }
    if let path = context.sharedContext.accountManager.resources.completedResourcePath(resource: EngineMediaResource(resource)), let data = try? Data(contentsOf: URL(fileURLWithPath: path), options: .mappedRead) {
        return data
    }
    return nil
}

public func prepareBlurredChatWallpaper(context: AccountContext, wallpaper: TelegramWallpaper, completion: @escaping (Bool) -> Void) {
    guard let resource = wallpaperResource(wallpaper) else {
        completion(true)
        return
    }
    guard let data = wallpaperResourceData(context: context, resource: resource) else {
        completion(false)
        return
    }
    context.sharedContext.accountManager.resources.storeResourceData(id: EngineMediaResource.Id(resource.id), data: data, synchronous: true)
    let _ = (context.sharedContext.accountManager.mediaBox.cachedResourceRepresentation(resource, representation: CachedBlurredWallpaperRepresentation(), complete: true, fetch: true)
    |> filter({ $0.complete })
    |> take(1)
    |> deliverOnMainQueue).start(next: { _ in
        completion(true)
    })
}

private func copyChatWallpaperToSharedStore(context: AccountContext, wallpaper: TelegramWallpaper) -> Bool {
    guard case let .file(file) = wallpaper else {
        return true
    }
    guard let data = wallpaperResourceData(context: context, resource: file.file.resource) else {
        return false
    }
    let resources = context.sharedContext.accountManager.resources
    if wallpaper.isPattern, !file.settings.colors.isEmpty, file.settings.intensity != nil {
        resources.storeResourceData(id: EngineMediaResource.Id(file.file.resource.id), data: data, synchronous: true)
        if let thumbnailResource = file.file.previewRepresentations.first?.resource, let thumbnailData = wallpaperResourceData(context: context, resource: thumbnailResource) {
            resources.storeResourceData(id: EngineMediaResource.Id(thumbnailResource.id), data: thumbnailData, synchronous: true)
        }
    } else {
        resources.storeResourceData(id: EngineMediaResource.Id(file.file.resource.id), data: data)
    }
    return true
}

public func applyChatWallpaper(context: AccountContext, wallpaper: TelegramWallpaper, options: WallpaperPresentationOptions, addToCollection: Bool, completion: @escaping (Bool) -> Void) {
    let store: (TelegramWallpaper) -> Void = { wallpaper in
        let baseSettings = wallpaper.settings
        let updatedSettings = WallpaperSettings(blur: options.contains(.blur), motion: options.contains(.motion), colors: baseSettings?.colors ?? [], intensity: baseSettings?.intensity, rotation: baseSettings?.rotation)
        let wallpaper = wallpaper.withUpdatedSettings(updatedSettings)

        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let followsTheme = presentationData.chatBubbleCorners.bubbleMode && wallpaper.isBasicallyEqual(to: presentationData.theme.chat.defaultWallpaper)
        let _ = (storeChatWallpaper(accountManager: context.sharedContext.accountManager, autoNightModeTriggered: presentationData.autoNightModeTriggered, wallpaper: followsTheme ? nil : wallpaper)
        |> deliverOnMainQueue).start(completed: {
            completion(true)
        })

        if addToCollection {
            let _ = saveWallpaper(account: context.account, wallpaper: wallpaper).start()
        }
        let _ = installWallpaper(account: context.account, wallpaper: wallpaper).start()
        let _ = (context.sharedContext.accountManager.transaction { transaction in
            WallpapersState.update(transaction: transaction, { state in
                var state = state
                if let index = state.wallpapers.firstIndex(where: {
                    $0.isBasicallyEqual(to: wallpaper)
                }) {
                    state.wallpapers.remove(at: index)
                }
                state.wallpapers.insert(wallpaper, at: 0)
                return state
            })
        }).start()
    }

    let apply: (TelegramWallpaper) -> Void = { updatedWallpaper in
        if options.contains(.blur) {
            prepareBlurredChatWallpaper(context: context, wallpaper: wallpaper, completion: { ready in
                if ready {
                    store(updatedWallpaper)
                } else {
                    completion(false)
                }
            })
        } else if copyChatWallpaperToSharedStore(context: context, wallpaper: updatedWallpaper) {
            store(updatedWallpaper)
        } else {
            completion(false)
        }
    }

    if case let .image(currentRepresentations, currentSettings) = wallpaper, let uploadManager = context.wallpaperUploadManager {
        let _ = (uploadManager.stateSignal()
        |> take(1)
        |> deliverOnMainQueue).start(next: { status in
            switch status {
            case let .uploaded(uploadedWallpaper, resultWallpaper):
                if case let .image(uploadedRepresentations, _) = uploadedWallpaper, uploadedRepresentations == currentRepresentations {
                    apply(resultWallpaper.withUpdatedSettings(currentSettings))
                    return
                }
            case let .uploading(uploadedWallpaper, _):
                if case let .image(uploadedRepresentations, uploadedSettings) = uploadedWallpaper, uploadedRepresentations == currentRepresentations, uploadedSettings != currentSettings {
                    apply(uploadedWallpaper.withUpdatedSettings(currentSettings))
                    return
                }
            default:
                break
            }
            apply(wallpaper)
        })
    } else {
        var updatedWallpaper = wallpaper
        if var settings = wallpaper.settings {
            settings.motion = options.contains(.motion)
            updatedWallpaper = updatedWallpaper.withUpdatedSettings(settings)
        }
        apply(updatedWallpaper)
    }
}
