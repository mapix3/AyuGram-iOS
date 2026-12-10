import Foundation
import UIKit
import Display
import TelegramPresentationData
import ComponentFlow
import ComponentDisplayAdapters
import AccountContext
import TelegramCore
import GlobalControlPanelsContext
import SwiftSignalKit
import UniversalMediaPlayer
import UndoUI
import OverlayStatusController
import TelegramUIPreferences
import PresentationDataUtils
import TelegramStringFormatting
import SGSimpleSettings
import SGStrings

public final class MediaPlaybackHeaderPanelComponent: Component {
    public let context: AccountContext
    public let theme: PresentationTheme
    public let strings: PresentationStrings
    public let data: GlobalControlPanelsContext.MediaPlayback
    public let controller: () -> ViewController?
    public let shouldPerformAction: ((@escaping () -> Void) -> Void)?
    let islandVersion: Int
    
    public init(
        context: AccountContext,
        theme: PresentationTheme,
        strings: PresentationStrings,
        data: GlobalControlPanelsContext.MediaPlayback,
        controller: @escaping () -> ViewController?,
        shouldPerformAction: ((@escaping () -> Void) -> Void)? = nil
    ) {
        self.context = context
        self.theme = theme
        self.strings = strings
        self.data = data
        self.controller = controller
        self.shouldPerformAction = shouldPerformAction
        self.islandVersion = AyuMusicIslandStore.version
    }
    
    public static func ==(lhs: MediaPlaybackHeaderPanelComponent, rhs: MediaPlaybackHeaderPanelComponent) -> Bool {
        if lhs.islandVersion != rhs.islandVersion {
            return false
        }
        if lhs.context !== rhs.context {
            return false
        }
        if lhs.theme !== rhs.theme {
            return false
        }
        if lhs.strings !== rhs.strings {
            return false
        }
        if lhs.data != rhs.data {
            return false
        }
        return true
    }
    
    public final class View: UIView {
        private var panel: MediaNavigationAccessoryPanel?
        
        private var component: MediaPlaybackHeaderPanelComponent?
        private weak var state: EmptyComponentState?
        
        private var playlistPreloadDisposable: Disposable?
        private var isExpanded = false
        private var island: AyuMusicIslandView?
        private var latestPlaybackStatus: MediaPlayerStatus?
        private var islandStatusDisposable: Disposable?
        private var loadedArtworkTrackId: String?
        private var cachedArtworkImage: UIImage?
        private var artworkDataDisposable: Disposable?
        private var artworkFetchDisposable: Disposable?
        private var keyboardObserver: NSObjectProtocol?
        
        public override init(frame: CGRect) {
            super.init(frame: frame)
            self.keyboardObserver = NotificationCenter.default.addObserver(forName: UIResponder.keyboardWillShowNotification, object: nil, queue: .main, using: { [weak self] _ in
                self?.setExpanded(false, animated: true)
            })
        }
        
        required public init?(coder: NSCoder) {
            fatalError("init(coder:) has not been implemented")
        }
        
        deinit {
            self.playlistPreloadDisposable?.dispose()
            self.artworkDataDisposable?.dispose()
            self.artworkFetchDisposable?.dispose()
            self.islandStatusDisposable?.dispose()
            if let keyboardObserver = self.keyboardObserver {
                NotificationCenter.default.removeObserver(keyboardObserver)
            }
        }

        public override func didMoveToWindow() {
            super.didMoveToWindow()
            if self.window == nil && self.isExpanded {
                self.setExpanded(false, animated: false)
            }
        }

        private func setExpanded(_ expanded: Bool, animated: Bool) {
            guard self.isExpanded != expanded else {
                return
            }
            if expanded {
                guard AyuGramSettings.shared.extra.musicIsland, let component = self.component, case .music = component.data.kind, self.island != nil else {
                    return
                }
                UIImpactFeedbackGenerator(style: .medium).impactOccurred()
            }
            self.isExpanded = expanded
            self.island?.setExpanded(expanded)
            AyuMusicIslandStore.bump()
            guard let component = self.component else {
                return
            }
            if let controller = component.controller(), self.window != nil {
                controller.requestLayout(transition: animated ? .animated(duration: 0.45, curve: .spring) : .immediate)
            }
        }

