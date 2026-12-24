import Foundation
import UIKit
import Display
import Postbox
import TelegramCore
import AccountContext
import TextFormat
import EmojiTextAttachmentView

struct AyuGramPluginSticker {
    let context: AccountContext
    let id: Int64
    let file: TelegramMediaFile?

    var size: CGSize {
        guard let file = self.file, !file.isCustomEmoji else {
            return CGSize(width: 24.0, height: 24.0)
        }
        let natural = file.dimensions?.cgSize ?? CGSize(width: 512.0, height: 512.0)
        guard natural.width > 0.0, natural.height > 0.0 else {
            return CGSize(width: 160.0, height: 160.0)
        }
        let scale = 160.0 / max(natural.width, natural.height)
        return CGSize(width: natural.width * scale, height: natural.height * scale)
    }
}

final class AyuGramPluginStickerView: UIView {
    let sticker: AyuGramPluginSticker
    private var content: EmojiTextAttachmentView?
    private var side: CGFloat = 0.0

    var color: UIColor {
        didSet {
            self.content?.updateTextColor(self.color)
        }
    }

    init(sticker: AyuGramPluginSticker, color: UIColor) {
        self.sticker = sticker
        self.color = color
        super.init(frame: CGRect())
        self.isUserInteractionEnabled = false
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let side = min(self.bounds.width, self.bounds.height)
        guard side >= 1.0 else {
            return
        }
        if self.content == nil || abs(self.side - side) > max(2.0, self.side * 0.2) {
            self.content?.removeFromSuperview()
            self.side = side
            let point = min(256.0, side)
            let context = self.sticker.context
            let emoji = ChatTextInputTextCustomEmojiAttribute(interactivelySelectedFromPackId: nil, fileId: self.sticker.id, file: self.sticker.file)
            let content = EmojiTextAttachmentView(context: context, userLocation: .other, emoji: emoji, file: self.sticker.file, cache: context.animationCache, renderer: context.animationRenderer, placeholderColor: self.color.withAlphaComponent(0.15), pointSize: CGSize(width: point, height: point))
            content.updateTextColor(self.color)
            self.content = content
            self.addSubview(content)
        }
        self.content?.frame = CGRect(x: (self.bounds.width - side) / 2.0, y: (self.bounds.height - side) / 2.0, width: side, height: side)
    }
}
