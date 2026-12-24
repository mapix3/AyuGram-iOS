import Foundation
import UIKit
import Display
import AsyncDisplayKit
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramUIPreferences
import ItemListUI
import AccountContext
import WallpaperBackgroundNode
import SGStrings

extension PresentationChatMessageStyle {
    static let ayuOrder: [PresentationChatMessageStyle] = [.automatic, .plain, .bubbles]

    var ayuTitleKey: String {
        switch self {
        case .automatic:
            return "Ayu.MessageStyle.Auto"
        case .plain:
            return "Ayu.MessageStyle.Plain"
        case .bubbles:
            return "Ayu.MessageStyle.Bubbles"
        }
    }

    var ayuInfoKey: String {
        switch self {
        case .automatic:
            return "Ayu.MessageStyle.AutoInfo"
        case .plain:
            return "Ayu.MessageStyle.PlainInfo"
        case .bubbles:
            return "Ayu.MessageStyle.BubblesInfo"
        }
    }
}

final class AyuGramMessageStyleItem: ListViewItem, ItemListTitledItem {
    let context: AccountContext
    let data: ItemListPresentationData
    let look: PresentationData
    let title: String
    let sectionId: ItemListSectionId
    let selected: (PresentationChatMessageStyle) -> Void

    var focusTitle: String {
        return self.title
    }

    init(context: AccountContext, data: ItemListPresentationData, look: PresentationData, title: String, sectionId: ItemListSectionId, selected: @escaping (PresentationChatMessageStyle) -> Void) {
        self.context = context
        self.data = data
        self.look = look
        self.title = title
        self.sectionId = sectionId
        self.selected = selected
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramMessageStyleNode()
            let layout = node.update(self, params: params, neighbors: neighbors, transition: .immediate)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramMessageStyleNode else {
                return
            }
            completion(node.update(self, params: params, neighbors: neighbors, transition: animation.transition), { _ in })
        }
    }
}

private final class AyuGramMessageStyleNode: ListViewItemNode, ItemListItemNode {
    private let sampleNode = AyuGramMessageStyleSampleNode()
    private let picker = UIView()
    private let cards: [AyuGramMessageStyleCard]
    private var item: AyuGramMessageStyleItem?

    var tag: ItemListItemTag? {
        return nil
    }