        private func handleIslandStatus(_ status: MediaPlayerStatus) {
            self.latestPlaybackStatus = status
            self.syncIsland()
        }

        private func syncIsland() {
            guard let island = self.island, let component = self.component else {
                return
            }
            let strings = component.strings
            island.apply(state: self.makeInlineState(component: component), strings: (
                hide: i18n("Ayu.MusicIsland.Hide", strings.baseLanguageCode),
                stop: strings.VoiceOver_Media_PlaybackStop,
                play: strings.VoiceOver_Media_PlaybackPlay,
                pause: strings.VoiceOver_Media_PlaybackPause,
                previous: i18n("Ayu.MusicIsland.Previous", strings.baseLanguageCode),
                next: i18n("Ayu.MusicIsland.Next", strings.baseLanguageCode)
            ))
            self.syncIslandArtwork(component: component)
        }

        private func syncIslandArtwork(component: MediaPlaybackHeaderPanelComponent) {
            guard let island = self.island else {
                return
            }
            let trackId = String(describing: component.data.item.stableId)
            if self.loadedArtworkTrackId == trackId {
                if let cached = self.cachedArtworkImage {
                    island.applyArtwork(cached, key: trackId, animated: false)
                }
                return
            }
            self.loadedArtworkTrackId = trackId
            self.cachedArtworkImage = nil
            self.artworkDataDisposable?.dispose()
            self.artworkFetchDisposable?.dispose()
            let fallback = ayuInlineMakeFallbackArtwork(title: "", isVoiceOrVideo: false, isDark: component.theme.overallDarkAppearance)
            island.applyArtwork(fallback, key: trackId, animated: true)
            let (dataDisposable, fetchDisposable) = ayuInlineLoadTelegramArtwork(account: component.data.account, item: component.data.item, completion: { [weak self] image in
                guard let self, self.loadedArtworkTrackId == trackId, let image else {
                    return
                }
                self.cachedArtworkImage = image
                self.island?.applyArtwork(image, key: trackId, animated: true)
            })
            self.artworkDataDisposable = dataDisposable
            self.artworkFetchDisposable = fetchDisposable
        }

        private func makeIsland(component: MediaPlaybackHeaderPanelComponent) -> AyuMusicIslandView {
            let island = AyuMusicIslandView(frame: CGRect())
            island.onTap = { [weak self] in
                self?.panel?.tapAction?()
            }
            island.onLongPress = { [weak self] in
                guard let self else {
                    return
                }
                self.setExpanded(!self.isExpanded, animated: true)
            }
            island.onRequestCollapse = { [weak self] in
                self?.setExpanded(false, animated: true)
            }
            island.onTogglePlayPause = { [weak self] in
                self?.panel?.togglePlayPause?()
            }
            island.onPrevious = { [weak self] in
                self?.panel?.playPrevious?()
            }
            island.onNext = { [weak self] in
                self?.panel?.playNext?()
            }
            island.onSeek = { [weak self] seconds in
                guard let self, let component = self.component else {
                    return
                }
                component.context.sharedContext.mediaManager.playlistControl(.seek(seconds), type: component.data.kind)
            }
            island.onHide = { [weak self] in
                guard let self, let component = self.component else {
                    return
                }
                self.setExpanded(false, animated: false)
                GlobalControlPanelsContext.ayuDismissMediaPanel(key: String(describing: component.data.item.stableId))
            }
            island.onStop = { [weak self] in
                guard let self else {
                    return
                }
                self.setExpanded(false, animated: false)
                self.panel?.close?()
            }
            self.islandStatusDisposable?.dispose()
            self.islandStatusDisposable = (component.context.sharedContext.mediaManager.globalMediaPlayerState
            |> deliverOnMainQueue).start(next: { [weak self] value in
                guard let self else {
                    return
                }
                if let value, case let .state(state) = value.1 {
                    self.handleIslandStatus(state.status)
                }
            })
            return island
        }

