import Foundation
import UIKit
import Display
import AsyncDisplayKit
import ComponentFlow
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import ItemListUI
import AccountContext
import WallpaperBackgroundNode
import WallpaperResources
import WallpaperGalleryScreen
import SliderComponent
import ButtonComponent
import SGStrings

final class PlainWallpaperBlockNode: ASDisplayNode {
    enum ButtonState: Equatable {
        case unavailable
        case alreadySet
        case loading
        case ready
        case setting
    }

    struct Arguments {
        var presentationData: PresentationData
        var wallpaper: TelegramWallpaper
        var shade: Int32
        var buttonState: ButtonState
        var params: ListViewItemLayoutParams
    }

    private let context: AccountContext
    private let plainPreview: PlainChatPreview

    private let headerNode = ItemListSectionHeaderItemNode()
    private let previewNode = ASDisplayNode()
    private let wallpaperNode: WallpaperBackgroundNode
    private var thumbnailNode: TransformImageNode?
    private var thumbnailWallpaper: TelegramWallpaper?
    private let messagesContainerNode = ASDisplayNode()
    private var messageNodes: [ListViewItemNode] = []

    private let sliderCardNode = ASDisplayNode()
    private let sliderTitleNode = ImmediateTextNode()
    private let sliderValueNode = ImmediateTextNode()
    private let slider = ComponentView<Empty>()
    private weak var nativeSlider: UISlider?

    private let button = ComponentView<Empty>()
    private let footerNode = ItemListTextItemNode()

    private var arguments: Arguments?
    private var shade: Int32 = 0
    private var sliderPosition: CGFloat = 0.0
    private var committedShade: Int32?
    private var isTracking: Bool = false

    var shadeCommitted: ((Int32) -> Void)?
    var trackingUpdated: ((Bool) -> Void)?
    var setPressed: (() -> Void)?

    var previewFrame: CGRect {
        return self.previewNode.frame
    }

    init(context: AccountContext, plainPreview: PlainChatPreview) {
        self.context = context
        self.plainPreview = plainPreview
        self.wallpaperNode = createWallpaperBackgroundNode(context: context, forChatDisplay: false)

        super.init()

        let cornerRadius: CGFloat = AyuLegacyUI.isEnabled ? 11.0 : 26.0

        self.previewNode.clipsToBounds = true
        self.previewNode.cornerRadius = cornerRadius
        self.previewNode.isUserInteractionEnabled = false
        self.previewNode.accessibilityElementsHidden = true
        self.messagesContainerNode.subnodeTransform = CATransform3DMakeRotation(CGFloat.pi, 0.0, 0.0, 1.0)

        self.sliderCardNode.clipsToBounds = true
        self.sliderCardNode.cornerRadius = cornerRadius

        self.sliderTitleNode.maximumNumberOfLines = 0
        self.sliderTitleNode.displaysAsynchronously = false
        self.sliderTitleNode.isUserInteractionEnabled = false
        self.sliderTitleNode.isAccessibilityElement = false
        self.sliderValueNode.displaysAsynchronously = false
        self.sliderValueNode.isUserInteractionEnabled = false
        self.sliderValueNode.isAccessibilityElement = false

        self.addSubnode(self.headerNode)
        self.addSubnode(self.previewNode)
        self.previewNode.addSubnode(self.wallpaperNode)
        self.previewNode.addSubnode(self.messagesContainerNode)
        self.addSubnode(self.sliderCardNode)
        self.sliderCardNode.addSubnode(self.sliderTitleNode)
        self.sliderCardNode.addSubnode(self.sliderValueNode)
        self.addSubnode(self.footerNode)
    }