    init() {
        self.cards = PresentationChatMessageStyle.ayuOrder.map { AyuGramMessageStyleCard(style: $0) }
        super.init(layerBacked: false)
        self.addSubnode(self.sampleNode)
        self.picker.layer.cornerCurve = .continuous
        self.view.addSubview(self.picker)
        for card in self.cards {
            card.addTarget(self, action: #selector(self.cardPressed(_:)), for: .touchUpInside)
            self.picker.addSubview(card)
        }
    }

    func displayHighlight() {
        guard let list = self.item?.data.theme.list else {
            return
        }
        self.picker.backgroundColor = list.itemHighlightedBackgroundColor
        UIView.animate(withDuration: 0.3, delay: 1.2, options: [.allowUserInteraction], animations: { [weak self] in
            self?.picker.backgroundColor = list.itemBlocksBackgroundColor
        })
    }

    @objc private func cardPressed(_ card: UIControl) {
        guard let card = card as? AyuGramMessageStyleCard, let item = self.item, AyuGramMessageStyle.current(item.look) != card.style else {
            return
        }
        item.selected(card.style)
    }

    func update(_ item: AyuGramMessageStyleItem, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, transition: ContainedViewLayoutTransition) -> ListViewItemNodeLayout {
        let previous = self.item
        self.item = item
        let theme = item.data.theme
        let locale = item.data.strings.baseLanguageCode
        let selectedStyle = AyuGramMessageStyle.current(item.look)
        let isAnimated = previous != nil && transition.isAnimated
        let transition: ContainedViewLayoutTransition = previous == nil ? .immediate : transition
        let width = max(1.0, params.width - params.leftInset - params.rightInset)
        let cornerRadius: CGFloat = itemListHasRoundedBlockLayout(params) ? (AyuLegacyUI.isEnabled ? 11.0 : 26.0) : 0.0

        let sampleHeight = self.sampleNode.update(context: item.context, look: item.look, width: width, availableHeight: params.availableHeight, label: i18n("Ayu.MessageStyle.Sample", locale), transition: transition)
        self.sampleNode.cornerRadius = cornerRadius
        transition.updateFrame(node: self.sampleNode, frame: CGRect(x: params.leftInset, y: 0.0, width: width, height: sampleHeight))

        self.picker.layer.cornerRadius = cornerRadius
        self.picker.backgroundColor = theme.list.itemBlocksBackgroundColor

        let sideInset: CGFloat = 4.0
        let columnWidth = floor((width - sideInset * 2.0) / CGFloat(self.cards.count))
        let titles = self.cards.map { i18n($0.style.ayuTitleKey, locale) }
        let baseFontSize = max(14.0, min(20.0, floor(item.data.fontSize.itemListBaseFontSize * 14.0 / 17.0)))
        let baseFont = ayuUIFont(baseFontSize, .medium)
        let widestTitle = titles.map { ceil(($0 as NSString).size(withAttributes: [.font: baseFont]).width) }.max() ?? 0.0
        let availableTitleWidth = max(1.0, columnWidth - AyuGramMessageStyleCard.titleInset * 2.0 - 4.0)
        let font = widestTitle > availableTitleWidth ? ayuUIFont(max(9.0, floor(baseFontSize * availableTitleWidth / widestTitle * 2.0) / 2.0), .medium) : baseFont

        var cardHeight: CGFloat = 0.0
        for card in self.cards {
            cardHeight = max(cardHeight, card.height(width: columnWidth, font: font))
        }
        let pickerTop = sampleHeight + 12.0
        let pickerHeight = 9.0 + cardHeight + 6.0
        transition.updateFrame(view: self.picker, frame: CGRect(x: params.leftInset, y: pickerTop, width: width, height: pickerHeight))
        for (index, card) in self.cards.enumerated() {
            card.bounds = CGRect(x: 0.0, y: 0.0, width: columnWidth, height: cardHeight)
            card.center = CGPoint(x: sideInset + columnWidth * (CGFloat(index) + 0.5), y: 9.0 + cardHeight * 0.5)
            card.update(title: titles[index], font: font, theme: theme, isSelected: card.style == selectedStyle, animated: isAnimated)
        }

        let adjacent = itemListNeighbors(item: item, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self))
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: pickerTop + pickerHeight), insets: itemListNeighborsGroupedInsets(adjacent, params))
    }
}

private final class AyuGramMessageStyleSampleNode: ASDisplayNode {
    private static let backgroundOutset: CGFloat = 100.0
    private let backdrop = AyuGramBackdropView(scope: .conversation)
    private let containerNode = ASDisplayNode()
    private var backgroundNode: WallpaperBackgroundNode?
    private var messageNodes: [ListViewItemNode] = []
    private var applied: (look: PresentationData, width: CGFloat, height: CGFloat)?
    private weak var fadingView: UIView?

    override init() {
        super.init()
        self.clipsToBounds = true
        self.isUserInteractionEnabled = false
        self.isAccessibilityElement = true
        self.accessibilityTraits = .image
        self.containerNode.subnodeTransform = CATransform3DMakeRotation(CGFloat.pi, 0.0, 0.0, 1.0)
        self.view.addSubview(self.backdrop)
        self.addSubnode(self.containerNode)
        self.layer.cornerCurve = .continuous
        self.backdrop.visibilityChanged = { [weak self] visible in
            self?.backgroundNode?.alpha = visible ? 0.0 : 1.0
        }
    }

