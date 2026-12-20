import Foundation
import UIKit
import Postbox
import TelegramCore
import AccountContext
import ChatMessageItem
import SGSimpleSettings

final class AyuLocalEditBarView: UIView {
    static let height: CGFloat = 24.0
    static let spacing: CGFloat = 4.0

    private let label = UILabel()

    override init(frame: CGRect) {
        super.init(frame: frame)

        self.backgroundColor = UIColor(white: 0.0, alpha: 0.42)
        self.layer.cornerRadius = AyuLocalEditBarView.height / 2.0
        self.clipsToBounds = true

        self.label.font = UIFont.systemFont(ofSize: 12.0, weight: .medium)
        self.label.textColor = .white
        self.label.textAlignment = .center
        self.label.isUserInteractionEnabled = false
        self.addSubview(self.label)
        self.isUserInteractionEnabled = false
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func update(text: String, maxWidth: CGFloat) -> CGSize {
        self.label.text = text
        let textSize = self.label.sizeThatFits(CGSize(width: max(1.0, maxWidth - 20.0), height: AyuLocalEditBarView.height))
        let size = CGSize(width: min(maxWidth, ceil(textSize.width) + 20.0), height: AyuLocalEditBarView.height)
        self.label.frame = CGRect(origin: CGPoint(x: 10.0, y: 0.0), size: CGSize(width: size.width - 20.0, height: size.height))
        return size
    }
}

func ayuLocalEditedMessage(_ item: ChatMessageItem) -> Message? {
    let accountId = item.context.account.peerId.toInt64()
    for (message, _) in item.content {
        if message.id.namespace != Namespaces.Message.Cloud {
            continue
        }
        if AyuGramLocalEdits.shared.isEditedLocally(account: accountId, peer: message.id.peerId.toInt64(), namespace: message.id.namespace, id: message.id.id, text: message.text) {
            return message
        }
    }
    return nil
}

func ayuSendLocalEditToServer(context: AccountContext, message: Message) {
    AyuGramLocalEdits.shared.clear(account: context.account.peerId.toInt64(), peer: message.id.peerId.toInt64(), namespace: message.id.namespace, id: message.id.id)
    let entities = message.attributes.first(where: { $0 is TextEntitiesMessageAttribute }) as? TextEntitiesMessageAttribute
    let webpagePreview = message.attributes.first(where: { $0 is WebpagePreviewMessageAttribute }) as? WebpagePreviewMessageAttribute
    let invertMedia = message.attributes.first(where: { $0 is InvertMediaMessageAttribute }) as? InvertMediaMessageAttribute
    context.account.pendingUpdateMessageManager.add(messageId: message.id, text: message.text, media: .keep, entities: entities, richText: nil, inlineStickers: [:], webpagePreviewAttribute: webpagePreview, invertMediaAttribute: invertMedia, disableUrlPreview: false)
}
