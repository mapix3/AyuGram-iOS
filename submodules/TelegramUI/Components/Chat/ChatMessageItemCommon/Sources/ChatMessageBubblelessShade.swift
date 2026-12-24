import Foundation
import UIKit
import Display
import TelegramCore

public let chatMessageBubblelessShadeFeather: CGFloat = 16.0
public let chatMessageBubblelessShadeInsets = UIEdgeInsets(top: 5.0, left: 12.0, bottom: 6.0, right: 12.0)
public let chatMessageBubblelessShadeRadius: CGFloat = 20.0
public let chatMessageBubblelessShadeSeamFeather: CGFloat = 6.0
public let chatMessageBubblelessShadeSeamOutset: CGFloat = 6.0

public struct ChatMessageBubblelessShade: Equatable {
    public var frame: CGRect
    public var joinsAbove: Bool
    public var joinsBelow: Bool

    public init(frame: CGRect, joinsAbove: Bool, joinsBelow: Bool) {
        self.frame = frame
        self.joinsAbove = joinsAbove
        self.joinsBelow = joinsBelow
    }

    public var imageFrame: CGRect {
        let outset = chatMessageBubblelessShadeFeather * 0.5
        let top = self.joinsAbove ? chatMessageBubblelessShadeSeamOutset : outset
        let bottom = self.joinsBelow ? chatMessageBubblelessShadeSeamOutset : outset
        return CGRect(x: self.frame.minX - outset, y: self.frame.minY - top, width: self.frame.width + outset * 2.0, height: self.frame.height + top + bottom)
    }
}

public func chatMessageBubblelessShade(parts: [ChatMessageBubblelessLiftPart], rowTop: CGFloat, rowBottom: CGFloat, joinsAbove: Bool, joinsBelow: Bool) -> ChatMessageBubblelessShade? {
    var content: CGRect?
    var minX: CGFloat = .greatestFiniteMagnitude
    var maxX: CGFloat = -.greatestFiniteMagnitude
    for part in parts {
        switch part {
        case let .textLines(rect), let .block(rect), let .outline(rect):
            guard rect.width > 0.0, rect.height > 0.0 else {
                continue
            }
            content = content?.union(rect) ?? rect
        case let .widthOnly(rect):
            minX = min(minX, rect.minX)
            maxX = max(maxX, rect.maxX)
        case .standalone:
            continue
        }
    }
    guard let content else {
        return nil
    }
    let insets = chatMessageBubblelessShadeInsets
    let left = min(content.minX, minX) - insets.left
    let right = max(content.maxX, maxX) + insets.right
    let top = joinsAbove ? min(rowTop, content.minY) : content.minY - insets.top
    let bottom = joinsBelow ? max(rowBottom, content.maxY) : content.maxY + insets.bottom
    return ChatMessageBubblelessShade(frame: CGRect(x: left, y: top, width: right - left, height: bottom - top), joinsAbove: joinsAbove, joinsBelow: joinsBelow)
}

public func chatMessageBubblelessShadeCoverage(distance: CGFloat) -> CGFloat {
    let value = max(0.0, min(1.0, 0.5 - distance / chatMessageBubblelessShadeFeather))
    return value * value * (3.0 - 2.0 * value)
}

public func chatMessageBubblelessShadeSeamOverlap(strength: CGFloat) -> CGFloat {
    guard strength > 0.0 else {
        return 0.0
    }
    let strength = min(strength, 0.95)
    let coverage = (1.0 - sqrt(1.0 - strength)) / strength
    return -sin(asin(1.0 - 2.0 * coverage) / 3.0) * chatMessageBubblelessShadeSeamFeather
}

public func chatMessageBubblelessShadeCoverage(point: CGPoint, size: CGSize, strength: CGFloat, joinsAbove: Bool, joinsBelow: Bool) -> CGFloat {
    let halfWidth = size.width * 0.5
    let halfHeight = size.height * 0.5
    let isTop = point.y < halfHeight
    let joins = isTop ? joinsAbove : joinsBelow
    let x = abs(point.x - halfWidth) - halfWidth
    let y = abs(point.y - halfHeight) - halfHeight
    if joins {
        let value = max(0.0, min(1.0, 0.5 + (chatMessageBubblelessShadeSeamOverlap(strength: strength) - y) / chatMessageBubblelessShadeSeamFeather))
        return chatMessageBubblelessShadeCoverage(distance: x) * value * value * (3.0 - 2.0 * value)
    }
    let radius = min(chatMessageBubblelessShadeRadius, min(halfWidth, halfHeight))
    let outside = hypot(max(x + radius, 0.0), max(y + radius, 0.0))
    return chatMessageBubblelessShadeCoverage(distance: outside + min(max(x, y) + radius, 0.0) - radius)
}

public func chatMessageBubblelessShadeCapInsets(joinsAbove: Bool, joinsBelow: Bool) -> UIEdgeInsets {
    let free = chatMessageBubblelessShadeRadius + chatMessageBubblelessShadeFeather * 0.5
    let joined = chatMessageBubblelessShadeSeamOutset + chatMessageBubblelessShadeSeamFeather
    return UIEdgeInsets(top: joinsAbove ? joined : free, left: free, bottom: joinsBelow ? joined : free, right: free)
}