        private func makeInlineState(component: MediaPlaybackHeaderPanelComponent) -> AyuInlineMusicState {
            let presentationData = component.context.sharedContext.currentPresentationData.with { $0 }
            let strings = component.strings
            let item = component.data.item
            var title = strings.MediaPlayer_UnknownTrack
            var subtitle = strings.MediaPlayer_UnknownArtist
            if let displayData = item.displayData {
                switch displayData {
                case let .music(trackTitle, performer, _, _, _):
                    title = trackTitle ?? strings.MediaPlayer_UnknownTrack
                    subtitle = performer ?? strings.MediaPlayer_UnknownArtist
                case let .voice(author, peer):
                    title = author?.displayTitle(strings: strings, displayOrder: presentationData.nameDisplayOrder) ?? ""
                    if let peer {
                        if case let .channel(channel) = peer, case .broadcast = channel.info {
                            subtitle = strings.MusicPlayer_VoiceNote
                        } else if case .legacyGroup = peer {
                            subtitle = peer.displayTitle(strings: strings, displayOrder: presentationData.nameDisplayOrder)
                        } else if case .channel = peer {
                            subtitle = peer.displayTitle(strings: strings, displayOrder: presentationData.nameDisplayOrder)
                        } else {
                            subtitle = strings.MusicPlayer_VoiceNote
                        }
                    } else {
                        subtitle = strings.MusicPlayer_VoiceNote
                    }
                case let .instantVideo(author, peer, timestamp):
                    title = author?.displayTitle(strings: strings, displayOrder: presentationData.nameDisplayOrder) ?? ""
                    if let peer {
                        switch peer {
                        case .legacyGroup, .channel:
                            subtitle = peer.displayTitle(strings: strings, displayOrder: presentationData.nameDisplayOrder)
                        default:
                            subtitle = strings.Message_VideoMessage
                        }
                    } else {
                        subtitle = strings.Message_VideoMessage
                    }
                    if title == subtitle {
                        subtitle = humanReadableStringForTimestamp(strings: strings, dateTimeFormat: presentationData.dateTimeFormat, timestamp: timestamp).string
                    }
                }
            }

            let status = self.latestPlaybackStatus ?? MediaPlayerStatus(generationTimestamp: 0.0, duration: 0.0, dimensions: CGSize(), timestamp: 0.0, baseRate: 1.0, seekId: 0, status: .paused, soundEnabled: true)
            let isPlaying: Bool
            switch status.status {
            case .playing:
                isPlaying = true
            case let .buffering(_, whilePlaying, _, _):
                isPlaying = whilePlaying
            case .paused:
                isPlaying = false
            }

            let hasPrevious: Bool
            let hasNext: Bool
            switch component.data.playbackOrder {
            case .regular:
                hasPrevious = component.data.previousItem != nil
                hasNext = component.data.nextItem != nil
            case .reversed:
                hasPrevious = component.data.nextItem != nil
                hasNext = component.data.previousItem != nil
            case .random:
                hasPrevious = false
                hasNext = false
            }

            let canSeek = item.playbackData?.type != .instantVideo && status.duration > 0.0
            let theme = component.theme
            return AyuInlineMusicState(
                trackId: String(describing: item.stableId),
                title: title,
                subtitle: subtitle,
                isPlaying: isPlaying,
                duration: status.duration,
                timestamp: status.timestamp,
                generationTimestamp: status.generationTimestamp,
                baseRate: status.baseRate > 0.0 ? status.baseRate : 1.0,
                canSeek: canSeek,
                hasPrevious: hasPrevious,
                hasNext: hasNext,
                isDark: theme.overallDarkAppearance,
                primaryTextColor: theme.rootController.navigationBar.primaryTextColor,
                secondaryTextColor: theme.rootController.navigationBar.secondaryTextColor,
                controlColor: theme.chat.inputPanel.panelControlColor,
                glassTintColor: theme.rootController.navigationBar.opaqueBackgroundColor
            )
        }

        private func performAction(_ action: @escaping () -> Void) {
            guard let component = self.component else {
                return
            }
            if let shouldPerformAction = component.shouldPerformAction {
                shouldPerformAction(action)
            } else {
                action()
            }
        }
        
