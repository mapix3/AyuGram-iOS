import CoreGraphics
import UIKit
import XCTest
import Postbox
import TelegramCore
import ChatMessageItemCommon

final class ChatMessageBubblelessShadeTests: XCTestCase {
    private let group = makeGroupChannel(id: 100)
    private let userA = makeUser(id: 2)
    private let text = CGRect(x: 61.0, y: 30.0, width: 180.0, height: 40.0)

    private func reply(threadId: Int64? = nil, quote: EngineMessageReplyQuote? = nil, repliesTo id: Int32 = 5) -> ReplyMessageAttribute {
        return ReplyMessageAttribute(messageId: MessageId(peerId: self.group.id, namespace: Namespaces.Message.Cloud, id: id), threadMessageId: nil, quote: quote, isQuote: quote != nil, innerSubject: nil)
    }

    func testShadeSurroundsTheTextOfASingleMessage() throws {
        let shade = try XCTUnwrap(chatMessageBubblelessShade(parts: [.textLines(self.text)], rowTop: 0.0, rowBottom: 80.0, joinsAbove: false, joinsBelow: false))
        XCTAssertEqual(shade.frame, CGRect(x: 49.0, y: 25.0, width: 204.0, height: 51.0))
        XCTAssertEqual(shade.imageFrame, CGRect(x: 41.0, y: 17.0, width: 220.0, height: 67.0))
    }

    func testJoinedShadeReachesTheRowEdges() throws {
        let shade = try XCTUnwrap(chatMessageBubblelessShade(parts: [.textLines(self.text)], rowTop: 0.0, rowBottom: 80.0, joinsAbove: true, joinsBelow: true))
        XCTAssertEqual(shade.frame.minY, 0.0)
        XCTAssertEqual(shade.frame.maxY, 80.0)
        XCTAssertEqual(shade.imageFrame.minY, -chatMessageBubblelessShadeSeamOutset)
        XCTAssertEqual(shade.imageFrame.maxY, 80.0 + chatMessageBubblelessShadeSeamOutset)
    }

    func testAHeaderWidensTheShadeButDoesNotMakeOne() throws {
        let header = CGRect(x: 61.0, y: 5.0, width: 240.0, height: 20.0)
        let shade = try XCTUnwrap(chatMessageBubblelessShade(parts: [.widthOnly(header), .textLines(self.text)], rowTop: 0.0, rowBottom: 80.0, joinsAbove: false, joinsBelow: false))
        XCTAssertEqual(shade.frame.maxX, header.maxX + chatMessageBubblelessShadeInsets.right)
        XCTAssertNil(chatMessageBubblelessShade(parts: [.widthOnly(header)], rowTop: 0.0, rowBottom: 80.0, joinsAbove: false, joinsBelow: false))
        XCTAssertNil(chatMessageBubblelessShade(parts: [], rowTop: 0.0, rowBottom: 80.0, joinsAbove: true, joinsBelow: true))
    }

    func testCoverageIsFullInsideAndGoneOutside() {
        let size = CGSize(width: 200.0, height: 100.0)
        let middle = chatMessageBubblelessShadeCoverage(point: CGPoint(x: 100.0, y: 50.0), size: size, strength: 0.65, joinsAbove: false, joinsBelow: false)
        XCTAssertEqual(middle, 1.0, accuracy: 0.001)
        for point in [CGPoint(x: -8.0, y: 50.0), CGPoint(x: 208.0, y: 50.0), CGPoint(x: 100.0, y: -8.0), CGPoint(x: 0.0, y: 0.0), CGPoint(x: 200.0, y: 108.0)] {
            XCTAssertLessThan(chatMessageBubblelessShadeCoverage(point: point, size: size, strength: 0.65, joinsAbove: false, joinsBelow: false), 0.06)
        }
    }

    func testTheSeamOfTwoMessagesKeepsTheStrength() {
        let size = CGSize(width: 200.0, height: 100.0)
        for strength in stride(from: CGFloat(0.1), through: 0.95, by: 0.05) {
            for offset in stride(from: CGFloat(-chatMessageBubblelessShadeSeamOutset), through: chatMessageBubblelessShadeSeamOutset, by: 0.5) {
                let upper = strength * chatMessageBubblelessShadeCoverage(point: CGPoint(x: 100.0, y: size.height + offset), size: size, strength: strength, joinsAbove: false, joinsBelow: true)
                let lower = strength * chatMessageBubblelessShadeCoverage(point: CGPoint(x: 100.0, y: offset), size: size, strength: strength, joinsAbove: true, joinsBelow: false)
                let combined = 1.0 - (1.0 - upper) * (1.0 - lower)
                XCTAssertEqual(combined, strength, accuracy: 0.1, "\(strength) at \(offset)")
            }
        }
    }

    func testTheCapsFitAOneLineRow() throws {
        let rowHeight: CGFloat = 26.0
        for (joinsAbove, joinsBelow) in [(true, true), (true, false), (false, true)] {
            let row = CGRect(x: 61.0, y: 3.0, width: 60.0, height: 20.0)
            let shade = try XCTUnwrap(chatMessageBubblelessShade(parts: [.textLines(row)], rowTop: 0.0, rowBottom: rowHeight, joinsAbove: joinsAbove, joinsBelow: joinsBelow))
            let caps = chatMessageBubblelessShadeCapInsets(joinsAbove: joinsAbove, joinsBelow: joinsBelow)
            XCTAssertLessThanOrEqual(caps.top + caps.bottom, shade.imageFrame.height)
            XCTAssertLessThanOrEqual(caps.left + caps.right, shade.imageFrame.width)
        }
    }

