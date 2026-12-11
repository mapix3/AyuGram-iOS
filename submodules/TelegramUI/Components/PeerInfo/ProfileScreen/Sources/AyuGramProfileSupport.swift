import Foundation
import UIKit
import Display
import TelegramCore
import SGSimpleSettings
import AyuGramProfileExtras
import SGStrings

let ayuProfileFakeGiftPrefix = "ayufake:"
private let ayuProfileOrbitLimit = 8

func ayuProfileOrbitGift(_ gift: StarGift.UniqueGift, id: String) -> ProfileGiftOrbitsView.Gift? {
    var model: TelegramMediaFile?
    var pattern: TelegramMediaFile?
    var color = UIColor.white
    for attribute in gift.attributes {
        switch attribute {
        case let .model(_, file, _, _):
            model = file
        case let .pattern(_, file, _):
            pattern = file
        case let .backdrop(_, _, innerColor, _, _, _, _):
            color = UIColor(rgb: UInt32(bitPattern: innerColor))
        default:
            break
        }
    }
    guard let model else {
        return nil
    }
    return ProfileGiftOrbitsView.Gift(id: id, title: gift.title, number: gift.number, model: model, pattern: pattern, color: color)
}

func ayuProfileMergedOrbitGifts(real: [ProfileGiftOrbitsView.Gift], entry: AyuGramProfileEntry?, fakeItems: [AyuGramFakeNftItem], peerId: EnginePeer.Id, accountPeerId: EnginePeer.Id) -> (gifts: [ProfileGiftOrbitsView.Gift], fakes: [String: StarGift.UniqueGift]) {
    guard ayuGramProfileExtrasSupported(peerId) else {
        return (real, [:])
    }
    let hidesReal = ayuGramProfileHidesRealGifts(entry: entry, peerId: peerId, accountPeerId: accountPeerId)
    let showsAllFakes = ayuGramProfileBubblesVisible(entry: entry)
    let realGifts = hidesReal ? [] : real
    var slugs = Set(realGifts.map { $0.id.lowercased() })
    var pinned: [ProfileGiftOrbitsView.Gift] = []
    var others: [ProfileGiftOrbitsView.Gift] = []
    var fakes: [String: StarGift.UniqueGift] = [:]
    for item in fakeItems {
        guard let gift = item.displayGift else {
            continue
        }
        let slug = gift.slug.lowercased()
        if slugs.contains(slug) {
            continue
        }
        if !item.nft.pinned && !showsAllFakes {
            continue
        }
        let id = ayuProfileFakeGiftPrefix + slug
        guard let orbitGift = ayuProfileOrbitGift(gift, id: id) else {
            continue
        }
        slugs.insert(slug)
        fakes[id] = gift
        if item.nft.pinned {
            pinned.append(orbitGift)
        } else {
            others.append(orbitGift)
        }
    }
    let merged = Array((pinned + realGifts + others).prefix(ayuProfileOrbitLimit))
    return (merged, fakes)
}

func ayuProfileEffectiveEmojiStatus(user: TelegramUser, accountPeerId: EnginePeer.Id) -> PeerEmojiStatus? {
    let peerId = user.id
    guard ayuGramProfileExtrasSupported(peerId), let entry = ayuGramProfileEntry(peerId: peerId, refresh: false) else {
        return user.emojiStatus
    }
    let hidesReal = ayuGramProfileHidesRealGifts(entry: entry, peerId: peerId, accountPeerId: accountPeerId)
    if let slug = entry.statusSlug?.lowercased(), let gift = AyuGramFakeNftResolver.shared.cachedGift(slug: slug), let status = ayuGramFakeEmojiStatus(gift: ayuGramFakeDisplayGift(gift)) {
        return status
    }
    if hidesReal, let status = user.emojiStatus, case .starGift = status.content {
        return nil
    }
    return user.emojiStatus
}

func ayuProfileCoverMedia(peerId: EnginePeer.Id) -> AyuGramProfileLocalMedia? {
    guard ayuGramProfileExtrasSupported(peerId) else {
        return nil
    }
    return AyuGramProfileRelay.shared.localMedia(rawId: ayuGramRawPeerId(peerId))
}

func ayuProfileListMedia(peerId: EnginePeer.Id) -> AyuGramProfileLocalMedia? {
    guard ayuGramProfileExtrasSupported(peerId) else {
        return nil
    }
    return AyuGramProfileRelay.shared.localListMedia(rawId: ayuGramRawPeerId(peerId))
}

func ayuProfileStickerSources(peerId: EnginePeer.Id) -> [String: AyuProfileStickerSource] {
    guard ayuGramProfileExtrasSupported(peerId) else {
        return [:]
    }
    let rawId = ayuGramRawPeerId(peerId)
    var result: [String: AyuProfileStickerSource] = [:]
    for (slot, media) in AyuGramProfileRelay.shared.stickerMedia(rawId: rawId) {
        let local = AyuGramProfileRelay.shared.localStickerMedia(rawId: rawId, slot: slot)
        let aspect: CGFloat = media.width > 0 && media.height > 0 ? CGFloat(media.width) / CGFloat(media.height) : 1.0
        result[slot] = AyuProfileStickerSource(url: local?.url, isVideo: media.isVideo, aspect: aspect)
    }
    return result
}

func ayuProfileBio(peerId: EnginePeer.Id) -> String? {
    guard ayuGramProfileExtrasSupported(peerId) else {
        return nil
    }
    return AyuGramProfileRelay.shared.bio(rawId: ayuGramRawPeerId(peerId))
}

func ayuProfileStyle(peerId: EnginePeer.Id) -> AyuGramProfileStyle? {
    return ayuGramProfileEntry(peerId: peerId, refresh: false)?.style
}

func ayuProfileFakeStatusGift(user: TelegramUser, accountPeerId: EnginePeer.Id) -> StarGift.UniqueGift? {
    guard ayuGramProfileExtrasSupported(user.id), let entry = ayuGramProfileEntry(peerId: user.id, refresh: false), let slug = entry.statusSlug?.lowercased() else {
        return nil
    }
    guard let gift = AyuGramFakeNftResolver.shared.cachedGift(slug: slug) else {
        return nil
    }
    return ayuGramFakeDisplayGift(gift)
}

func ayuProfileCoverBrightness(peerId: EnginePeer.Id) -> CGFloat {
    return CGFloat(ayuGramProfileEntry(peerId: peerId, refresh: false)?.brightness ?? 0.0)
}

func ayuProfileNowPlayingCard(peerId: EnginePeer.Id?, languageCode: String) -> ProfileLeadingCardView.Content? {
    guard let peerId, let entry = ayuGramProfileEntry(peerId: peerId), let nowPlaying = entry.nowPlaying, nowPlaying.isFresh else {
        return nil
    }
    let source: String
    switch nowPlaying.source {
    case "spotify":
        source = "Spotify"
    case "applemusic":
        source = "Apple Music"
    default:
        source = "AyuGram"
    }
    let label = i18n("Ayu.ProfileExtras.NowPlayingLabel", languageCode)
    let via = i18n("Ayu.ProfileExtras.NowPlayingVia", languageCode, "%@").replacingOccurrences(of: "%@", with: source)
    return .nowPlaying(label: label, title: nowPlaying.title, artist: nowPlaying.artist, via: via, cover: nowPlaying.cover, rawPeerId: entry.id)
}
