import Foundation
import QuartzCore
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext
import TelegramUIPreferences
import UniversalMediaPlayer
import PeerMessagesMediaPlaylist

final class AyuGramPluginPlayer {
    private struct Track: Equatable {
        let dialogId: Int64
        let messageId: Int64
        let type: MediaManagerPlayerType
        let isRound: Bool
        let title: String
        let performer: String
        var isPaused: Bool
        var isLoading: Bool
        let duration: Double
        let speed: Double
        let order: Int32
        let looping: Int32
        let seekId: Int

        var kind: String {
            switch self.type {
            case .voice:
                return "voice"
            case .music:
                return "music"
            case .file:
                return "file"
            }
        }
    }

    private weak var runtime: AyuGramPythonRuntime?
    private let disposable = MetaDisposable()
    private var isFollowing = false
    private var track: Track?
    private var position = 0.0
    private var moment = 0.0

    init(runtime: AyuGramPythonRuntime) {
        self.runtime = runtime
    }

    deinit {
        self.disposable.dispose()
    }

    private var context: AccountContext? {
        guard let runtime = self.runtime, runtime.isRunning, let context = runtime.manager?.context, context.account.peerId == runtime.accountPeerId else {
            return nil
        }
        return context
    }

    var state: [String: Any] {
        self.follow()
        guard let track = self.track else {
            return [:]
        }
        var position = self.position
        if !track.isPaused && !track.isLoading && self.moment > 0.0 {
            position += (CACurrentMediaTime() - self.moment) * track.speed
        }
        if track.duration > 0.0 {
            position = min(position, track.duration)
        }
        return [
            "dialogId": String(track.dialogId),
            "messageId": track.messageId,
            "kind": track.kind,
            "round": track.isRound,
            "title": track.title,
            "performer": track.performer,
            "position": max(0.0, position),
            "duration": track.duration,
            "paused": track.isPaused,
            "loading": track.isLoading,
            "speed": track.speed,
            "order": Int(track.order),
            "looping": Int(track.looping),
            "seek": track.seekId
        ]
    }

    private func follow() {
        guard !self.isFollowing, let context = self.context else {
            return
        }
        self.isFollowing = true
        let accountPeerId = context.account.peerId
        self.disposable.set((context.sharedContext.mediaManager.globalMediaPlayerState
        |> deliverOnMainQueue).startStrict(next: { [weak self] value in
            if let value, value.0.peerId == accountPeerId {
                self?.changed(value.1, value.2)
            } else {
                self?.replace(nil)
            }
        }))
    }

    private func changed(_ value: SharedMediaPlayerItemPlaybackStateOrLoading, _ type: MediaManagerPlayerType) {
        guard case let .state(state) = value else {
            if var track = self.track {
                track.isLoading = true
                self.replace(track)
            }
            return
        }
        guard let item = state.item.id as? PeerMessagesMediaPlaylistItemId else {
            self.replace(nil)
            return
        }
        var title = ""
        var performer = ""
        if case let .music(name, artist, _, _, _)? = state.item.displayData {
            title = name ?? ""
            performer = artist ?? ""
        }
        var isRound = false
        if case .instantVideo? = state.item.playbackData?.type {
            isRound = true
        }
        let status = state.status
        var isPaused = false
        var isLoading = false
        switch status.status {
        case .playing:
            break
        case .paused:
            isPaused = true
        case let .buffering(_, whilePlaying, _, _):
            isPaused = !whilePlaying
            isLoading = whilePlaying
        }
        self.position = status.timestamp
        self.moment = status.generationTimestamp
        self.replace(Track(dialogId: ayuGramDialogId(item.messageId.peerId), messageId: Int64(ayuGramMessageId(item.messageId)), type: type, isRound: isRound, title: title, performer: performer, isPaused: isPaused, isLoading: isLoading, duration: status.duration, speed: status.baseRate, order: state.order.rawValue, looping: state.looping.rawValue, seekId: status.seekId))
    }

    private func replace(_ track: Track?) {
        guard self.track != track else {
            return
        }
        self.track = track
        self.runtime?.played(self.state)
    }

