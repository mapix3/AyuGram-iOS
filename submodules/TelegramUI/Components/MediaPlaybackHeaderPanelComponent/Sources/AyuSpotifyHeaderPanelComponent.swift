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
import TelegramUIPreferences
import AyuSpotify
import SGSimpleSettings
import SGStrings

public var ayuSpotifyHeaderOpenPlayer: ((AccountContext, ViewController) -> Void)?

private struct AyuSpotifyPlaylistItemId: SharedMediaPlaylistItemId {
    let uri: String

    func isEqual(to: SharedMediaPlaylistItemId) -> Bool {
        return (to as? AyuSpotifyPlaylistItemId)?.uri == self.uri
    }
}

private final class AyuSpotifyPlaylistItem: SharedMediaPlaylistItem {
    let uri: String
    let title: String
    let artist: String

    init(uri: String, title: String, artist: String) {
        self.uri = uri
        self.title = title
        self.artist = artist
    }

    var stableId: AnyHashable {
        return self.uri
    }

    var id: SharedMediaPlaylistItemId {
        return AyuSpotifyPlaylistItemId(uri: self.uri)
    }

    var playbackData: SharedMediaPlaybackData? {
        return nil
    }

    var displayData: SharedMediaPlaybackDisplayData? {
        return .music(title: self.title, performer: self.artist, albumArt: nil, long: false, caption: nil)
    }
}

public final class AyuSpotifyHeaderPanelComponent: Component {
    public let context: AccountContext
    public let theme: PresentationTheme
    public let strings: PresentationStrings
    public let data: GlobalControlPanelsContext.SpotifyPlayback
    public let controller: () -> ViewController?
    let islandVersion: Int

    public init(
        context: AccountContext,
        theme: PresentationTheme,
        strings: PresentationStrings,
        data: GlobalControlPanelsContext.SpotifyPlayback,
        controller: @escaping () -> ViewController?
    ) {
        self.context = context
        self.theme = theme
        self.strings = strings
        self.data = data
        self.controller = controller
        self.islandVersion = AyuMusicIslandStore.version
    }