        func update(component: MediaPlaybackHeaderPanelComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
            let themeUpdated = self.component?.theme !== component.theme
            
            self.component = component
            self.state = state
            
            let panel: MediaNavigationAccessoryPanel
            if let current = self.panel {
                panel = current
            } else {
                panel = MediaNavigationAccessoryPanel(context: component.context, presentationData: PresentationData(
                    strings: component.strings,
                    theme: component.theme,
                    autoNightModeTriggered: false,
                    chatWallpaper: .builtin(WallpaperSettings()),
                    chatFontSize: .regular,
                    chatBubbleCorners: PresentationChatBubbleCorners(mainRadius: 0.0, auxiliaryRadius: 0.0, mergeBubbleCorners: true),
                    listsFontSize: .regular,
                    dateTimeFormat: PresentationDateTimeFormat(),
                    nameDisplayOrder: .firstLast,
                    nameSortOrder: .firstLast,
                    reduceMotion: false,
                    largeEmoji: false
                ))
                self.panel = panel
                self.addSubview(panel.view)
                
                let delayedStatus = component.context.sharedContext.mediaManager.globalMediaPlayerState
                |> mapToSignal { value -> Signal<(Account, SharedMediaPlayerItemPlaybackStateOrLoading, MediaManagerPlayerType)?, NoError> in
                    guard let value = value else {
                        return .complete()
                    }
                    switch value.1 {
                    case .state:
                        return .single(value)
                    case .loading:
                        return .single(value) |> delay(0.1, queue: .mainQueue())
                    }
                }
                
                panel.containerNode.headerNode.playbackStatus = delayedStatus
                |> deliverOnMainQueue
                |> map { state -> MediaPlayerStatus in
                    let status: MediaPlayerStatus
                    if let stateOrLoading = state?.1, case let .state(state) = stateOrLoading {
                        status = state.status
                    } else {
                        status = MediaPlayerStatus(generationTimestamp: 0.0, duration: 0.0, dimensions: CGSize(), timestamp: 0.0, baseRate: 1.0, seekId: 0, status: .paused, soundEnabled: true)
                    }
                    return status
                }
                
                panel.containerNode.headerNode.displayScrubber = component.data.item.playbackData?.type != .instantVideo
                panel.getController = { [weak self] in
                    guard let self, let component = self.component else {
                        return nil
                    }
                    return component.controller()
                }
                panel.presentInGlobalOverlay = { [weak self] c in
                    guard let self, let component = self.component else {
                        return
                    }
                    component.controller()?.presentInGlobalOverlay(c)
                }
                panel.close = { [weak self] in
                    guard let self, let component = self.component else {
                        return
                    }
                    component.context.sharedContext.mediaManager.setPlaylist(nil, type: component.data.kind, control: SharedMediaPlayerControlAction.playback(.pause))
                }
                panel.setRate = { [weak self] rate, changeType in
                    guard let self, let component = self.component else {
                        return
                    }
                    let _ = (component.context.sharedContext.accountManager.transaction { transaction -> AudioPlaybackRate in
                        let settings = transaction.getSharedData(ApplicationSpecificSharedDataKeys.musicPlaybackSettings)?.get(MusicPlaybackSettings.self) ?? MusicPlaybackSettings.defaultSettings
                        
                        transaction.updateSharedData(ApplicationSpecificSharedDataKeys.musicPlaybackSettings, { _ in
                            return EnginePreferencesEntry(settings.withUpdatedVoicePlaybackRate(rate))
                        })
                        return rate
                    }
                    |> deliverOnMainQueue).start(next: { [weak self] baseRate in
                        guard let self, let component = self.component else {
                            return
                        }
                        component.context.sharedContext.mediaManager.playlistControl(.setBaseRate(baseRate), type: component.data.kind)
                        
                        var hasTooltip = false
                        component.controller()?.forEachController({ controller in
                            if let controller = controller as? UndoOverlayController {
                                hasTooltip = true
                                controller.dismissWithCommitAction()
                            }
                            return true
                        })
                        
                        let presentationData = component.context.sharedContext.currentPresentationData.with { $0 }
                        let text: String?
                        let rate: CGFloat?
                        if case let .sliderCommit(previousValue, newValue) = changeType {
                            let value = String(format: "%0.1f", baseRate.doubleValue)
                            if baseRate == .x1 {
                                text = presentationData.strings.Conversation_AudioRateTooltipNormal
                            } else {
                                text = presentationData.strings.Conversation_AudioRateTooltipCustom(value).string
                            }
                            if newValue > previousValue {
                                rate = .infinity
                            } else if newValue < previousValue {
                                rate = -.infinity
                            } else {
                                rate = nil
                            }
                        } else if baseRate == .x1 {
                            text = presentationData.strings.Conversation_AudioRateTooltipNormal
                            rate = 1.0
                        } else if baseRate == .x1_5 {
                            text = presentationData.strings.Conversation_AudioRateTooltip15X
                            rate = 1.5
                        } else if baseRate == .x2 {
                            text = presentationData.strings.Conversation_AudioRateTooltipSpeedUp
                            rate = 2.0
                        } else {
                            text = nil
                            rate = nil
                        }
                        var showTooltip = true
                        if case .sliderChange = changeType {
                            showTooltip = false
                        }
                        if let rate, let text, showTooltip {
                            let controller = UndoOverlayController(
                                presentationData: presentationData,
                                content: .audioRate(
                                    rate: rate,
                                    text: text
                                ),
                                elevatedLayout: false,
                                animateInAsReplacement: hasTooltip,
                                action: { action in
                                    return true
                                }
                            )
                            //strongSelf.audioRateTooltipController = controller
                            component.controller()?.present(controller, in: .current)
                        }
                    })
                }
                panel.togglePlayPause = { [weak self] in
                    self?.performAction({ [weak self] in
                        guard let self, let component = self.component else {
                            return
                        }
                        component.context.sharedContext.mediaManager.playlistControl(.playback(.togglePlayPause), type: component.data.kind)
                    })
                }
                panel.playPrevious = { [weak self] in
                    self?.performAction({ [weak self] in
                        guard let self, let component = self.component else {
                            return
                        }
                        component.context.sharedContext.mediaManager.playlistControl(.next, type: component.data.kind)
                    })
                }
                panel.playNext = { [weak self] in
                    self?.performAction({ [weak self] in
                        guard let self, let component = self.component else {
                            return
                        }
                        component.context.sharedContext.mediaManager.playlistControl(.previous, type: component.data.kind)
                    })
                }
                panel.tapAction = { [weak self] in
                    self?.performAction({ [weak self] in
                        guard let self, let component = self.component, let controller = component.controller(), let navigationController = controller.navigationController as? NavigationController else {
                            return
                        }

                        // A RICH message's audio plays out of an `InstantPageMediaPlaylist` — the file lives in
                        // the message's `RichTextMessageAttribute`, not in `message.media` — so neither the item
                        // id nor the location is a `PeerMessages*` one and the branch below never matched: the
                        // mini player was inert for it. Open the same overlay music player the chat-history
                        // playlists open, anchored on the message the playlist came from. That works because a
                        // rich message IS `.music`-tagged (`tagsForStoreMessage` folds the attribute's media in),
                        // so the player's own music-tagged history list finds it.
                        if let instantPageLocation = component.data.playlistLocation as? InstantPagePlaylistLocation {
                            // An Instant View page has no message to open — leave it inert, as before.
                            guard let messageId = instantPageLocation.messageId else {
                                return
                            }
                            guard case .music = component.data.kind else {
                                // Voice / instant video: jump to the message, mirroring the non-music arm below.
                                component.context.sharedContext.navigateToChat(accountId: component.context.account.id, peerId: messageId.peerId, messageId: messageId)
                                return
                            }
                            let controllerContext: AccountContext
                            if component.data.account.id == component.context.account.id {
                                controllerContext = component.context
                            } else {
                                controllerContext = component.context.sharedContext.makeTempAccountContext(account: component.data.account)
                            }
                            // The queue is built from synthesized Local-id rows, one per track, so it
                            // must be anchored on the PLAYING track's synthesized id — the rich
                            // message's own id is not among those rows.
                            var anchorMessageId = messageId
                            if let indexProviding = component.data.item.id as? InstantPagePlaylistItemIndexProviding {
                                anchorMessageId = EngineMessage.Id(peerId: messageId.peerId, namespace: Namespaces.Message.Local, id: Int32(clamping: indexProviding.instantPageMediaIndex))
                            }
                            let playerController = component.context.sharedContext.makeOverlayAudioPlayerController(context: controllerContext, chatLocation: .peer(id: messageId.peerId), type: component.data.kind, initialMessageId: anchorMessageId, initialOrder: component.data.playbackOrder, playlistLocation: instantPageLocation, parentNavigationController: navigationController)
                            self.window?.endEditing(true)
                            playerController.navigationPresentation = .flatModal
                            controller.push(playerController)
                            return
                        }

                        if let id = component.data.item.id as? PeerMessagesMediaPlaylistItemId, let playlistLocation = component.data.playlistLocation as? PeerMessagesPlaylistLocation {
                            if case .music = component.data.kind {
                                switch playlistLocation {
                                case .custom, .savedMusic:
                                    let controllerContext: AccountContext
                                    if component.data.account.id == component.context.account.id {
                                        controllerContext = component.context
                                    } else {
                                        controllerContext = component.context.sharedContext.makeTempAccountContext(account: component.data.account)
                                    }
                                    let playerController = component.context.sharedContext.makeOverlayAudioPlayerController(context: controllerContext, chatLocation: .peer(id: id.messageId.peerId), type: component.data.kind, initialMessageId: id.messageId, initialOrder: component.data.playbackOrder, playlistLocation: playlistLocation, parentNavigationController: navigationController)
                                    self.window?.endEditing(true)
                                    playerController.navigationPresentation = .flatModal
                                    controller.push(playerController)
                                case let .messages(chatLocation, _, _):
                                    let signal = component.context.sharedContext.messageFromPreloadedChatHistoryViewForLocation(id: id.messageId, location: ChatHistoryLocationInput(content: .InitialSearch(subject: MessageHistoryInitialSearchSubject(location: .id(id.messageId)), count: 60, highlight: true, setupReply: false), id: 0), context: component.context, chatLocation: chatLocation, subject: nil, chatLocationContextHolder: Atomic<ChatLocationContextHolder?>(value: nil), tag: .tag(EngineMessage.Tags.music))

                                    var cancelImpl: (() -> Void)?
                                    let presentationData = component.context.sharedContext.currentPresentationData.with { $0 }
                                    let progressSignal = Signal<Never, NoError> { [weak self] subscriber in
                                        let controller = OverlayStatusController(theme: presentationData.theme, type: .loading(cancelled: {
                                            cancelImpl?()
                                        }))
                                        self?.component?.controller()?.present(controller, in: .window(.root))
                                        return ActionDisposable { [weak controller] in
                                            Queue.mainQueue().async() {
                                                controller?.dismiss()
                                            }
                                        }
                                    }
                                    |> runOn(Queue.mainQueue())
                                    |> delay(0.15, queue: Queue.mainQueue())
                                    let progressDisposable = MetaDisposable()
                                    var progressStarted = false
                                    self.playlistPreloadDisposable?.dispose()
                                    self.playlistPreloadDisposable = (signal
                                    |> afterDisposed {
                                        Queue.mainQueue().async {
                                            progressDisposable.dispose()
                                        }
                                    }
                                    |> deliverOnMainQueue).start(next: { [weak self] index in
                                        guard let self, let component = self.component else {
                                            return
                                        }
                                        if let _ = index.0 {
                                            let controllerContext: AccountContext
                                            if component.data.account.id == component.context.account.id {
                                                controllerContext = component.context
                                            } else {
                                                controllerContext = component.context.sharedContext.makeTempAccountContext(account: component.data.account)
                                            }
                                            let playerController = component.context.sharedContext.makeOverlayAudioPlayerController(context: controllerContext, chatLocation: chatLocation, type: component.data.kind, initialMessageId: id.messageId, initialOrder: component.data.playbackOrder, playlistLocation: nil, parentNavigationController: navigationController)
                                            self.window?.endEditing(true)
                                            playerController.navigationPresentation = .flatModal
                                            controller.push(playerController)
                                        } else if index.1 {
                                            if !progressStarted {
                                                progressStarted = true
                                                progressDisposable.set(progressSignal.start())
                                            }
                                        }
                                    }, completed: {
                                    })
                                    cancelImpl = { [weak self] in
                                        self?.playlistPreloadDisposable?.dispose()
                                    }
                                default:
                                    break
                                }
                            } else {
                                component.context.sharedContext.navigateToChat(accountId: component.context.account.id, peerId: id.messageId.peerId, messageId: id.messageId)
                            }
                        }
                    })
                }
            }
            
            let useIsland: Bool
            if AyuGramSettings.shared.extra.musicIsland, case .music = component.data.kind {
                useIsland = true
            } else {
                useIsland = false
            }
            if !useIsland && self.isExpanded {
                self.isExpanded = false
                self.island?.setExpanded(false)
            }

            let size = CGSize(width: availableSize.width, height: useIsland && self.isExpanded ? AyuMusicIslandView.expandedHeight : AyuMusicIslandView.collapsedHeight)
            let panelFrame = CGRect(origin: CGPoint(), size: CGSize(width: availableSize.width, height: 40.0))
            transition.setFrame(view: panel.view, frame: panelFrame)
            panel.updateLayout(size: panelFrame.size, leftInset: 0.0, rightInset: 0.0, transition: transition.containedViewLayoutTransition)
            
            switch component.data.playbackOrder {
            case .regular:
                panel.containerNode.headerNode.playbackItems = (component.data.item, component.data.previousItem, component.data.nextItem)
            case .reversed:
                panel.containerNode.headerNode.playbackItems = (component.data.item, component.data.nextItem, component.data.previousItem)
            case .random:
                panel.containerNode.headerNode.playbackItems = (component.data.item, nil, nil)
            }
            
            if themeUpdated {
                panel.containerNode.updatePresentationData(PresentationData(
                    strings: component.strings,
                    theme: component.theme,
                    autoNightModeTriggered: false,
                    chatWallpaper: .builtin(WallpaperSettings()),
                    chatFontSize: .regular,
                    chatBubbleCorners: PresentationChatBubbleCorners(mainRadius: 0.0, auxiliaryRadius: 0.0, mergeBubbleCorners: true),
                    listsFontSize: .regular,
                    dateTimeFormat: PresentationDateTimeFormat(),
                    nameDisplayOrder: .firstLast,
                    nameSortOrder: .firstLast,
                    reduceMotion: false,
                    largeEmoji: false
                ))
            }

            if useIsland {
                let island: AyuMusicIslandView
                var islandIsNew = false
                if let current = self.island {
                    island = current
                } else {
                    island = self.makeIsland(component: component)
                    self.island = island
                    self.addSubview(island)
                    islandIsNew = true
                }
                panel.view.isHidden = true
                island.isHidden = false
                island.setExpanded(self.isExpanded)
                let islandFrame = CGRect(origin: CGPoint(), size: size)
                let animated = !islandIsNew && island.frame.size.height != islandFrame.size.height
                if animated {
                    UIView.animate(withDuration: 0.45, delay: 0.0, usingSpringWithDamping: 0.82, initialSpringVelocity: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
                        island.frame = islandFrame
                    }, completion: nil)
                } else {
                    island.frame = islandFrame
                }
                island.layout(size: size, animated: animated)
                self.syncIsland()
            } else {
                panel.view.isHidden = false
                if let island = self.island {
                    self.island = nil
                    island.removeFromSuperview()
                    self.islandStatusDisposable?.dispose()
                    self.islandStatusDisposable = nil
                }
            }

            return size
        }
    }
    
    public func makeView() -> View {
        return View(frame: CGRect())
    }
    
    public func update(view: View, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
        return view.update(component: self, availableSize: availableSize, state: state, environment: environment, transition: transition)
    }
}
