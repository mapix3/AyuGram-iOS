import Foundation
import UIKit
import AsyncDisplayKit
import Display
import AccountContext
import TelegramPresentationData
import SGSettingsUI

private func ayuPluginInfoRowId(_ section: InfoSection, _ id: Int) -> String? {
    switch section {
    case .peerMembers where id == 0:
        return "addMembers"
    case .swiftgram:
        return nil
    default:
        break
    }
    switch id {
    case 0:
        return "description"
    case 1:
        return "groupLink"
    case 3:
        return "description"
    case 6:
        return "channelAdmins"
    case 7:
        return "channelSubscribers"
    case 8:
        return "memberRequests"
    case 9:
        return "peerBalance"
    case 10:
        return "channelSettings"
    case 20:
        return "recentActions"
    case 2001:
        return "personalChannel"
    case 3000:
        return "phone"
    case 3001:
        return "username"
    case 3002:
        return "birthday"
    case 3003:
        return "bio"
    case 3004:
        return "note"
    case 4000:
        return "affiliate"
    case 5000:
        return "businessHours"
    case 5001:
        return "location"
    case 6000:
        return "action.addToContacts"
    case 6001:
        return "action.deleteReaction"
    case 6002:
        return "action.report"
    case 6003:
        return "action.block"
    case 6004:
        return "action.encryptionKey"
    case 7001:
        return "balanceTon"
    case 7002:
        return "balanceStars"
    case 8001:
        return "permission_emojiStatus"
    case 8002:
        return "permission_location"
    case 8003:
        return "permission_biometry"
    case 9000:
        return "botSettings"
    case 9001:
        return "action.report"
    case 9002:
        return "addToGroup"
    case 9005:
        return "inviteToBot"
    default:
        return nil
    }
}

private func ayuPluginSettingsRowId(_ section: SettingsSection, _ id: Int) -> String? {
    switch (section, id) {
    case (.accounts, 1000):
        return "addAccount"
    case (.myProfile, 0):
        return "myProfile"
    case (.wallet, 0):
        return "wallet"
    case (.proxy, 0):
        return "proxy"
    case (.swiftgram, 2):
        return "ayuGram"
    case (.shortcuts, 1):
        return "savedMessages"
    case (.shortcuts, 2):
        return "recentCalls"
    case (.shortcuts, 21):
        return "contacts"
    case (.shortcuts, 3):
        return "devices"
    case (.shortcuts, 4):
        return "chatFolders"
    case (.advanced, 0):
        return "notifications"
    case (.advanced, 1):
        return "privacy"
    case (.advanced, 2):
        return "dataAndStorage"
    case (.advanced, 3):
        return "appearance"
    case (.advanced, 4):
        return "language"
    case (.advanced, 6):
        return "powerSaving"
    case (.payment, 100):
        return "premium"
    case (.payment, 102):
        return "stars"
    case (.payment, 103):
        return "ton"
    case (.payment, 104):
        return "business"
    case (.payment, 105):
        return "sendGift"
    case (.extra, 0):
        return "passport"
    case (.extra, 1):
        return "watch"
    case (.support, 0):
        return "support"
    case (.support, 1):
        return "faq"
    case (.support, 2):
        return "tips"
    default:
        return nil
    }
}

private func ayuPluginNativeRow(_ sectionId: AnyHashable, _ item: PeerInfoScreenItem) -> AyuGramPluginNativeRow {
    var id: String?
    if let number = item.id.base as? Int {
        if let section = sectionId.base as? InfoSection {
            id = ayuPluginInfoRowId(section, number)
        } else if let section = sectionId.base as? SettingsSection {
            id = ayuPluginSettingsRowId(section, number)
        }
    }
    switch item {
    case let item as PeerInfoScreenDisclosureItem:
        return AyuGramPluginNativeRow(id, item.text)
    case let item as PeerInfoScreenActionItem:
        return AyuGramPluginNativeRow(id, item.text)
    case let item as PeerInfoScreenSwitchItem:
        return AyuGramPluginNativeRow(id, item.text)
    case let item as PeerInfoScreenLabeledValueItem:
        return AyuGramPluginNativeRow(id, item.label)
    case let item as PeerInfoScreenBusinessHoursItem:
        return AyuGramPluginNativeRow(id, item.label)
    case let item as PeerInfoScreenAddressItem:
        return AyuGramPluginNativeRow(id, item.label)
    case is PeerInfoScreenPersonalChannelItem, is PeerInfoScreenNoteListItem:
        return AyuGramPluginNativeRow(id, "")
    default:
        return AyuGramPluginNativeRow(nil, "")
    }
}

