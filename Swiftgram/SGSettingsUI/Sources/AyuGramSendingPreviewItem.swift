import UIKit
import Display
import SwiftSignalKit
import TelegramPresentationData
import ItemListUI
import SGSimpleSettings

final class AyuGramSendingPreviewItem: ListViewItem, ItemListItem {
    let data: ItemListPresentationData
    let before: String
    let after: AyuSendingText
    let beforeTitle: String
    let afterTitle: String
    let unchangedTitle: String
    let mentionTitle: String?
    let sectionId: ItemListSectionId
    var isAlwaysPlain: Bool { true }

    init(data: ItemListPresentationData, before: String, after: AyuSendingText, beforeTitle: String, afterTitle: String, unchangedTitle: String, mentionTitle: String?, sectionId: ItemListSectionId) {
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

private final class AyuGramSendingBubble: UIView {
    private let shape = CAShapeLayer()
    private let caption = UILabel()
    private let text = UILabel()
    private let time = UILabel()
    private let checks = CAShapeLayer()
    private let outgoing: Bool

    init(outgoing: Bool) {
        self.outgoing = outgoing
        super.init(frame: .zero)
        self.layer.addSublayer(self.shape)
        self.caption.font = .systemFont(ofSize: 12, weight: .semibold)
        self.text.numberOfLines = 0
        self.time.font = .systemFont(ofSize: 11)
        self.time.text = "21:20"
        for view in [self.caption, self.text, self.time] {
            self.addSubview(view)
        }
        self.checks.fillColor = nil
        self.checks.lineWidth = 1.3
        self.checks.lineCap = .round
        self.checks.lineJoin = .round
        self.layer.addSublayer(self.checks)
        self.isAccessibilityElement = true
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func update(data: ItemListPresentationData, caption: String, attributed: NSAttributedString, maxWidth: CGFloat) -> CGSize {
        let colors = self.outgoing ? data.theme.chat.message.outgoing : data.theme.chat.message.incoming
        self.shape.fillColor = (colors.bubble.withWallpaper.fill.first ?? data.theme.list.itemBlocksBackgroundColor).cgColor
        self.caption.text = caption
        self.caption.textColor = colors.accentTextColor
        self.text.attributedText = attributed
        self.time.textColor = colors.secondaryTextColor
        self.checks.strokeColor = colors.accentControlColor.cgColor
        self.checks.isHidden = !self.outgoing
        let inset: CGFloat = 12
        let tail: CGFloat = 6
        let contentMax = max(60, maxWidth - inset * 2 - tail)
        let captionSize = self.caption.sizeThatFits(CGSize(width: contentMax, height: 20))
        let textSize = self.text.sizeThatFits(CGSize(width: contentMax, height: .greatestFiniteMagnitude))
        let timeWidth = ceil(self.time.sizeThatFits(CGSize(width: 100, height: 20)).width) + (self.outgoing ? 20 : 0)
        let contentWidth = min(contentMax, max(ceil(captionSize.width), ceil(textSize.width), timeWidth + 20))
        let width = contentWidth + inset * 2 + tail
        let originX = self.outgoing ? inset : inset + tail
        var y: CGFloat = 8
        self.caption.frame = CGRect(x: originX, y: y, width: contentWidth, height: ceil(captionSize.height))
        y += ceil(captionSize.height) + 2
        let textHeight = ceil(textSize.height)
        self.text.frame = CGRect(x: originX, y: y, width: contentWidth, height: textHeight)
        y += textHeight + 2
        let timeTextWidth = ceil(self.time.sizeThatFits(CGSize(width: 100, height: 20)).width)
        let rightEdge = originX + contentWidth
        self.time.frame = CGRect(x: rightEdge - timeTextWidth - (self.outgoing ? 20 : 0), y: y, width: timeTextWidth, height: 14)
        if self.outgoing {
            let path = UIBezierPath()
            for dx in [CGFloat(0), CGFloat(5)] {
                path.move(to: CGPoint(x: dx, y: 5))
                path.addLine(to: CGPoint(x: dx + 4, y: 9))
                path.addLine(to: CGPoint(x: dx + 11, y: 1))
            }
            self.checks.frame = CGRect(x: rightEdge - 16, y: y + 2, width: 16, height: 11)
            self.checks.path = path.cgPath
        }
        let height = y + 22
        let body = CGRect(x: self.outgoing ? 0 : tail, y: 0, width: width - tail, height: height)
        let path = UIBezierPath(roundedRect: body, cornerRadius: 16)
        let tailPath = UIBezierPath()
        let x = self.outgoing ? width - tail : tail
        let direction: CGFloat = self.outgoing ? 1 : -1
        tailPath.move(to: CGPoint(x: x - direction * 10, y: height - 15))
        tailPath.addQuadCurve(to: CGPoint(x: x + direction * 6, y: height), controlPoint: CGPoint(x: x, y: height - 2))
        tailPath.addQuadCurve(to: CGPoint(x: x - direction * 12, y: height - 4), controlPoint: CGPoint(x: x - direction * 6, y: height))
        tailPath.close()
        path.append(tailPath)
        self.shape.frame = CGRect(x: 0, y: 0, width: width, height: height)
        self.shape.path = path.cgPath
        self.accessibilityLabel = caption + ". " + attributed.string
        return CGSize(width: width, height: height)
    }
}

private final class AyuGramSendingPreviewNode: ListViewItemNode {
    private let card = UIView()
    private let original = AyuGramSendingBubble(outgoing: false)
    private let result = AyuGramSendingBubble(outgoing: true)
    private let arrow = UIImageView()

    init() {
        super.init(layerBacked: false)
        self.card.isUserInteractionEnabled = false
        self.card.clipsToBounds = true
        self.card.layer.cornerRadius = 20
        self.view.addSubview(self.card)
        for view in [self.original, self.arrow, self.result] as [UIView] {
            self.card.addSubview(view)
        }
        self.arrow.contentMode = .center
    }

    func update(_ item: AyuGramSendingPreviewItem, params: ListViewItemLayoutParams) -> ListViewItemNodeLayout {
        let data = item.data
        let width = max(160, params.width - params.leftInset - params.rightInset - 32)
        let bubbleMax = min(width - 28, max(200, width * 0.84))
        let font = UIFont.systemFont(ofSize: 15)
        let incomingColors = data.theme.chat.message.incoming
        let outgoingColors = data.theme.chat.message.outgoing

        let beforeText = NSAttributedString(string: item.before, attributes: [.font: font, .foregroundColor: incomingColors.primaryTextColor])
        let afterText = NSMutableAttributedString(string: item.after.text, attributes: [.font: font, .foregroundColor: outgoingColors.primaryTextColor])
        let length = (item.after.text as NSString).length
        for entity in item.after.entities where entity.tag == AyuSendingEntity.addedOverlay {
            let lower = max(0, min(length, entity.range.lowerBound))
            let upper = max(lower, min(length, entity.range.upperBound))
            if upper > lower {
                afterText.addAttributes([.foregroundColor: outgoingColors.linkTextColor, .underlineStyle: NSUnderlineStyle.single.rawValue], range: NSRange(location: lower, length: upper - lower))
            }
        }
        let changed = item.after.text != item.before || item.after.entities.contains(where: { $0.tag == AyuSendingEntity.addedOverlay })
        var afterCaption = changed ? item.afterTitle : item.unchangedTitle
        if let mention = item.mentionTitle, changed {
            afterCaption += " · " + mention
        }

        let originalSize = self.original.update(data: data, caption: item.beforeTitle, attributed: beforeText, maxWidth: bubbleMax)
        let resultSize = self.result.update(data: data, caption: afterCaption, attributed: afterText, maxWidth: bubbleMax)
        self.original.frame = CGRect(x: 10, y: 14, width: originalSize.width, height: originalSize.height)
        let arrowY = 14 + originalSize.height + 4
        self.arrow.image = UIImage(systemName: "arrow.down", withConfiguration: UIImage.SymbolConfiguration(pointSize: 13, weight: .semibold))?.withTintColor(data.theme.list.itemSecondaryTextColor, renderingMode: .alwaysOriginal)
        self.arrow.frame = CGRect(x: (width - 20) / 2, y: arrowY, width: 20, height: 18)
        self.result.frame = CGRect(x: width - resultSize.width - 10, y: arrowY + 22, width: resultSize.width, height: resultSize.height)
        let height = arrowY + 22 + resultSize.height + 14
        self.card.frame = CGRect(x: params.leftInset + 16, y: 12, width: width, height: height)
        self.card.backgroundColor = data.theme.list.blocksBackgroundColor.mixedWith(data.theme.list.itemBlocksBackgroundColor, alpha: 0.5)
        return ListViewItemNodeLayout(contentSize: CGSize(width: params.width, height: height + 24), insets: .zero)
    }
}
