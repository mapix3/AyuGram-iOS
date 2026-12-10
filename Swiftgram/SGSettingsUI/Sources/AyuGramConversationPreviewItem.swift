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
import SGSimpleSettings

final class AyuGramConversationPreviewItem: ListViewItem, ItemListItem {
    let context: AccountContext
    let data: ItemListPresentationData
    let settings: AyuGramAppearanceSettings
    let sectionId: ItemListSectionId
    var isAlwaysPlain: Bool { true }

    init(context: AccountContext, data: ItemListPresentationData, settings: AyuGramAppearanceSettings, sectionId: ItemListSectionId) {
        self.context = context
        self.data = data
        self.settings = settings
        self.sectionId = sectionId
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramConversationPreviewNode()
            let layout = node.update(self, params: params)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramConversationPreviewNode else {
                return
            }
            completion(node.update(self, params: params), { _ in })
        }
    }
}

private struct AyuGramPreviewMessage {
    let outgoing: Bool
    let reply: (String, String)?
    let text: String
    let nameColor: PeerColor
    let backgroundEmojiId: Int64?
}

private final class AyuGramConversationPreviewNode: ListViewItemNode {
    private let cardNode = ASDisplayNode()
    private var backgroundNode: WallpaperBackgroundNode?
    private let backdrop = AyuGramBackdropView(scope: .conversation)
    private let containerNode = ASDisplayNode()
    private var messageNodes: [ListViewItemNode]?

    init() {
        super.init(layerBacked: false)
        self.cardNode.clipsToBounds = true
        self.cardNode.cornerRadius = 26.0
        self.cardNode.isUserInteractionEnabled = false
        self.containerNode.subnodeTransform = CATransform3DMakeRotation(CGFloat.pi, 0.0, 0.0, 1.0)
        self.addSubnode(self.cardNode)
        self.cardNode.view.addSubview(self.backdrop)
        self.cardNode.addSubnode(self.containerNode)
        self.accessibilityElementsHidden = true
        self.backdrop.visibilityChanged = { [weak self] visible in
            self?.backgroundNode?.alpha = visible ? 0.0 : 1.0
        }
    }

    private func previewMessages(presentationData: PresentationData) -> [AyuGramPreviewMessage] {
        let authorName = presentationData.strings.Appearance_PreviewReplyAuthor
        let nameColor: PeerColor = .preset(.blue)
        let backgroundEmojiId: Int64? = nil
        return [
            AyuGramPreviewMessage(outgoing: false, reply: (authorName, presentationData.strings.Appearance_PreviewReplyText), text: presentationData.strings.Appearance_PreviewIncomingText, nameColor: nameColor, backgroundEmojiId: backgroundEmojiId),
            AyuGramPreviewMessage(outgoing: true, reply: nil, text: presentationData.strings.Appearance_PreviewOutgoingText, nameColor: .preset(.blue), backgroundEmojiId: nil)
        ]
    }