func ayuPluginRows(_ items: [(AnyHashable, [PeerInfoScreenItem])], controller: PeerInfoScreenImpl?, isSettings: Bool, width: CGFloat) -> [(AnyHashable, [PeerInfoScreenItem])] {
    guard let controller else {
        return items
    }
    let merged = AyuGramPluginRows.merged(controller, isSettings: isSettings, width: width) {
        return items.map { section in
            section.1.map { ayuPluginNativeRow(section.0, $0) }
        }
    }
    guard let merged else {
        return items
    }
    return merged.map { section in
        var result: [PeerInfoScreenItem] = section.pieces.compactMap { piece in
            switch piece {
            case let .native(index):
                return section.source.map { items[$0].1[index] }
            case let .part(part):
                return AyuGramPluginRowItem(part)
            }
        }
        result += section.notes.map { AyuGramPluginRowItem($0) }
        return (section.source.map { items[$0].0 } ?? AnyHashable(section.id), result)
    }
}

func ayuIsPlainItem(_ item: PeerInfoScreenItem) -> Bool {
    return item is PeerInfoScreenCommentItem || (item as? AyuGramPluginRowItem)?.part.isPlain == true
}

final class AyuGramPluginRowItem: PeerInfoScreenItem {
    let part: AyuGramPluginRowPart

    init(_ part: AyuGramPluginRowPart) {
        self.part = part
    }

    var id: AnyHashable {
        return AnyHashable(self.part.id)
    }

    func node() -> PeerInfoScreenItemNode {
        return AyuGramPluginRowItemNode()
    }
}

private final class AyuGramPluginRowItemNode: PeerInfoScreenItemNode {
    private let maskNode = ASImageNode()
    private let separatorNode = ASDisplayNode()
    private var part: AyuGramPluginRowPart?

    override init() {
        super.init()

        self.maskNode.isUserInteractionEnabled = false
        self.separatorNode.isLayerBacked = true
        self.addSubnode(self.separatorNode)
        self.addSubnode(self.maskNode)
    }

    override func update(context: AccountContext, width: CGFloat, safeInsets: UIEdgeInsets, presentationData: PresentationData, item: PeerInfoScreenItem, topItem: PeerInfoScreenItem?, bottomItem: PeerInfoScreenItem?, hasCorners: Bool, transition: ContainedViewLayoutTransition) -> CGFloat {
        guard let item = item as? AyuGramPluginRowItem else {
            return 10.0
        }
        let part = item.part
        if let current = self.part, current !== part, current.view.superview === self.view {
            current.view.removeFromSuperview()
        }
        self.part = part

        let contentWidth = width - safeInsets.left - safeInsets.right
        let height = part.height(contentWidth)
        if part.view.superview !== self.view {
            self.view.insertSubview(part.view, at: 0)
        }
        part.place(CGRect(x: safeInsets.left, y: 0.0, width: contentWidth, height: height))

        let hasCorners = hasCorners && !part.isPlain && (topItem == nil || bottomItem == nil)
        self.maskNode.image = hasCorners ? PresentationResourcesItemList.cornersImage(presentationData.theme, top: topItem == nil, bottom: bottomItem == nil, glass: true) : nil
        self.maskNode.frame = CGRect(x: safeInsets.left, y: 0.0, width: contentWidth, height: height)

        self.separatorNode.backgroundColor = presentationData.theme.list.itemBlocksSeparatorColor
        self.separatorNode.isHidden = part.isPlain || bottomItem == nil
        let separatorLeft = part.separatorInset + safeInsets.left
        self.separatorNode.frame = CGRect(x: separatorLeft, y: height - UIScreenPixel, width: max(0.0, width - separatorLeft - safeInsets.right - PeerInfoListMetrics.separatorRightInset), height: UIScreenPixel)
        return height
    }
}

extension PeerInfoScreenImpl: AyuGramPluginRowsHost {
    public func ayuPluginRowsChanged() {
        if self.isNodeLoaded {
            self.controllerNode.headerNode.requestUpdateLayout?(false)
        }
    }
}