    func act(_ name: String, _ value: Double) -> Bool {
        self.follow()
        guard let context = self.context, let track = self.track else {
            return false
        }
        let manager = context.sharedContext.mediaManager
        switch name {
        case "play":
            manager.playlistControl(.playback(.play), type: track.type)
        case "pause":
            manager.playlistControl(.playback(.pause), type: track.type)
        case "next":
            manager.playlistControl(.next, type: track.type)
        case "previous":
            manager.playlistControl(.previous, type: track.type)
        case "seek":
            manager.playlistControl(.seek(max(0.0, value)), type: track.type)
        case "speed":
            let rate = AudioPlaybackRate(max(0.2, min(10.0, value)))
            manager.playlistControl(.setBaseRate(rate), type: track.type)
            if case .voice = track.type {
                let _ = updateMusicPlaybackSettingsInteractively(accountManager: context.sharedContext.accountManager, { $0.withUpdatedVoicePlaybackRate(rate) }).startStandalone()
            }
        case "order":
            guard let order = MusicPlaybackSettingsOrder(rawValue: Int32(value)) else {
                return false
            }
            manager.playlistControl(.setOrder(order), type: track.type)
        case "looping":
            guard let looping = MusicPlaybackSettingsLooping(rawValue: Int32(value)) else {
                return false
            }
            manager.playlistControl(.setLooping(looping), type: track.type)
        case "stop":
            manager.setPlaylist(nil, type: track.type, control: .playback(.pause))
        default:
            return false
        }
        return true
    }

    func open(_ options: [String: Any], completion: @escaping AyuGramPluginCompletion) {
        guard let context = self.context, let dialogId = options.number("dialogId"), let messageId = options.number("messageId") else {
            completion(.arguments)
            return
        }
        let wanted = (options["items"] as? [[Any]] ?? []).prefix(1000).compactMap { item -> (Int64, Int64)? in
            guard item.count == 2, let dialogId = AyuGramPluginArguments.int64(item[0]), let id = AyuGramPluginArguments.int64(item[1]) else {
                return nil
            }
            return (dialogId, id)
        }
        let _ = (context.account.postbox.transaction { transaction -> (Message, [Message])? in
            guard let message = AyuGramPluginDialogs.message(dialogId, messageId, transaction: transaction) else {
                return nil
            }
            return (message, wanted.compactMap { AyuGramPluginDialogs.message($0.0, $0.1, transaction: transaction) })
        }
        |> deliverOnMainQueue).startStandalone(next: { [weak self] found in
            guard let self, let context = self.context, let (message, list) = found else {
                completion(.value(false))
                return
            }
            self.follow()
            let type = peerMessageMediaPlayerType(EngineMessage(message)) ?? .file
            var location = PeerMessagesPlaylistLocation.singleMessage(message.id)
            if list.count > 1, list.contains(where: { $0.id == message.id }) {
                location = .custom(messages: .single((list, Int32(list.count), false)), canReorder: false, at: message.id, loadMore: nil, hidePanel: false)
            } else if case .voice = type, message.tags.contains(.voiceOrInstantVideo) {
                location = .messages(chatLocation: .peer(id: message.id.peerId), tagMask: .voiceOrInstantVideo, at: message.id)
            } else if case .music = type, message.tags.contains(.music) {
                location = .messages(chatLocation: .peer(id: message.id.peerId), tagMask: .music, at: message.id)
            }
            let playlist = PeerMessagesMediaPlaylist(context: context, location: location, chatLocationContextHolder: nil)
            context.sharedContext.mediaManager.setPlaylist((context, playlist), type: type, control: .playback(.play))
            completion(.value(true))
        })
    }

    func close() {
        self.isFollowing = true
        self.disposable.dispose()
        self.track = nil
    }
}

extension AyuGramPythonRuntime {
    func playerCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        switch method {
        case "player.state":
            return .value(ayuGramPluginOnMain(timeout: 3.0, { self.player.state }) ?? [:])
        case "player.act":
            guard let name = arguments.string(0) else {
                return .arguments
            }
            let value = arguments.values.count > 1 ? (arguments.values[1] as? NSNumber)?.doubleValue ?? 0.0 : 0.0
            return .value(ayuGramPluginOnMain(timeout: 3.0, { self.player.act(name, value) }) ?? false)
        default:
            return nil
        }
    }

    func playerPost(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) -> Bool {
        guard method == "player.open" else {
            return false
        }
        let options = arguments.object(0)
        DispatchQueue.main.async {
            self.player.open(options, completion: completion)
        }
        return true
    }
}