    func update(_ item: AyuGramConversationPreviewItem, params: ListViewItemLayoutParams) -> ListViewItemNodeLayout {
        let context = item.context
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let theme = presentationData.theme
        let width = max(160.0, params.width - params.leftInset - params.rightInset - 32.0)

        let backgroundNode: WallpaperBackgroundNode
        if let current = self.backgroundNode {
            backgroundNode = current
        } else {
            backgroundNode = createWallpaperBackgroundNode(context: context, forChatDisplay: false)
            self.backgroundNode = backgroundNode
            self.cardNode.insertSubnode(backgroundNode, at: 0)
        }
        backgroundNode.update(wallpaper: presentationData.chatWallpaper, animated: false)
        backgroundNode.updateBubbleTheme(bubbleTheme: theme, bubbleCorners: presentationData.chatBubbleCorners)

        let itemParams = ListViewItemLayoutParams(width: width, leftInset: 0.0, rightInset: 0.0, availableHeight: params.availableHeight)
        let peerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(1))
        let otherPeerId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(2))
        var items: [ListViewItem] = []
        for messageItem in self.previewMessages(presentationData: presentationData).reversed() {
            var peers = EngineSimpleDictionary<EnginePeer.Id, EngineRawPeer>()
            var messages = EngineSimpleDictionary<EngineMessage.Id, EngineRawMessage>()
            let replyMessageId = EngineMessage.Id(peerId: peerId, namespace: 0, id: 3)
            if let (author, text) = messageItem.reply {
                peers[peerId] = TelegramUser(id: peerId, accessHash: nil, firstName: author, lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: messageItem.nameColor, backgroundEmojiId: messageItem.backgroundEmojiId, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
                messages[replyMessageId] = EngineRawMessage(stableId: 3, stableVersion: 0, id: replyMessageId, globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66000, flags: [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[peerId], text: text, attributes: [], media: [], peers: peers, associatedMessages: EngineSimpleDictionary(), associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
            }
            let outgoingAuthor = TelegramUser(id: otherPeerId, accessHash: nil, firstName: "", lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: nil, backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
            let message = EngineRawMessage(stableId: 1, stableVersion: 0, id: EngineMessage.Id(peerId: messageItem.outgoing ? otherPeerId : peerId, namespace: 0, id: 1), globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 66000, flags: messageItem.outgoing ? [] : [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: messageItem.outgoing ? outgoingAuthor : nil, text: messageItem.text, attributes: messageItem.reply != nil ? [ReplyMessageAttribute(messageId: replyMessageId, threadMessageId: nil, quote: nil, isQuote: false, innerSubject: nil)] : [], media: [], peers: peers, associatedMessages: messages, associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
            items.append(context.sharedContext.makeChatMessagePreviewItem(context: context, messages: [EngineMessage(message)], theme: theme, strings: presentationData.strings, wallpaper: presentationData.chatWallpaper, fontSize: presentationData.chatFontSize, chatBubbleCorners: presentationData.chatBubbleCorners, dateTimeFormat: presentationData.dateTimeFormat, nameOrder: presentationData.nameDisplayOrder, forcedResourceStatus: nil, tapMessage: nil, clickThroughMessage: nil, backgroundNode: backgroundNode, availableReactions: nil, accountPeer: nil, isCentered: false, isPreview: true, isStandalone: false, rank: nil, rankRole: nil, isGiftMessageComposerPreview: false, activateGiftMessageInput: nil))
        }

        var nodes: [ListViewItemNode] = []
        if let current = self.messageNodes, current.count == items.count {
            nodes = current
            for i in 0 ..< items.count {
                let itemNode = current[i]
                items[i].updateNode(async: { $0() }, node: {
                    return itemNode
                }, params: itemParams, neighbors: ListViewItemNeighbors(previous: i == 0 ? nil : items[i - 1].neighborDescriptor, next: i == items.count - 1 ? nil : items[i + 1].neighborDescriptor), animation: .None, completion: { layout, apply in
                    itemNode.contentSize = layout.contentSize
                    itemNode.insets = layout.insets
                    itemNode.frame = CGRect(origin: itemNode.frame.origin, size: layout.size)
                    itemNode.isUserInteractionEnabled = false
                    apply(ListViewItemApply())
                })
            }
        } else {
            if let current = self.messageNodes {
                for node in current {
                    node.removeFromSupernode()
                }
            }
            for i in 0 ..< items.count {
                var itemNode: ListViewItemNode?
                items[i].nodeConfiguredForParams(async: { $0() }, params: itemParams, synchronousLoads: false, neighbors: ListViewItemNeighbors(previous: i == 0 ? nil : items[i - 1].neighborDescriptor, next: i == items.count - 1 ? nil : items[i + 1].neighborDescriptor), completion: { node, apply in
                    itemNode = node
                    apply().1(ListViewItemApply())
                })
                if let itemNode {
                    itemNode.isUserInteractionEnabled = false
                    nodes.append(itemNode)
                }
            }
        }
        self.messageNodes = nodes

        var contentHeight: CGFloat = 8.0
        for node in nodes {
            contentHeight += node.frame.size.height
        }
        let cardSize = CGSize(width: width, height: contentHeight)
        self.cardNode.frame = CGRect(origin: CGPoint(x: params.leftInset + 16.0, y: 12.0), size: cardSize)
        self.containerNode.frame = CGRect(origin: CGPoint(), size: cardSize)
        var topOffset: CGFloat = 4.0
        for node in nodes {
            if node.supernode == nil {
                self.containerNode.addSubnode(node)
            }
            node.updateFrame(CGRect(origin: CGPoint(x: 0.0, y: topOffset), size: node.frame.size), within: cardSize)
            topOffset += node.frame.size.height
        }

        backgroundNode.frame = CGRect(origin: CGPoint(), size: cardSize)
        backgroundNode.updateLayout(size: cardSize, displayMode: .aspectFill, transition: .immediate)
        self.backdrop.frame = CGRect(origin: CGPoint(), size: cardSize)
        self.backdrop.overlayColor = theme.chatList.backgroundColor
        self.backdrop.reload()
        backgroundNode.alpha = self.backdrop.isHidden ? 1.0 : 0.0

        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: contentHeight + 24.0), insets: .zero)
    }
}