    func update(context: AccountContext, look: PresentationData, width: CGFloat, availableHeight: CGFloat, label: String, transition: ContainedViewLayoutTransition) -> CGFloat {
        self.accessibilityLabel = label
        if let applied = self.applied, applied.look == look, applied.width == width {
            return applied.height
        }
        let previousView = self.applied?.width == width && self.view.window != nil ? self.view.snapshotView(afterScreenUpdates: false) : nil

        let backgroundNode: WallpaperBackgroundNode
        if let current = self.backgroundNode {
            backgroundNode = current
        } else {
            backgroundNode = createWallpaperBackgroundNode(context: context, forChatDisplay: false)
            self.backgroundNode = backgroundNode
            self.insertSubnode(backgroundNode, at: 0)
        }
        backgroundNode.update(wallpaper: look.chatWallpaper, animated: false)
        backgroundNode.updateBubbleTheme(bubbleTheme: look.theme, bubbleCorners: look.chatBubbleCorners)

        self.updateMessages(context: context, look: look, width: width, availableHeight: availableHeight, backgroundNode: backgroundNode)
        var height: CGFloat = 8.0
        for node in self.messageNodes {
            height += node.frame.size.height
        }
        let size = CGSize(width: width, height: height)
        self.containerNode.frame = CGRect(origin: CGPoint(), size: size)
        var topOffset: CGFloat = 4.0
        for node in self.messageNodes {
            if node.supernode == nil {
                self.containerNode.addSubnode(node)
            }
            node.updateFrame(CGRect(origin: CGPoint(x: 0.0, y: topOffset), size: node.frame.size), within: size)
            topOffset += node.frame.size.height
        }

        let backgroundFrame = CGRect(origin: CGPoint(), size: size).insetBy(dx: 0.0, dy: -AyuGramMessageStyleSampleNode.backgroundOutset)
        backgroundNode.frame = backgroundFrame
        backgroundNode.updateLayout(size: backgroundFrame.size, displayMode: .aspectFill, transition: .immediate)
        self.backdrop.frame = backgroundFrame
        self.backdrop.overlayColor = look.theme.chatList.backgroundColor
        self.backdrop.reload()
        backgroundNode.alpha = self.backdrop.isHidden ? 1.0 : 0.0
        self.applied = (look, width, height)

        self.fadingView?.removeFromSuperview()
        if let previousView {
            self.containerNode.recursivelyEnsureDisplaySynchronously(true)
            self.view.addSubview(previousView)
            self.fadingView = previousView
            UIView.animate(withDuration: 0.3, delay: 0.0, options: [.curveEaseInOut], animations: {
                previousView.alpha = 0.0
            }, completion: { [weak previousView] _ in
                previousView?.removeFromSuperview()
            })
        }
        return height
    }