    public static func ==(lhs: AyuSpotifyHeaderPanelComponent, rhs: AyuSpotifyHeaderPanelComponent) -> Bool {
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

    private static func presentationData(theme: PresentationTheme, strings: PresentationStrings) -> PresentationData {
        return PresentationData(
            strings: strings,
            theme: theme,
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
        )
    }

    public final class View: UIView {
        private var panel: MediaNavigationAccessoryPanel?
        private var component: AyuSpotifyHeaderPanelComponent?
        private var isExpanded = false
        private var island: AyuMusicIslandView?
        private var latestSpotifyState: AyuSpotifyPlayerState?
        private var loadedArtworkURI: String?
        private var cachedArtworkImage: UIImage?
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
            if let keyboardObserver = self.keyboardObserver {
                NotificationCenter.default.removeObserver(keyboardObserver)
            }
        }

        public override func didMoveToWindow() {
            super.didMoveToWindow()
            if self.window == nil && self.isExpanded {
                self.setExpanded(false, animated: false)
            } else if self.window != nil, let island = self.island {
                let expectedHeight = self.isExpanded ? AyuMusicIslandView.expandedHeight : AyuMusicIslandView.collapsedHeight
                if abs(island.bounds.height - expectedHeight) > 0.5 || abs(self.bounds.height - expectedHeight) > 0.5 {
                    island.frame = CGRect(origin: CGPoint(), size: CGSize(width: island.bounds.width, height: expectedHeight))
                    island.resetPendingAnimations(size: island.bounds.size)
                    self.component?.controller()?.requestLayout(transition: .immediate)
                }
            }
        }

        private func setExpanded(_ expanded: Bool, animated: Bool) {
            guard self.isExpanded != expanded else {
                return
            }
            if expanded {
                guard self.island != nil else {
                    return
                }
                UIImpactFeedbackGenerator(style: .medium).impactOccurred()
            }
            self.isExpanded = expanded
            self.island?.setExpanded(expanded)
            AyuMusicIslandStore.bump()
            if let controller = self.component?.controller(), self.window != nil {
                controller.requestLayout(transition: animated ? .animated(duration: 0.45, curve: .spring) : .immediate)
            }
        }

        private func handleSpotifyStateUpdate(_ state: AyuSpotifyPlayerState?) {
            self.latestSpotifyState = state
            self.syncIsland()
        }

        private func makeInlineState(component: AyuSpotifyHeaderPanelComponent) -> AyuInlineMusicState {
            let state = self.latestSpotifyState ?? AyuSpotify.shared.state
            let theme = component.theme
            let title = state?.track.name ?? component.data.title
            let subtitle = state?.track.artist ?? component.data.artist
            let duration = Double(max(0, state?.track.durationMs ?? 0)) / 1000.0
            let timestamp = Double(max(0, state?.positionMs ?? 0)) / 1000.0
            let speed = (state?.playbackSpeed ?? 1.0) > 0.0 ? (state?.playbackSpeed ?? 1.0) : 1.0
            return AyuInlineMusicState(
                trackId: state?.track.uri ?? component.data.uri,
                title: title,
                subtitle: subtitle,
                isPlaying: !(state?.isPaused ?? component.data.isPaused),
                duration: duration,
                timestamp: timestamp,
                generationTimestamp: state?.receivedAt ?? 0.0,
                baseRate: speed,
                canSeek: (state?.canSeek ?? true) && duration > 0.0,
                hasPrevious: state?.canSkipPrevious ?? true,
                hasNext: state?.canSkipNext ?? true,
                isDark: theme.overallDarkAppearance,
                primaryTextColor: theme.rootController.navigationBar.primaryTextColor,
                secondaryTextColor: theme.rootController.navigationBar.secondaryTextColor,
                controlColor: theme.chat.inputPanel.panelControlColor,
                glassTintColor: theme.rootController.navigationBar.opaqueBackgroundColor
            )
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
            let uri = self.latestSpotifyState?.track.uri ?? component.data.uri
            if self.loadedArtworkURI == uri {
                if let cached = self.cachedArtworkImage {
                    island.applyArtwork(cached, key: uri, animated: false)
                }
                return
            }
            self.loadedArtworkURI = uri
            self.cachedArtworkImage = nil
            island.applyArtwork(ayuInlineMakeFallbackArtwork(title: "", isVoiceOrVideo: false, isDark: component.theme.overallDarkAppearance), key: uri, animated: true)
            AyuSpotify.shared.fetchArtwork(side: 120.0, completion: { [weak self] image in
                guard let self, self.loadedArtworkURI == uri, let image else {
                    return
                }
                self.cachedArtworkImage = image
                self.island?.applyArtwork(image, key: uri, animated: true)
            })
        }

        private func makeIsland() -> AyuMusicIslandView {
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
            island.onPrevious = {
                AyuSpotify.shared.skipPrevious()
            }
            island.onNext = {
                AyuSpotify.shared.skipNext()
            }
            island.onSeek = { seconds in
                AyuSpotify.shared.seek(positionMs: Int(max(0.0, seconds) * 1000.0))
            }
            island.onHide = { [weak self] in
                guard let self, let component = self.component else {
                    return
                }
                self.setExpanded(false, animated: false)
                GlobalControlPanelsContext.ayuDismissSpotifyPanel(uri: component.data.uri)
            }
            return island
        }

        func update(component: AyuSpotifyHeaderPanelComponent, availableSize: CGSize, state: EmptyComponentState, environment: Environment<Empty>, transition: ComponentTransition) -> CGSize {
            let themeUpdated = self.component?.theme !== component.theme
            self.component = component

            let panel: MediaNavigationAccessoryPanel
            if let current = self.panel {
                panel = current
            } else {
                panel = MediaNavigationAccessoryPanel(context: component.context, presentationData: AyuSpotifyHeaderPanelComponent.presentationData(theme: component.theme, strings: component.strings))
                self.panel = panel
                self.addSubview(panel.view)

                panel.containerNode.headerNode.playbackStatus = AyuSpotify.shared.stateSignal
                |> deliverOnMainQueue
                |> map { [weak self] state -> MediaPlayerStatus in
                    self?.handleSpotifyStateUpdate(state)
                    guard let state else {
                        return MediaPlayerStatus(generationTimestamp: 0.0, duration: 0.0, dimensions: CGSize(), timestamp: 0.0, baseRate: 1.0, seekId: 0, status: .paused, soundEnabled: true)
                    }
                    let speed = state.playbackSpeed > 0.0 ? state.playbackSpeed : 1.0
                    return MediaPlayerStatus(generationTimestamp: state.receivedAt, duration: Double(max(0, state.track.durationMs)) / 1000.0, dimensions: CGSize(), timestamp: Double(max(0, state.positionMs)) / 1000.0, baseRate: speed, seekId: 0, status: state.isPaused ? .paused : .playing, soundEnabled: true)
                }
                panel.containerNode.headerNode.displayScrubber = true
                panel.getController = { [weak self] in
                    return self?.component?.controller()
                }
                panel.presentInGlobalOverlay = { [weak self] c in
                    self?.component?.controller()?.presentInGlobalOverlay(c)
                }
                panel.togglePlayPause = {
                    if let state = AyuSpotify.shared.state, !state.isPaused {
                        AyuSpotify.shared.pause()
                    } else {
                        AyuSpotify.shared.resume()
                    }
                }
                panel.playPrevious = {
                    AyuSpotify.shared.skipPrevious()
                }
                panel.playNext = {
                    AyuSpotify.shared.skipNext()
                }
                panel.close = { [weak self] in
                    guard let self, let component = self.component else {
                        return
                    }
                    AyuSpotify.shared.pause()
                    GlobalControlPanelsContext.ayuDismissSpotifyPanel(uri: component.data.uri)
                }
                panel.tapAction = { [weak self] in
                    guard let self, let component = self.component, let controller = component.controller() else {
                        return
                    }
                    self.window?.endEditing(true)
                    if AyuGramSettings.shared.extra.legacyPlayer {
                        let uri = component.data.uri
                        let target = uri.isEmpty ? "spotify:" : uri
                        component.context.sharedContext.applicationBindings.openUrl(target)
                        return
                    }
                    ayuSpotifyHeaderOpenPlayer?(component.context, controller)
                }
            }

            let useIsland = AyuGramSettings.shared.extra.musicIsland
            if !useIsland && self.isExpanded {
                self.isExpanded = false
                self.island?.setExpanded(false)
            }
            let size = CGSize(width: availableSize.width, height: useIsland && self.isExpanded ? AyuMusicIslandView.expandedHeight : AyuMusicIslandView.collapsedHeight)
            let panelFrame = CGRect(origin: CGPoint(), size: CGSize(width: availableSize.width, height: 40.0))
            transition.setFrame(view: panel.view, frame: panelFrame)
            panel.updateLayout(size: panelFrame.size, leftInset: 0.0, rightInset: 0.0, transition: transition.containedViewLayoutTransition)
            panel.containerNode.headerNode.playbackItems = (AyuSpotifyPlaylistItem(uri: component.data.uri, title: component.data.title, artist: component.data.artist), nil, nil)

            if themeUpdated {
                panel.containerNode.updatePresentationData(AyuSpotifyHeaderPanelComponent.presentationData(theme: component.theme, strings: component.strings))
            }

            if useIsland {
                let island: AyuMusicIslandView
                var islandIsNew = false
                if let current = self.island {
                    island = current
                } else {
                    island = self.makeIsland()
                    self.island = island
                    self.addSubview(island)
                    islandIsNew = true
                }
                panel.view.isHidden = true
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
