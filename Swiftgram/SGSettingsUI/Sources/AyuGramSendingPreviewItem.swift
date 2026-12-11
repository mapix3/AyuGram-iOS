import Foundation
import UIKit
import Display
import AsyncDisplayKit
import SwiftSignalKit
import TelegramCore
import Postbox
import TelegramPresentationData
import TelegramUIPreferences
import ItemListUI
import AccountContext
import WallpaperBackgroundNode
import SGSimpleSettings

final class AyuGramSendingPreviewItem: ListViewItem, ItemListItem {
    let context: AccountContext?
    let data: ItemListPresentationData
    let before: String
    let after: AyuSendingText
    let beforeTitle: String
    let afterTitle: String
    let unchangedTitle: String
    let mentionTitle: String?
    let sectionId: ItemListSectionId
    var isAlwaysPlain: Bool { true }

    init(context: AccountContext?, data: ItemListPresentationData, before: String, after: AyuSendingText, beforeTitle: String, afterTitle: String, unchangedTitle: String, mentionTitle: String?, sectionId: ItemListSectionId) {
        self.context = context
        self.data = data
        self.before = before
        self.after = after
        self.beforeTitle = beforeTitle
        self.afterTitle = afterTitle
        self.unchangedTitle = unchangedTitle
        self.mentionTitle = mentionTitle
        self.sectionId = sectionId
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramSendingPreviewNode()
            let layout = node.update(self, params: params)
            node.contentSize = layout.contentSize
            node.insets = layout.insets
            completion(node, { (nil, { _ in }) })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramSendingPreviewNode else {
                return
            }
            let layout = node.update(self, params: params)
            completion(layout, { _ in })
        }
    }
}

private final class AyuGramSendingPreviewNode: ListViewItemNode {
    private let cardNode = ASDisplayNode()
    private var backgroundNode: WallpaperBackgroundNode?
    private let containerNode = ASDisplayNode()
    private var messageNodes: [ListViewItemNode]?
    private let captionLabel = UILabel()

    init() {
        super.init(layerBacked: false)
        self.cardNode.clipsToBounds = true
        self.cardNode.cornerRadius = 26.0
        self.cardNode.isUserInteractionEnabled = false
        self.containerNode.subnodeTransform = CATransform3DMakeRotation(CGFloat.pi, 0.0, 0.0, 1.0)
        self.addSubnode(self.cardNode)
        self.cardNode.addSubnode(self.containerNode)
        self.captionLabel.textAlignment = .center
        self.captionLabel.numberOfLines = 2
        self.view.addSubview(self.captionLabel)
    }

    func update(_ item: AyuGramSendingPreviewItem, params: ListViewItemLayoutParams) -> ListViewItemNodeLayout {
        let data = item.data
        let width = max(160.0, params.width - params.leftInset - params.rightInset - 32.0)
        let changed = item.after.text != item.before || item.after.entities.contains(where: { $0.tag == AyuSendingEntity.addedOverlay })
        var caption = changed ? item.afterTitle : item.unchangedTitle
        if let mention = item.mentionTitle, changed {
            caption += " · " + mention
        }
        self.captionLabel.text = caption
        self.captionLabel.font = ayuUIFont(13.0, .medium)
        self.captionLabel.textColor = data.theme.list.freeTextColor

        guard let context = item.context else {
            self.cardNode.isHidden = true
            self.captionLabel.frame = CGRect(x: params.leftInset + 16.0, y: 8.0, width: width, height: 20.0)
            return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: 36.0), insets: .zero)
        }
        self.cardNode.isHidden = false
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let theme = presentationData.theme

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
        let authorId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(1))
        let selfId = EnginePeer.Id(namespace: Namespaces.Peer.CloudUser, id: EnginePeer.Id.Id._internalFromInt64Value(2))
        var peers = EngineSimpleDictionary<EnginePeer.Id, EngineRawPeer>()
        peers[authorId] = TelegramUser(id: authorId, accessHash: nil, firstName: item.beforeTitle, lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: .preset(.red), backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
        let selfUser = TelegramUser(id: selfId, accessHash: nil, firstName: "", lastName: "", username: nil, phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: nil, backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
        var associated = EngineSimpleDictionary<EngineMessage.Id, EngineRawMessage>()
        let replyId = EngineMessage.Id(peerId: authorId, namespace: 0, id: 3)
        associated[replyId] = EngineRawMessage(stableId: 3, stableVersion: 0, id: replyId, globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 76800, flags: [.Incoming], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: peers[authorId], text: item.before, attributes: [], media: [], peers: peers, associatedMessages: EngineSimpleDictionary(), associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
        let length = (item.after.text as NSString).length
        var entities: [MessageTextEntity] = []
        for entity in item.after.entities where entity.tag == AyuSendingEntity.addedOverlay {
            let lower = max(0, min(length, entity.range.lowerBound))
            let upper = max(lower, min(length, entity.range.upperBound))
            if upper > lower {
                entities.append(MessageTextEntity(range: lower ..< upper, type: .Underline))
            }
        }
        var attributes: [MessageAttribute] = [ReplyMessageAttribute(messageId: replyId, threadMessageId: nil, quote: nil, isQuote: false, innerSubject: nil)]
        if !entities.isEmpty {
            attributes.append(TextEntitiesMessageAttribute(entities: entities))
        }
        let text = item.after.text.isEmpty ? " " : item.after.text
        let message = EngineRawMessage(stableId: 1, stableVersion: 0, id: EngineMessage.Id(peerId: selfId, namespace: 0, id: 1), globallyUniqueId: nil, groupingKey: nil, groupInfo: nil, threadId: nil, timestamp: 76800, flags: [], tags: [], globalTags: [], localTags: [], customTags: [], forwardInfo: nil, author: selfUser, text: text, attributes: attributes, media: [], peers: peers, associatedMessages: associated, associatedMessageIds: [], associatedMedia: [:], associatedThreadInfo: nil, associatedStories: [:])
        let items: [ListViewItem] = [context.sharedContext.makeChatMessagePreviewItem(context: context, messages: [EngineMessage(message)], theme: theme, strings: presentationData.strings, wallpaper: presentationData.chatWallpaper, fontSize: presentationData.chatFontSize, chatBubbleCorners: presentationData.chatBubbleCorners, dateTimeFormat: presentationData.dateTimeFormat, nameOrder: presentationData.nameDisplayOrder, forcedResourceStatus: nil, tapMessage: nil, clickThroughMessage: nil, backgroundNode: backgroundNode, availableReactions: nil, accountPeer: nil, isCentered: false, isPreview: true, isStandalone: false, rank: nil, rankRole: nil, isGiftMessageComposerPreview: false, activateGiftMessageInput: nil)]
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
        let captionHeight = ceil(self.captionLabel.sizeThatFits(CGSize(width: width - 16.0, height: 40.0)).height)
        self.captionLabel.frame = CGRect(x: params.leftInset + 24.0, y: self.cardNode.frame.maxY + 8.0, width: width - 16.0, height: captionHeight)
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: contentHeight + 32.0 + captionHeight), insets: .zero)
    }
}