    func testTheDeletedMarkBelongsToTheShade() throws {
        let inline = CGRect(x: 61.0, y: 70.0, width: 240.0, height: 0.0)
        let wrapped = CGRect(x: 61.0, y: 70.0, width: 60.0, height: 16.0)
        let beside = try XCTUnwrap(chatMessageBubblelessShade(parts: [.textLines(self.text), chatMessageBubblelessStatusLiftPart(inline)], rowTop: 0.0, rowBottom: 90.0, joinsAbove: false, joinsBelow: false))
        XCTAssertEqual(beside.frame.maxX, inline.maxX + chatMessageBubblelessShadeInsets.right)
        XCTAssertEqual(beside.frame.maxY, self.text.maxY + chatMessageBubblelessShadeInsets.bottom)
        let below = try XCTUnwrap(chatMessageBubblelessShade(parts: [.textLines(self.text), chatMessageBubblelessStatusLiftPart(wrapped)], rowTop: 0.0, rowBottom: 90.0, joinsAbove: false, joinsBelow: false))
        XCTAssertEqual(below.frame.maxY, wrapped.maxY + chatMessageBubblelessShadeInsets.bottom)
    }

    func testNoStrengthDrawsNothing() {
        XCTAssertNil(chatMessageBubblelessShadeImage(color: UIColor(white: 0.0, alpha: 0.0), joinsAbove: false, joinsBelow: false))
        XCTAssertNotNil(chatMessageBubblelessShadeImage(color: UIColor(white: 0.0, alpha: 0.65), joinsAbove: true, joinsBelow: false))
        XCTAssertEqual(chatMessageBubblelessShadeSeamOverlap(strength: 0.0), 0.0)
    }

    func testReplyHookPathStartsBelowAndEndsAtTheLine() {
        let size = CGSize(width: 20.0, height: 14.0)
        let path = chatMessageBubblelessReplyHookPath(size: size, radius: 8.0)
        XCTAssertEqual(path.currentPoint, CGPoint(x: 20.0, y: 0.0))
        XCTAssertEqual(path.boundingBoxOfPath.width, 20.0, accuracy: 0.01)
        XCTAssertEqual(path.boundingBoxOfPath.height, 14.0, accuracy: 0.01)
        XCTAssertFalse(path.contains(CGPoint(x: 0.5, y: 0.5)))
    }

    func testReplyHookColorFollowsTheThemeAndTheWallpaper() {
        XCTAssertNotEqual(chatMessageBubblelessReplyHookColor(dark: true, onWallpaper: false), chatMessageBubblelessReplyHookColor(dark: false, onWallpaper: false))
        XCTAssertEqual(chatMessageBubblelessReplyHookColor(dark: true, onWallpaper: true), UIColor(white: 1.0, alpha: 0.45))
        XCTAssertEqual(chatMessageBubblelessReplyHookColor(dark: false, onWallpaper: true), UIColor(white: 0.0, alpha: 0.35))
    }

    func testAReplyStartsItsOwnRun() {
        let first = makeMessage(stableId: 1, peer: self.group, author: self.userA, timestamp: 1000)
        let answer = makeMessage(stableId: 2, peer: self.group, author: self.userA, timestamp: 1010, attributes: [self.reply()])
        let after = makeMessage(stableId: 3, peer: self.group, author: self.userA, timestamp: 1020)
        func fingerprint(_ message: Message) -> ChatMessageMergeFingerprint {
            return ChatMessageMergeFingerprint(message: message, accountPeerId: accountPeerIdForTests, bubbleless: true)
        }
        XCTAssertTrue(chatMessageBubblelessRepliesOutsideThread(answer, isChannelPostThread: false))
        XCTAssertFalse(chatMessageBubblelessRepliesOutsideThread(first, isChannelPostThread: false))
        XCTAssertTrue(fingerprint(answer).bubblelessStartsRun)
        XCTAssertFalse(fingerprint(after).bubblelessStartsRun)
        XCTAssertEqual(chatMessageBubblelessMerge(upper: fingerprint(first), lower: fingerprint(answer)), .none)
        XCTAssertNotEqual(chatMessageBubblelessMerge(upper: fingerprint(answer), lower: fingerprint(after)), .none)
        let own = makeMessage(stableId: 4, peer: self.group, author: self.userA, timestamp: 1030, isOutgoing: true, attributes: [self.reply()])
        XCTAssertFalse(fingerprint(own).bubblelessStartsRun)
        XCTAssertFalse(ChatMessageMergeFingerprint(message: answer, accountPeerId: accountPeerIdForTests).bubblelessStartsRun)
    }

    func testOnlyMessagesWithTextAreaDrawAShade() {
        let message = makeMessage(peer: self.group, author: self.userA)
        let own = makeMessage(peer: self.group, author: self.userA, isOutgoing: true)
        let service = makeMessage(peer: self.group, author: self.userA, media: [TelegramMediaAction(action: .groupCreated(title: "G"))])
        let dice = makeMessage(peer: self.group, author: self.userA, media: [TelegramMediaDice(emoji: "🎲", value: 1)])
        func drawsShade(_ message: Message, bubbleless: Bool = true, showsLargeEmoji: Bool = false) -> Bool {
            return ChatMessageMergeFingerprint(message: message, accountPeerId: accountPeerIdForTests, bubbleless: bubbleless, showsLargeEmoji: showsLargeEmoji).bubblelessDrawsShade
        }
        XCTAssertTrue(drawsShade(message))
        XCTAssertFalse(drawsShade(message, bubbleless: false))
        XCTAssertFalse(drawsShade(message, showsLargeEmoji: true))
        XCTAssertFalse(drawsShade(own))
        XCTAssertFalse(drawsShade(service))
        XCTAssertFalse(drawsShade(dice))
    }
}
