import Foundation
import UIKit
import AsyncDisplayKit
import Display
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import AyuGramEffects

public func ayuInsertPluginRows(_ entries: inout [ChatListNodeEntry], revision: Int, presentationData: ChatListPresentationData) {
    guard revision != 0, let position = entries.lastIndex(where: { entry in
        if case .PeerEntry = entry {
            return true
        }
        return false
    }) else {
        return
    }
    var index = EngineChatList.Item.Index.ChatList(pinningIndex: 0, messageIndex: EngineMessage.Index(id: EngineMessage.Id(peerId: EnginePeer.Id(0), namespace: 0, id: 0), timestamp: Int32.max - 1))
    for entry in entries[(position + 1)...] {
        if case let .GroupReferenceEntry(group) = entry, case let .chatList(groupIndex) = group.index {
            index = EngineChatList.Item.Index.ChatList(pinningIndex: groupIndex.pinningIndex, messageIndex: EngineMessage.Index(id: groupIndex.messageIndex.id, timestamp: groupIndex.messageIndex.timestamp - 1))
            break
        }
    }
    entries.insert(.PluginRows(index: .chatList(index), revision: revision, presentationData: presentationData), at: position + 1)
}

final class AyuGramChatListRowsItem: ListViewItem {
    let theme: PresentationTheme

    let selectable: Bool = false

    var neighborDescriptor: AnyEquatable {
        return AnyEquatable.noNeighborInfluence
    }

    init(theme: PresentationTheme) {
        self.theme = theme
    }

    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
        Queue.mainQueue().async {
            let node = AyuGramChatListRowsItemNode()
            let layout = node.layout(params)
            node.insets = layout.insets
            node.contentSize = layout.contentSize
            completion(node, {
                return (nil, { _ in
                    node.apply(self, params, layout)
                })
            })
        }
    }

    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
        Queue.mainQueue().async {
            guard let node = node() as? AyuGramChatListRowsItemNode else {
                return
            }
            let layout = node.layout(params)
            completion(layout, { _ in
                node.apply(self, params, layout)
            })
        }
    }
}

final class AyuGramChatListRowsItemNode: ListViewItemNode {
    private let separatorNode = ASDisplayNode()

    required init() {
        super.init(layerBacked: false)

        self.clipsToBounds = true
        self.separatorNode.isLayerBacked = true
        self.addSubnode(self.separatorNode)
    }

    func layout(_ params: ListViewItemLayoutParams) -> ListViewItemNodeLayout {
        let width = max(0.0, params.width - params.leftInset - params.rightInset)
        let height = AyuGramListRows.shared.content?.height(width) ?? 0.0
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: height), insets: UIEdgeInsets())
    }

    func apply(_ item: AyuGramChatListRowsItem, _ params: ListViewItemLayoutParams, _ layout: ListViewItemNodeLayout) {
        self.contentSize = layout.contentSize
        self.insets = layout.insets
        let height = layout.contentSize.height
        if let content = AyuGramListRows.shared.content {
            if content.view.superview !== self.view {
                self.view.insertSubview(content.view, at: 0)
            }
            content.place(CGRect(x: params.leftInset, y: 0.0, width: max(0.0, params.width - params.leftInset - params.rightInset), height: height))
        }
        let inset = params.leftInset + 16.0
        self.separatorNode.isHidden = height < 1.0
        self.separatorNode.backgroundColor = item.theme.chatList.itemSeparatorColor
        self.separatorNode.frame = CGRect(x: inset, y: height - UIScreenPixel, width: max(0.0, params.width - inset), height: UIScreenPixel)
    }

    override func layoutForParams(_ params: ListViewItemLayoutParams, item: ListViewItem, neighbors: ListViewItemNeighbors) {
        if let item = item as? AyuGramChatListRowsItem {
            self.apply(item, params, self.layout(params))
        }
    }

    override func animateInsertion(_ currentTimestamp: Double, duration: Double, options: ListViewItemAnimationOptions) {
        self.layer.animateAlpha(from: 0.0, to: 1.0, duration: 0.2)
    }

    override func animateRemoved(_ currentTimestamp: Double, duration: Double) {
        self.layer.animateAlpha(from: 1.0, to: 0.0, duration: 0.2, removeOnCompletion: false)
    }
}