    func update(_ arguments: Arguments, transition: ContainedViewLayoutTransition) -> CGFloat {
        self.arguments = arguments
        if !self.isTracking {
            self.shade = arguments.shade
            self.sliderPosition = CGFloat(arguments.shade)
            self.committedShade = arguments.shade
        }

        let presentationData = arguments.presentationData
        let params = arguments.params
        let languageCode = presentationData.strings.baseLanguageCode
        let listPresentationData = ItemListPresentationData(presentationData)
        let cardWidth = max(1.0, params.width - params.leftInset - params.rightInset)

        var contentHeight: CGFloat = 15.0

        let headerItem = ItemListSectionHeaderItem(presentationData: listPresentationData, text: i18n("Ayu.PlainWallpaper.Header", languageCode).uppercased(), multiline: true, sectionId: 0)
        let (headerLayout, headerApply) = self.headerNode.asyncLayout()(headerItem, params, ItemListNeighbors(top: .none, bottom: .none))
        headerApply()
        transition.updateFrame(node: self.headerNode, frame: CGRect(origin: CGPoint(x: 0.0, y: contentHeight), size: headerLayout.contentSize))
        contentHeight += headerLayout.contentSize.height

        let previewSize = CGSize(width: cardWidth, height: self.updateMessages(width: cardWidth))
        self.updateWallpaper(size: previewSize)
        transition.updateFrame(node: self.previewNode, frame: CGRect(origin: CGPoint(x: params.leftInset, y: contentHeight), size: previewSize))
        contentHeight += previewSize.height + 12.0

        let sliderCardHeight = self.updateSlider()
        self.sliderCardNode.backgroundColor = presentationData.theme.list.itemBlocksBackgroundColor
        transition.updateFrame(node: self.sliderCardNode, frame: CGRect(origin: CGPoint(x: params.leftInset, y: contentHeight), size: CGSize(width: cardWidth, height: sliderCardHeight)))
        contentHeight += sliderCardHeight + 12.0

        let buttonSize = self.updateButton(width: cardWidth)
        if let buttonView = self.button.view {
            if buttonView.superview == nil {
                self.view.addSubview(buttonView)
            }
            transition.updateFrame(view: buttonView, frame: CGRect(origin: CGPoint(x: params.leftInset, y: contentHeight), size: buttonSize))
        }
        contentHeight += buttonSize.height + 1.0

        let footerItem = ItemListTextItem(presentationData: listPresentationData, text: .plain(i18n("Ayu.PlainWallpaper.Footer", languageCode)), sectionId: 0)
        let (footerLayout, footerApply) = self.footerNode.asyncLayout()(footerItem, params, ItemListNeighbors(top: .none, bottom: .none))
        footerApply()
        transition.updateFrame(node: self.footerNode, frame: CGRect(origin: CGPoint(x: 0.0, y: contentHeight), size: footerLayout.contentSize))
        contentHeight += footerLayout.contentSize.height

        return contentHeight
    }