private final class ChatMessageBubblelessShadeImages {
    struct Key: Hashable {
        var rgb: UInt32
        var strength: Int
        var joinsAbove: Bool
        var joinsBelow: Bool
    }

    static let shared = ChatMessageBubblelessShadeImages()

    private let lock = NSLock()
    private var images: [Key: UIImage] = [:]

    func image(_ key: Key) -> UIImage? {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        if let image = self.images[key] {
            return image
        }
        guard let image = chatMessageBubblelessDrawShade(rgb: key.rgb, strength: CGFloat(key.strength) / 255.0, joinsAbove: key.joinsAbove, joinsBelow: key.joinsBelow) else {
            return nil
        }
        if self.images.count >= 24 {
            self.images.removeAll()
        }
        self.images[key] = image
        return image
    }
}

private func chatMessageBubblelessDrawShade(rgb: UInt32, strength: CGFloat, joinsAbove: Bool, joinsBelow: Bool) -> UIImage? {
    let feather = chatMessageBubblelessShadeFeather
    let topOutset = joinsAbove ? chatMessageBubblelessShadeSeamOutset : feather * 0.5
    let bottomOutset = joinsBelow ? chatMessageBubblelessShadeSeamOutset : feather * 0.5
    let caps = chatMessageBubblelessShadeCapInsets(joinsAbove: joinsAbove, joinsBelow: joinsBelow)
    let size = CGSize(width: caps.left + 1.0 + caps.right, height: caps.top + 1.0 + caps.bottom)
    let scale: CGFloat = 2.0
    let width = Int(size.width * scale)
    let height = Int(size.height * scale)
    let removedHeight: CGFloat = 40.0
    let shape = CGSize(width: size.width - feather, height: size.height + removedHeight - topOutset - bottomOutset)

    var data = [UInt8](repeating: 0, count: width * height * 4)
    let red = CGFloat((rgb >> 16) & 0xff)
    let green = CGFloat((rgb >> 8) & 0xff)
    let blue = CGFloat(rgb & 0xff)
    for row in 0 ..< height {
        let imageY = (CGFloat(row) + 0.5) / scale
        let y = imageY <= caps.top + 0.5 ? imageY : imageY + removedHeight
        for column in 0 ..< width {
            let point = CGPoint(x: (CGFloat(column) + 0.5) / scale - feather * 0.5, y: y - topOutset)
            let alpha = strength * chatMessageBubblelessShadeCoverage(point: point, size: shape, strength: strength, joinsAbove: joinsAbove, joinsBelow: joinsBelow)
            let index = (row * width + column) * 4
            data[index] = UInt8(max(0.0, min(255.0, (red * alpha).rounded())))
            data[index + 1] = UInt8(max(0.0, min(255.0, (green * alpha).rounded())))
            data[index + 2] = UInt8(max(0.0, min(255.0, (blue * alpha).rounded())))
            data[index + 3] = UInt8(max(0.0, min(255.0, (255.0 * alpha).rounded())))
        }
    }
    guard let provider = CGDataProvider(data: Data(data) as CFData), let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue), provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent) else {
        return nil
    }
    return UIImage(cgImage: image, scale: scale, orientation: .up).resizableImage(withCapInsets: caps, resizingMode: .stretch)
}

public func chatMessageBubblelessShadeImage(color: UIColor, joinsAbove: Bool, joinsBelow: Bool) -> UIImage? {
    let strength = Int((color.alpha * 255.0).rounded())
    guard strength > 0 else {
        return nil
    }
    return ChatMessageBubblelessShadeImages.shared.image(ChatMessageBubblelessShadeImages.Key(rgb: color.rgb, strength: strength, joinsAbove: joinsAbove, joinsBelow: joinsBelow))
}

public func chatMessageBubblelessReplyHookColor(dark: Bool, onWallpaper: Bool) -> UIColor {
    if onWallpaper {
        return dark ? UIColor(white: 1.0, alpha: 0.45) : UIColor(white: 0.0, alpha: 0.35)
    }
    return dark ? UIColor(rgb: 0x5a5a60) : UIColor(rgb: 0xcdccd3)
}

public func chatMessageBubblelessReplyHookPath(size: CGSize, radius: CGFloat) -> CGPath {
    let path = CGMutablePath()
    path.move(to: CGPoint(x: 0.0, y: size.height))
    path.addArc(tangent1End: CGPoint(), tangent2End: CGPoint(x: size.width, y: 0.0), radius: radius)
    path.addLine(to: CGPoint(x: size.width, y: 0.0))
    return path
}

public func chatMessageBubblelessRepliesOutsideThread(_ message: EngineRawMessage, isChannelPostThread: Bool) -> Bool {
    let isForum = message.peers[message.id.peerId]?.isForumOrMonoForum ?? false
    for attribute in message.attributes {
        if let attribute = attribute as? ReplyMessageAttribute {
            guard let threadId = message.threadId, Int32(clamping: threadId) == attribute.messageId.id else {
                return true
            }
            if isForum {
                continue
            }
            if !isChannelPostThread || attribute.quote != nil {
                return true
            }
        } else if attribute is QuotedReplyMessageAttribute || attribute is ReplyStoryAttribute {
            return true
        }
    }
    return false
}