    private func messageItem(context: AccountContext, look: PresentationData, outgoing: Bool, text: String, reply: (author: String, text: String)?, backgroundNode: WallpaperBackgroundNode) -> ListViewItem {
        func user(_ id: EnginePeer.Id, name: String, color: PeerColor?) -> TelegramUser {
            return TelegramUser(id: id, accessHash: nil, firstName: name, lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: color, backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
        }
        let peerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(1))
        let ownPeerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(2))
        let replyMessageId = EngineMessage.Id(peerId: peerId, namespace: 0, id: 3)
        var peers = EngineSimpleDictionary<EnginePeer.Id, EngineRawPeer>()
        var messages = EngineSimpleDictionary<EngineMessage.Id, EngineRawMessage>()
        var attributes: [EngineMessage.Attribute] = []
        if let reply {
            peers[peerId] = user(peerId, name: reply.author, color: .preset(.blue))
            messages[replyMessageId] = EngineRawMessage(stableId: 3, stableVersion: 0, id: replyMessageId, globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66000, flags: [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[peerId], text: reply.text, attributes: [], media: [], peers: peers, associatedMessages: EngineSimpleDictionary(), associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
            attributes.append(ReplyMessageAttribute(messageId: replyMessageId, threadMessageId: nil, quote: nil, isQuote: false, innerSubject: nil))
        }
        let message = EngineRawMessage(stableId: 1, stableVersion: 0, id: EngineMessage.Id(peerId: outgoing ? ownPeerId : peerId, namespace: 0, id: 1), globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66000, flags: outgoing ? [] : [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: outgoing ? user(ownPeerId, name: "", color: nil) : nil, text: text, attributes: attributes, media: [], peers: peers, associatedMessages: messages, associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
        return context.sharedContext.makeChatMessagePreviewItem(context: context, messages: [EngineMessage(message)], theme: look.theme, strings: look.strings, wallpaper: look.chatWallpaper, fontSize: look.chatFontSize, chatBubbleCorners: look.chatBubbleCorners, dateTimeFormat: look.dateTimeFormat, nameOrder: look.nameDisplayOrder, forcedResourceStatus: nil, tapMessage: nil, clickThroughMessage: nil, backgroundNode: backgroundNode, availableReactions: nil, accountPeer: nil, isCentered: false, isPreview: true, isStandalone: false, rank: nil, rankRole: nil, isGiftMessageComposerPreview: false, activateGiftMessageInput: nil)
    }

    private func updateMessages(context: AccountContext, look: PresentationData, width: CGFloat, availableHeight: CGFloat, backgroundNode: WallpaperBackgroundNode) {
        let strings = look.strings
        let items = [
            self.messageItem(context: context, look: look, outgoing: true, text: strings.Appearance_PreviewOutgoingText, reply: nil, backgroundNode: backgroundNode),
            self.messageItem(context: context, look: look, outgoing: false, text: strings.Appearance_PreviewIncomingText, reply: (strings.Appearance_PreviewReplyAuthor, strings.Appearance_PreviewReplyText), backgroundNode: backgroundNode)
        ]
        let params = ListViewItemLayoutParams(width: width, leftInset: 0.0, rightInset: 0.0, availableHeight: availableHeight)
        let neighbors = items.indices.map { index in
            return ListViewItemNeighbors(previous: index == 0 ? nil : items[index - 1].neighborDescriptor, next: index == items.count - 1 ? nil : items[index + 1].neighborDescriptor)
        }
        if self.messageNodes.count == items.count {
            for (index, item) in items.enumerated() {
                let node = self.messageNodes[index]
                item.updateNode(async: { $0() }, node: { node }, params: params, neighbors: neighbors[index], animation: .None, completion: { layout, apply in
                    node.contentSize = layout.contentSize
                    node.insets = layout.insets
                    node.frame = CGRect(origin: node.frame.origin, size: layout.size)
                    node.isUserInteractionEnabled = false
                    apply(ListViewItemApply())
                })
            }
        } else {
            for node in self.messageNodes {
                node.removeFromSupernode()
            }
            self.messageNodes.removeAll()
            for (index, item) in items.enumerated() {
                item.nodeConfiguredForParams(async: { $0() }, params: params, synchronousLoads: true, neighbors: neighbors[index], completion: { node, apply in
                    node.isUserInteractionEnabled = false
                    self.messageNodes.append(node)
                    apply().1(ListViewItemApply())
                })
            }
        }
    }
}

private struct AyuGramMessageStyleColors: Equatable {
    let deep: UIColor
    let soft: UIColor
    let paper: UIColor
    let ink: UIColor

    init(theme: PresentationTheme, isSelected: Bool) {
        let base = theme.list.itemBlocksBackgroundColor.withAlphaComponent(1.0)
        let color = isSelected ? theme.list.itemCheckColors.fillColor : theme.list.itemSecondaryTextColor
        let tone = base.mixedWith(color.withAlphaComponent(1.0), alpha: color.alpha)
        if theme.overallDarkAppearance {
            self.deep = base.mixedWith(tone, alpha: isSelected ? 0.3 : 0.13)
            self.soft = base.mixedWith(tone, alpha: isSelected ? 0.17 : 0.065)
            self.paper = base.mixedWith(tone, alpha: isSelected ? 0.48 : 0.25)
            self.ink = base.mixedWith(tone, alpha: isSelected ? 0.95 : 0.64)
        } else {
            self.deep = base.mixedWith(tone, alpha: 0.22)
            self.soft = base.mixedWith(tone, alpha: 0.07)
            self.paper = base
            self.ink = base.mixedWith(tone, alpha: 0.55)
        }
    }
}

private final class AyuGramMessageStyleCard: UIControl {
    static let titleInset: CGFloat = 8.0
    private static let ringInset: CGFloat = 3.5
    private static let pillPadding: CGFloat = 10.0
    private static let spacing: CGFloat = 6.0

    let style: PresentationChatMessageStyle
    private let ring = UIView()
    private let glyph: AyuGramMessageStyleGlyph
    private let pill = UIView()
    private let label = UILabel()

    init(style: PresentationChatMessageStyle) {
        self.style = style
        self.glyph = AyuGramMessageStyleGlyph(style: style)
        super.init(frame: .zero)
        self.ring.layer.borderWidth = 2.0
        self.ring.layer.cornerCurve = .continuous
        self.pill.layer.cornerCurve = .continuous
        self.label.textAlignment = .center
        self.label.adjustsFontSizeToFitWidth = true
        self.label.minimumScaleFactor = 0.3
        self.label.baselineAdjustment = .alignCenters
        self.label.lineBreakMode = .byClipping
        for view in [self.glyph, self.ring, self.pill, self.label] {
            view.isUserInteractionEnabled = false
            view.isAccessibilityElement = false
            self.addSubview(view)
        }
        self.isAccessibilityElement = true
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isHighlighted: Bool {
        didSet {
            guard self.isHighlighted != oldValue else {
                return
            }
            UIView.animate(withDuration: 0.15, delay: 0.0, options: [.allowUserInteraction, .beginFromCurrentState], animations: {
                self.transform = self.isHighlighted ? CGAffineTransform(scaleX: 0.96, y: 0.96) : .identity
            })
        }
    }

    private static func ringSize(width: CGFloat) -> CGSize {
        let design = AyuGramMessageStyleGlyph.designSize
        let glyphWidth = max(1.0, min(design.width, floor(width - 8.0 - self.ringInset * 2.0)))
        return CGSize(width: glyphWidth + self.ringInset * 2.0, height: floor(glyphWidth * design.height / design.width) + self.ringInset * 2.0)
    }

    private static func pillHeight(_ font: UIFont) -> CGFloat {
        return ceil(font.lineHeight) + 12.0
    }

    func height(width: CGFloat, font: UIFont) -> CGFloat {
        return AyuGramMessageStyleCard.ringSize(width: width).height + AyuGramMessageStyleCard.spacing + AyuGramMessageStyleCard.pillHeight(font)
    }

    func update(title: String, font: UIFont, theme: PresentationTheme, isSelected: Bool, animated: Bool) {
        let size = self.bounds.size
        let ringSize = AyuGramMessageStyleCard.ringSize(width: size.width)
        self.ring.frame = CGRect(origin: CGPoint(x: floor((size.width - ringSize.width) * 0.5), y: 0.0), size: ringSize)
        self.glyph.frame = self.ring.frame.insetBy(dx: AyuGramMessageStyleCard.ringInset, dy: AyuGramMessageStyleCard.ringInset)
        self.ring.layer.cornerRadius = AyuGramMessageStyleGlyph.cornerRadius(width: self.glyph.frame.width) + AyuGramMessageStyleCard.ringInset

        self.label.font = font
        self.label.text = title
        let textWidth = ceil((title as NSString).size(withAttributes: [.font: font]).width)
        let pillSize = CGSize(width: max(1.0, min(size.width - 4.0, textWidth + AyuGramMessageStyleCard.pillPadding * 2.0)), height: AyuGramMessageStyleCard.pillHeight(font))
        self.pill.frame = CGRect(origin: CGPoint(x: floor((size.width - pillSize.width) * 0.5), y: self.ring.frame.maxY + AyuGramMessageStyleCard.spacing), size: pillSize)
        self.pill.layer.cornerRadius = pillSize.height * 0.5
        self.label.frame = self.pill.frame.insetBy(dx: min(AyuGramMessageStyleCard.titleInset, pillSize.width * 0.5), dy: 0.0)

        let changed = self.isSelected != isSelected
        self.isSelected = isSelected
        self.accessibilityLabel = title
        self.accessibilityTraits = isSelected ? [.button, .selected] : .button

        let accent = theme.list.itemCheckColors
        let apply = {
            self.ring.layer.borderColor = accent.fillColor.cgColor
            self.ring.alpha = isSelected ? 1.0 : 0.0
            self.pill.backgroundColor = isSelected ? accent.fillColor : accent.fillColor.withAlphaComponent(0.0)
        }
        let textColor = isSelected ? accent.foregroundColor : theme.list.itemPrimaryTextColor
        if animated && changed {
            UIView.animate(withDuration: 0.2, delay: 0.0, options: [.curveLinear, .allowUserInteraction, .beginFromCurrentState], animations: apply)
            UIView.transition(with: self.label, duration: 0.2, options: [.transitionCrossDissolve, .allowUserInteraction], animations: {
                self.label.textColor = textColor
            })
        } else {
            apply()
            self.label.textColor = textColor
        }
        self.glyph.update(colors: AyuGramMessageStyleColors(theme: theme, isSelected: isSelected), animated: animated && changed, drawsLines: animated && changed && isSelected)
    }
}

private final class AyuGramMessageStyleGlyph: UIView {
    static let designSize = CGSize(width: 104.0, height: 69.0)

    static func cornerRadius(width: CGFloat) -> CGFloat {
        return 16.5 * width / self.designSize.width
    }

    private struct Row {
        let y: CGFloat
        let bubbleWidth: CGFloat?
        let lines: [CGFloat]
    }

    private let style: PresentationChatMessageStyle
    private let rows: [Row]
    private let deepLayer = CALayer()
    private let paperLayer = CAShapeLayer()
    private let inkLayer = CAShapeLayer()
    private let lineLayers: [CALayer]
    private var colors: AyuGramMessageStyleColors?

    init(style: PresentationChatMessageStyle) {
        self.style = style
        switch style {
        case .automatic:
            self.rows = [Row(y: 7.0, bubbleWidth: 69.0, lines: [20.0, 59.0, 39.0]), Row(y: 45.0, bubbleWidth: nil, lines: [16.0, 56.0, 38.0])]
        case .plain:
            self.rows = [Row(y: 15.0, bubbleWidth: nil, lines: [20.0, 64.0, 44.0]), Row(y: 41.5, bubbleWidth: nil, lines: [16.0, 56.0, 38.0])]
        case .bubbles:
            self.rows = [Row(y: 9.5, bubbleWidth: 69.0, lines: [20.0, 59.0, 39.0]), Row(y: 39.0, bubbleWidth: 61.0, lines: [16.0, 51.0, 33.0])]
        }
        self.lineLayers = self.rows.flatMap { $0.lines }.map { _ in CALayer() }
        super.init(frame: .zero)
        self.clipsToBounds = true
        self.layer.cornerCurve = .continuous
        self.layer.addSublayer(self.deepLayer)
        self.layer.addSublayer(self.paperLayer)
        self.layer.addSublayer(self.inkLayer)
        for lineLayer in self.lineLayers {
            lineLayer.anchorPoint = CGPoint(x: 0.0, y: 0.5)
            self.layer.addSublayer(lineLayer)
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let design = AyuGramMessageStyleGlyph.designSize
        let scale = self.bounds.width / design.width
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.layer.cornerRadius = AyuGramMessageStyleGlyph.cornerRadius(width: self.bounds.width)
        switch self.style {
        case .automatic:
            self.deepLayer.frame = CGRect(x: 0.0, y: 0.0, width: self.bounds.width, height: self.bounds.height * 0.5)
        case .plain:
            self.deepLayer.frame = .zero
        case .bubbles:
            self.deepLayer.frame = self.bounds
        }
        let paper = UIBezierPath()
        let ink = UIBezierPath()
        var lineIndex = 0
        for row in self.rows {
            let linesTop: CGFloat
            if let bubbleWidth = row.bubbleWidth {
                paper.append(UIBezierPath(ovalIn: CGRect(x: 10.6, y: row.y + 10.1, width: 10.8, height: 10.8)))
                paper.append(AyuGramMessageStyleGlyph.bubble(y: row.y, width: bubbleWidth))
                linesTop = row.y + 4.3
            } else {
                ink.append(UIBezierPath(ovalIn: CGRect(x: 10.6, y: row.y, width: 10.8, height: 10.8)))
                linesTop = row.y
            }
            for (index, width) in row.lines.enumerated() {
                let lineLayer = self.lineLayers[lineIndex]
                lineLayer.bounds = CGRect(x: 0.0, y: 0.0, width: width * scale, height: 2.6 * scale)
                lineLayer.position = CGPoint(x: 30.0 * scale, y: (linesTop + CGFloat(index) * 5.6 + 1.3) * scale)
                lineLayer.cornerRadius = 1.3 * scale
                lineIndex += 1
            }
        }
        let transform = CGAffineTransform(scaleX: scale, y: scale)
        paper.apply(transform)
        ink.apply(transform)
        self.paperLayer.path = paper.cgPath
        self.inkLayer.path = ink.cgPath
        CATransaction.commit()
    }

    private static func bubble(y: CGFloat, width: CGFloat) -> UIBezierPath {
        let radius: CGFloat = 4.5
        let left: CGFloat = 25.0
        let right = left + width
        let path = UIBezierPath()
        path.move(to: CGPoint(x: left + radius, y: y))
        path.addLine(to: CGPoint(x: right - radius, y: y))
        path.addArc(withCenter: CGPoint(x: right - radius, y: y + radius), radius: radius, startAngle: -.pi / 2.0, endAngle: 0.0, clockwise: true)
        path.addLine(to: CGPoint(x: right, y: y + 16.5))
        path.addArc(withCenter: CGPoint(x: right - radius, y: y + 16.5), radius: radius, startAngle: 0.0, endAngle: .pi / 2.0, clockwise: true)
        path.addLine(to: CGPoint(x: 24.2, y: y + 21.0))
        path.addCurve(to: CGPoint(x: 23.6, y: y + 19.5), controlPoint1: CGPoint(x: 23.2, y: y + 21.0), controlPoint2: CGPoint(x: 22.8, y: y + 20.2))
        path.addCurve(to: CGPoint(x: left, y: y + 15.5), controlPoint1: CGPoint(x: 24.7, y: y + 18.6), controlPoint2: CGPoint(x: left, y: y + 17.3))
        path.addLine(to: CGPoint(x: left, y: y + radius))
        path.addArc(withCenter: CGPoint(x: left + radius, y: y + radius), radius: radius, startAngle: .pi, endAngle: .pi * 1.5, clockwise: true)
        path.close()
        return path
    }

    func update(colors: AyuGramMessageStyleColors, animated: Bool, drawsLines: Bool) {
        guard self.colors != colors else {
            return
        }
        self.colors = colors
        CATransaction.begin()
        if animated {
            CATransaction.setAnimationDuration(0.2)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(name: .linear))
        } else {
            CATransaction.setDisableActions(true)
        }
        self.deepLayer.backgroundColor = colors.deep.cgColor
        self.paperLayer.fillColor = colors.paper.cgColor
        self.inkLayer.fillColor = colors.ink.cgColor
        for lineLayer in self.lineLayers {
            lineLayer.backgroundColor = colors.ink.cgColor
        }
        CATransaction.commit()
        if animated {
            UIView.animate(withDuration: 0.2, delay: 0.0, options: [.curveLinear, .allowUserInteraction], animations: {
                self.backgroundColor = colors.soft
            })
        } else {
            self.backgroundColor = colors.soft
        }
        guard drawsLines && !UIAccessibility.isReduceMotionEnabled else {
            return
        }
        for (index, lineLayer) in self.lineLayers.enumerated() {
            let animation = CABasicAnimation(keyPath: "transform.scale.x")
            animation.fromValue = 0.0
            animation.toValue = 1.0
            animation.duration = 0.26
            animation.beginTime = lineLayer.convertTime(CACurrentMediaTime(), from: nil) + Double(index) * 0.045
            animation.fillMode = .backwards
            animation.timingFunction = CAMediaTimingFunction(controlPoints: 0.3, 0.8, 0.3, 1.0)
            lineLayer.add(animation, forKey: "drawLine")
        }
    }
}