    private func previewItems(presentationData: PresentationData, wallpaper: TelegramWallpaper) -> [ListViewItem] {
        let strings = presentationData.strings
        let chatPeerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(1))
        let repliedPeerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(2))
        let ownPeerId = self.context.account.peerId

        func user(_ id: EnginePeer.Id, _ name: String, _ color: PeerNameColor) -> TelegramUser {
            return TelegramUser(id: id, accessHash: nil, firstName: name, lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: .preset(color), backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
        }

        var peers = EngineSimpleDictionary<EnginePeer.Id, EngineRawPeer>()
        peers[chatPeerId] = user(chatPeerId, strings.Appearance_ThemePreview_ChatList_1_Name, .green)
        peers[repliedPeerId] = user(repliedPeerId, strings.Appearance_PreviewReplyAuthor, .red)
        peers[ownPeerId] = user(ownPeerId, strings.Appearance_ThemePreview_Chat_2_ReplyName, .blue)

        let repliedMessageId = EngineMessage.Id(peerId: chatPeerId, namespace: 0, id: 1)
        var repliedMessages = EngineSimpleDictionary<EngineMessage.Id, EngineRawMessage>()
        repliedMessages[repliedMessageId] = EngineRawMessage(stableId: 1, stableVersion: 0, id: repliedMessageId, globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66000, flags: [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[repliedPeerId], text: strings.Appearance_PreviewReplyText, attributes: [], media: [], peers: peers, associatedMessages: EngineSimpleDictionary(), associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])

        let incoming = EngineRawMessage(stableId: 2, stableVersion: 0, id: EngineMessage.Id(peerId: chatPeerId, namespace: 0, id: 2), globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66001, flags: [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[chatPeerId], text: strings.Appearance_PreviewIncomingText, attributes: [ReplyMessageAttribute(messageId: repliedMessageId, threadMessageId: nil, quote: nil, isQuote: false, innerSubject: nil)], media: [], peers: peers, associatedMessages: repliedMessages, associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
        let outgoing = EngineRawMessage(stableId: 3, stableVersion: 0, id: EngineMessage.Id(peerId: chatPeerId, namespace: 0, id: 3), globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66002, flags: [], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[ownPeerId], text: strings.Appearance_PreviewOutgoingText, attributes: [], media: [], peers: peers, associatedMessages: EngineSimpleDictionary(), associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])

        return [outgoing, incoming].map { message in
            return self.context.sharedContext.makeChatMessagePreviewItem(context: self.context, messages: [EngineMessage(message)], theme: presentationData.theme, strings: strings, wallpaper: wallpaper, fontSize: presentationData.chatFontSize, chatBubbleCorners: presentationData.chatBubbleCorners, dateTimeFormat: presentationData.dateTimeFormat, nameOrder: presentationData.nameDisplayOrder, forcedResourceStatus: nil, tapMessage: nil, clickThroughMessage: nil, backgroundNode: self.wallpaperNode, availableReactions: nil, accountPeer: nil, isCentered: false, isPreview: true, isStandalone: false, rank: nil, rankRole: nil, isGiftMessageComposerPreview: false, activateGiftMessageInput: nil)
        }
    }

    private func previewPresentationData(_ arguments: Arguments) -> PresentationData {
        return self.plainPreview.presentationData(arguments.presentationData, wallpaper: arguments.wallpaper, night: arguments.presentationData.autoNightModeTriggered, shade: self.shade)
    }

    @discardableResult
    private func updateMessages(width: CGFloat) -> CGFloat {
        guard let arguments = self.arguments else {
            return 0.0
        }
        let presentationData = self.previewPresentationData(arguments)
        if !self.isTracking {
            self.wallpaperNode.update(wallpaper: arguments.wallpaper, animated: false)
            self.wallpaperNode.updateBubbleTheme(bubbleTheme: presentationData.theme, bubbleCorners: presentationData.chatBubbleCorners)
        }

        let items = self.previewItems(presentationData: presentationData, wallpaper: arguments.wallpaper)
        let params = ListViewItemLayoutParams(width: width, leftInset: 0.0, rightInset: 0.0, availableHeight: arguments.params.availableHeight)

        func neighbors(_ index: Int) -> ListViewItemNeighbors {
            return ListViewItemNeighbors(previous: index == 0 ? nil : items[index - 1].neighborDescriptor, next: index == items.count - 1 ? nil : items[index + 1].neighborDescriptor)
        }

        if self.messageNodes.count == items.count {
            for index in 0 ..< items.count {
                let itemNode = self.messageNodes[index]
                items[index].updateNode(async: { $0() }, node: {
                    return itemNode
                }, params: params, neighbors: neighbors(index), animation: .None, completion: { layout, apply in
                    itemNode.contentSize = layout.contentSize
                    itemNode.insets = layout.insets
                    itemNode.frame = CGRect(origin: itemNode.frame.origin, size: layout.size)
                    itemNode.isUserInteractionEnabled = false
                    apply(ListViewItemApply())
                })
            }
        } else {
            for index in 0 ..< items.count {
                var createdNode: ListViewItemNode?
                items[index].nodeConfiguredForParams(async: { $0() }, params: params, synchronousLoads: false, neighbors: neighbors(index), completion: { node, apply in
                    createdNode = node
                    apply().1(ListViewItemApply())
                })
                if let createdNode {
                    createdNode.isUserInteractionEnabled = false
                    self.messageNodes.append(createdNode)
                    self.messagesContainerNode.addSubnode(createdNode)
                }
            }
        }

        let verticalInset: CGFloat = 8.0
        var contentHeight = verticalInset * 2.0
        for itemNode in self.messageNodes {
            contentHeight += itemNode.frame.height
        }
        let size = CGSize(width: width, height: contentHeight)
        self.messagesContainerNode.frame = CGRect(origin: CGPoint(), size: size)
        var originY = verticalInset
        for itemNode in self.messageNodes {
            itemNode.updateFrame(CGRect(origin: CGPoint(x: 0.0, y: originY), size: itemNode.frame.size), within: size)
            originY += itemNode.frame.height
        }
        return contentHeight
    }

    private func updateWallpaper(size: CGSize) {
        guard let arguments = self.arguments else {
            return
        }
        self.wallpaperNode.frame = CGRect(origin: CGPoint(), size: size)
        self.wallpaperNode.updateLayout(size: size, displayMode: .aspectFill, transition: .immediate)

        guard arguments.buttonState == .loading, case let .file(file) = arguments.wallpaper, !arguments.wallpaper.isPattern, !file.file.previewRepresentations.isEmpty else {
            self.thumbnailWallpaper = nil
            if let thumbnailNode = self.thumbnailNode {
                self.thumbnailNode = nil
                if arguments.buttonState == .loading {
                    thumbnailNode.removeFromSupernode()
                } else {
                    thumbnailNode.layer.animateAlpha(from: 1.0, to: 0.0, duration: 0.25, delay: 0.2, removeOnCompletion: false, completion: { [weak thumbnailNode] _ in
                        thumbnailNode?.removeFromSupernode()
                    })
                }
            }
            return
        }

        let thumbnailNode: TransformImageNode
        if let current = self.thumbnailNode {
            thumbnailNode = current
        } else {
            thumbnailNode = TransformImageNode()
            self.thumbnailNode = thumbnailNode
            self.previewNode.insertSubnode(thumbnailNode, aboveSubnode: self.wallpaperNode)
        }
        if self.thumbnailWallpaper != arguments.wallpaper {
            self.thumbnailWallpaper = arguments.wallpaper
            let representations = file.file.previewRepresentations.map { representation in
                return ImageRepresentationWithReference(representation: representation, reference: .wallpaper(wallpaper: .slug(file.slug), resource: representation.resource))
            }
            thumbnailNode.setSignal(wallpaperImage(account: self.context.account, accountManager: self.context.sharedContext.accountManager, fileReference: .standalone(media: file.file), representations: representations, thumbnail: true, autoFetchFullSize: true, blurred: file.settings.blur, synchronousLoad: true), attemptSynchronously: true)
        }
        thumbnailNode.frame = CGRect(origin: CGPoint(), size: size)
        let dimensions = file.file.dimensions ?? PixelDimensions(width: 1000, height: 2000)
        thumbnailNode.asyncLayout()(TransformImageArguments(corners: ImageCorners(), imageSize: dimensions.cgSize.aspectFilled(size), boundingSize: size, intrinsicInsets: UIEdgeInsets()))()
    }

    private func updateSlider() -> CGFloat {
        guard let arguments = self.arguments else {
            return 0.0
        }
        let presentationData = arguments.presentationData
        let theme = presentationData.theme
        let width = max(1.0, arguments.params.width - arguments.params.leftInset - arguments.params.rightInset)
        let sideInset: CGFloat = 16.0
        let innerWidth = max(1.0, width - sideInset * 2.0)
        let fontSize = floor(presentationData.listsFontSize.itemListBaseFontSize)
        let valueFont = Font.with(size: fontSize, traits: .monospacedNumbers)
        let title = i18n(theme.overallDarkAppearance ? "Ayu.PlainWallpaper.Darken" : "Ayu.PlainWallpaper.Lighten", presentationData.strings.baseLanguageCode)
        let valueText = "\(self.shade)%"

        self.sliderValueNode.attributedText = NSAttributedString(string: "100%", font: valueFont, textColor: theme.list.itemSecondaryTextColor)
        let maxValueSize = self.sliderValueNode.updateLayout(CGSize(width: innerWidth, height: .greatestFiniteMagnitude))
        self.sliderValueNode.attributedText = NSAttributedString(string: valueText, font: valueFont, textColor: theme.list.itemSecondaryTextColor)
        let valueSize = self.sliderValueNode.updateLayout(CGSize(width: innerWidth, height: .greatestFiniteMagnitude))

        self.sliderTitleNode.attributedText = NSAttributedString(string: title, font: Font.regular(fontSize), textColor: theme.list.itemPrimaryTextColor)
        let titleSize = self.sliderTitleNode.updateLayout(CGSize(width: max(1.0, innerWidth - maxValueSize.width - 12.0), height: .greatestFiniteMagnitude))

        self.sliderTitleNode.frame = CGRect(origin: CGPoint(x: sideInset, y: 12.0), size: titleSize)
        self.sliderValueNode.frame = CGRect(origin: CGPoint(x: width - sideInset - valueSize.width, y: 12.0), size: valueSize)

        let sliderSize = self.slider.update(
            transition: .immediate,
            component: AnyComponent(SliderComponent(
                content: .continuous(.init(
                    value: self.sliderPosition,
                    range: 0.0 ... 100.0,
                    valueUpdated: { [weak self] value in
                        self?.sliderMoved(to: value)
                    }
                )),
                useNative: true,
                trackBackgroundColor: theme.list.itemSwitchColors.frameColor,
                trackForegroundColor: theme.list.itemAccentColor,
                isTrackingUpdated: { [weak self] isTracking in
                    self?.updateTracking(isTracking)
                },
                accessibilityLabel: title,
                accessibilityValue: valueText
            )),
            environment: {},
            containerSize: CGSize(width: innerWidth, height: 44.0)
        )
        let sliderFrame = CGRect(origin: CGPoint(x: sideInset, y: 12.0 + max(titleSize.height, valueSize.height) + 2.0), size: sliderSize)
        if let sliderView = self.slider.view {
            if sliderView.superview == nil {
                self.sliderCardNode.view.addSubview(sliderView)
            }
            sliderView.frame = sliderFrame
            if self.nativeSlider == nil, let nativeSlider = sliderView.subviews.first(where: { $0 is UISlider }) as? UISlider {
                self.nativeSlider = nativeSlider
                nativeSlider.addTarget(self, action: #selector(self.nativeSliderTouchDown), for: .touchDown)
                nativeSlider.addTarget(self, action: #selector(self.nativeSliderTouchUp), for: [.touchUpInside, .touchUpOutside, .touchCancel])
            }
        }
        return sliderFrame.maxY + 6.0
    }

    private func sliderMoved(to value: CGFloat) {
        let shade = Int32(max(0.0, min(100.0, value.rounded())))
        self.sliderPosition = value
        if self.shade != shade {
            self.shade = shade
            let _ = self.updateSlider()
            self.updateMessages(width: self.previewNode.bounds.width)
        }
        if !self.isTracking {
            self.commitShade()
        }
    }

    private func updateTracking(_ isTracking: Bool) {
        guard self.isTracking != isTracking else {
            return
        }
        self.isTracking = isTracking
        self.trackingUpdated?(isTracking)
        if !isTracking {
            self.commitShade()
        }
    }

    private func commitShade() {
        self.sliderPosition = CGFloat(self.shade)
        let _ = self.updateSlider()
        if self.committedShade != self.shade {
            self.committedShade = self.shade
            self.shadeCommitted?(self.shade)
        }
    }

    @objc private func nativeSliderTouchDown() {
        self.updateTracking(true)
    }

    @objc private func nativeSliderTouchUp() {
        self.updateTracking(false)
    }

    private func updateButton(width: CGFloat) -> CGSize {
        guard let arguments = self.arguments else {
            return CGSize()
        }
        let theme = arguments.presentationData.theme
        let isActive: Bool
        let titleKey: String
        switch arguments.buttonState {
        case .ready, .setting:
            isActive = true
            titleKey = "Ayu.PlainWallpaper.Set"
        case .unavailable:
            isActive = false
            titleKey = "Ayu.PlainWallpaper.Set"
        case .alreadySet:
            isActive = false
            titleKey = "Ayu.PlainWallpaper.AlreadySet"
        case .loading:
            isActive = false
            titleKey = "Ayu.PlainWallpaper.Loading"
        }
        let backgroundColor = isActive ? theme.list.itemCheckColors.fillColor : theme.list.itemPrimaryTextColor.withMultipliedAlpha(0.08)
        let textColor = isActive ? theme.list.itemCheckColors.foregroundColor : theme.list.itemSecondaryTextColor
        return self.button.update(
            transition: .immediate,
            component: AnyComponent(ButtonComponent(
                background: ButtonComponent.Background(
                    style: .glass,
                    color: backgroundColor,
                    foreground: textColor,
                    pressedColor: backgroundColor.withMultipliedAlpha(0.9)
                ),
                content: AnyComponentWithIdentity(id: AnyHashable(titleKey), component: AnyComponent(ButtonTextContentComponent(
                    text: i18n(titleKey, arguments.presentationData.strings.baseLanguageCode),
                    badge: 0,
                    textColor: textColor,
                    badgeBackground: textColor,
                    badgeForeground: backgroundColor
                ))),
                isEnabled: isActive,
                tintWhenDisabled: false,
                displaysProgress: arguments.buttonState == .setting,
                action: { [weak self] in
                    self?.setPressed?()
                }
            )),
            environment: {},
            containerSize: CGSize(width: width, height: 50.0)
        )
    }
}
