import XCTest
import UIKit
import Display
import ChatMessageItemCommon

// The bubble-free numbers, each in one place (spec 6.5): the column, the layout constants, the lead and the vertical
// rhythm. Values from the reference patch.
final class ChatMessageBubblelessMetricsTests: XCTestCase {
    // compactInset 36, compactWidthBoundary 500, freeMaximumFillFactor 0.85.
    private let compactFill = ChatMessageItemLayoutConstants.compact.bubble.maximumWidthFill

    private func column(baseWidth: CGFloat, hasAvatarColumn: Bool, inSelection: Bool = false) -> (originX: CGFloat, width: CGFloat) {
        return chatMessageBubblelessColumn(baseWidth: baseWidth, leftInset: 0.0, hasAvatarColumn: hasAvatarColumn, inSelection: inSelection, deliveryFailedInset: 0.0, hasSideButtons: false, widthFill: self.compactFill)
    }

    func testColumnStartsPastTheAvatar() {
        XCTAssertEqual(self.column(baseWidth: 402.0, hasAvatarColumn: true).originX, 61.0)
        XCTAssertEqual(self.column(baseWidth: 402.0, hasAvatarColumn: false).originX, 16.0)
        XCTAssertEqual(chatMessageBubblelessColumn(baseWidth: 402.0, leftInset: 20.0, hasAvatarColumn: true, inSelection: false, deliveryFailedInset: 0.0, hasSideButtons: false, widthFill: self.compactFill).originX, 81.0)
    }

    func testColumnIsUncappedOnPhones() {
        XCTAssertEqual(self.column(baseWidth: 402.0, hasAvatarColumn: true).width, 325.0)
        XCTAssertEqual(self.column(baseWidth: 402.0, hasAvatarColumn: false).width, 370.0)
    }

    func testColumnIsCappedOnWideScreens() {
        XCTAssertEqual(self.column(baseWidth: 874.0, hasAvatarColumn: true).width, floor(874.0 * 0.85))
    }

    func testSelectionTakesTheCheckmarkRoom() {
        let plain = self.column(baseWidth: 402.0, hasAvatarColumn: true)
        let selecting = self.column(baseWidth: 402.0, hasAvatarColumn: true, inSelection: true)
        XCTAssertEqual(selecting.width, plain.width - 42.0)
        XCTAssertEqual(selecting.originX, plain.originX)
    }

    func testFlatMessagesLoseTheirInsets() {
        let constants = chatMessageBubblelessLayoutConstants(ChatMessageItemLayoutConstants.compact, mainRadius: 16.0, isCard: false)
        XCTAssertEqual(constants.bubble.contentInsets.left, 0.0)
        XCTAssertEqual(constants.bubble.contentInsets.right, 0.0)
        XCTAssertEqual(constants.text.bubbleInsets.left, 0.0)
        XCTAssertEqual(constants.text.bubbleInsets.right, 0.0)
        XCTAssertEqual(constants.text.bubbleInsets.bottom, 3.0 - UIScreenPixel)
        XCTAssertEqual(constants.text.bubbleInsets.top, ChatMessageItemLayoutConstants.compact.text.bubbleInsets.top)
        XCTAssertEqual(constants.image.bubbleInsets, .zero)
        XCTAssertEqual(constants.file.bubbleInsets.left, 0.0)
        XCTAssertEqual(constants.image.defaultCornerRadius, 16.0)
    }

    func testCardsKeepTheirInsets() {
        let original = ChatMessageItemLayoutConstants.compact
        let constants = chatMessageBubblelessLayoutConstants(original, mainRadius: 16.0, isCard: true)
        XCTAssertEqual(constants.bubble.contentInsets, original.bubble.contentInsets)
        XCTAssertEqual(constants.text.bubbleInsets, original.text.bubbleInsets)
        XCTAssertEqual(constants.image.bubbleInsets, original.image.bubbleInsets)
        XCTAssertEqual(constants.file.bubbleInsets, original.file.bubbleInsets)
        XCTAssertEqual(constants.image.defaultCornerRadius, original.image.defaultCornerRadius)
    }

    func testLeadCentersBetweenCapLineAndFirstBaseline() {
        let nameFont = Font.semibold(chatMessageBubblelessHeaderNameFontSize(baseDisplaySize: 17.0))
        let textFont = Font.regular(17.0)
        let nameHeight: CGFloat = 18.0
        let capTop = nameFont.ascender - nameFont.capHeight
        let firstBaseline = nameHeight + 1.0 + UIScreenPixel + textFont.ascender
        XCTAssertEqual(chatMessageBubblelessLeadCenterY(nameFont: nameFont, firstLineFont: textFont, nameHeight: nameHeight), floorToScreenPixels((capTop + firstBaseline) * 0.5))
    }

    func testAvatarHeaderKeepsItsSizeInBubbles() {
        XCTAssertEqual(chatMessageAvatarHeaderMetrics(bubbleMode: true).inset, 7.0)
        XCTAssertEqual(chatMessageAvatarHeaderMetrics(bubbleMode: true).size, 34.0)
        XCTAssertEqual(chatMessageAvatarHeaderMetrics(bubbleMode: false).inset, 8.0)
        XCTAssertEqual(chatMessageAvatarHeaderMetrics(bubbleMode: false).size, 40.0)
    }

    func testHeaderFonts() {
        XCTAssertEqual(chatMessageBubblelessHeaderNameFontSize(baseDisplaySize: 17.0), 15.0)
        XCTAssertEqual(chatMessageBubblelessHeaderTimeFontSize(baseDisplaySize: 17.0), 13.0)
        XCTAssertEqual(chatMessageBubblelessReplyLineHeight(fontLineHeight: 18.0), 22.0)
        XCTAssertEqual(chatMessageBubblelessReplyLineHeight(fontLineHeight: 26.3), 29.0)
    }

    func testReplyHookRunsFromTheAvatarToTheLine() {
        let line = CGRect(x: 61.0, y: 10.0, width: 200.0, height: 22.0)
        let hook = chatMessageBubblelessReplyHook(lineFrame: line, avatarMinX: 8.0, avatarTop: 37.0)
        XCTAssertEqual(hook?.frame, CGRect(x: 28.0, y: 21.0, width: 27.0, height: 11.0))
        XCTAssertEqual(hook?.radius, 8.0)
        XCTAssertNil(chatMessageBubblelessReplyHook(lineFrame: line, avatarMinX: 8.0, avatarTop: 22.0))
        XCTAssertNil(chatMessageBubblelessReplyHook(lineFrame: CGRect(x: 16.0, y: 10.0, width: 200.0, height: 22.0), avatarMinX: 8.0, avatarTop: 37.0))
    }

    private func rhythm(_ style: ChatMessageBubbleStyle, incoming: Bool = true, mergedTop: Bool = false, mergedBottom: Bool = false, hasDateAbove: Bool = false, hasBubbleAbove: Bool = false, hasBubbleBelow: Bool = false, hasHeader: Bool = false, firstBlock: ChatMessageBubblelessBlockKind? = .text, lastBlock: ChatMessageBubblelessBlockKind? = .text, hasButtonsOrReactionsBelow: Bool = false) -> (top: CGFloat, bottom: CGFloat) {
        return chatMessageBubblelessRhythm(style: style, incoming: incoming, mergedTop: mergedTop, mergedBottom: mergedBottom, hasDateAbove: hasDateAbove, hasBubbleAbove: hasBubbleAbove, hasBubbleBelow: hasBubbleBelow, hasHeader: hasHeader, firstBlock: firstBlock, lastBlock: lastBlock, hasButtonsOrReactionsBelow: hasButtonsOrReactionsBelow)
    }

    func testRhythmOfARunOfFlatMessages() {
        let unmerged = self.rhythm(.bubbleless)
        XCTAssertEqual(unmerged.top, 3.0)
        XCTAssertEqual(unmerged.bottom, 1.0)
        let merged = self.rhythm(.bubbleless, mergedTop: true, mergedBottom: true)
        XCTAssertEqual(merged.top, 0.0)
        XCTAssertEqual(merged.bottom, 0.0)
    }

    func testRhythmKeepsHalfABlockGapInsideARun() {
        XCTAssertEqual(self.rhythm(.bubbleless, mergedTop: true, firstBlock: .block).top, 4.0)
        XCTAssertEqual(self.rhythm(.bubbleless, mergedTop: true, hasHeader: true, firstBlock: .block).top, 0.0)
        XCTAssertEqual(self.rhythm(.bubblelessCard, mergedBottom: true, lastBlock: .block).bottom, 4.0)
        XCTAssertEqual(self.rhythm(.bubbleless, mergedBottom: true, lastBlock: .block, hasButtonsOrReactionsBelow: true).bottom, 0.0)
        XCTAssertEqual(self.rhythm(.bubbleless, mergedTop: true, firstBlock: .text).top, 0.0)
    }

    func testRhythmOfOutgoingUnderFlatMessages() {
        XCTAssertEqual(self.rhythm(.bubble, incoming: false).top, 6.0)
        XCTAssertEqual(self.rhythm(.bubble, incoming: false, hasBubbleAbove: true).top, 0.0)
        XCTAssertEqual(self.rhythm(.bubble, incoming: false, mergedTop: true).top, 1.0)
        XCTAssertEqual(self.rhythm(.bubble, incoming: false).bottom, 3.0)
        XCTAssertEqual(self.rhythm(.bubble, incoming: false, mergedBottom: true).bottom, 1.0)
        XCTAssertEqual(self.rhythm(.bubble, incoming: false, hasBubbleBelow: true).bottom, 0.0)
    }

    func testRhythmOfServiceMessages() {
        let underDate = self.rhythm(.bubblelessService, hasDateAbove: true)
        XCTAssertEqual(underDate.top, 3.0 + 5.0)
        XCTAssertEqual(underDate.bottom, 3.0 - 1.0)
        XCTAssertEqual(self.rhythm(.bubblelessService).top, 3.0 + 9.0)
        let merged = self.rhythm(.bubblelessService, mergedTop: true, mergedBottom: true, hasBubbleAbove: true, hasBubbleBelow: true)
        XCTAssertEqual(merged.top, 1.0 + 1.0)
        XCTAssertEqual(merged.bottom, 1.0 + 1.0)
    }
}
