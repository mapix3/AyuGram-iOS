import Foundation

@main
enum AyuGramChatImportTests {
    static var checks = 0

    static func check(_ condition: Bool, _ text: String) {
        self.checks += 1
        guard condition else {
            print("FAIL " + text)
            exit(1)
        }
    }

    static func parse(_ text: String, files: Set<String> = []) -> AyuGramChatImportText {
        return AyuGramChatImportText(text, files: files, timeZone: TimeZone(identifier: "UTC")!)
    }

    static func time(_ year: Int, _ month: Int, _ day: Int, _ hour: Int, _ minute: Int, _ second: Int = 0) -> Int32 {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC")!
        return Int32(calendar.date(from: DateComponents(year: year, month: month, day: day, hour: hour, minute: minute, second: second))!.timeIntervalSince1970)
    }

    static func main() {
        var chat = self.parse("[25.12.2025, 10:00:01] Оля: \u{200E}Messages and calls are end-to-end encrypted. No one outside of this chat can read them.\r\n[25.12.2025, 10:00:02] Оля: Привет\r\n[25.12.2025, 10:01:00] Сеня: строка один\r\n\r\nстрока два\r\n\u{200E}[25.12.2025, 10:02:00] Оля: \u{200E}<attached: 00000004-PHOTO-2025-12-25-10-02-00.jpg>\r\n")
        self.check(chat.messages.count == 3 && chat.messages[0].text == "Привет" && chat.messages[0].timestamp == self.time(2025, 12, 25, 10, 0, 2), "bracket format")
        self.check(chat.messages[1].text == "строка один\n\nстрока два" && chat.messages[1].author == "Сеня", "several lines with an empty one")
        self.check(chat.messages[2].attachmentName == "00000004-PHOTO-2025-12-25-10-02-00.jpg" && chat.messages[2].text.isEmpty, "attachment")
        self.check(chat.authors == ["Оля", "Сеня"], "authors by the number of messages")
        self.check(chat.own(ownNames: ["сеня"], peerNames: []) == .known("Сеня"), "own name")
        self.check(chat.own(ownNames: ["Semen"], peerNames: ["Оля"]) == .known("Сеня"), "the other one when the peer is known")
        self.check(chat.own(ownNames: ["Semen"], peerNames: ["Olya"]) == .ambiguous, "unknown names are asked about")

        chat = self.parse("12/25/25, 9:05 PM - Messages and calls are end-to-end encrypted.\n12/25/25, 9:05 PM - John: hi\n12/25/25, 12:10 AM - John: IMG-1.jpg (file attached)\ncaption\n12/26/25, 9:07 PM - John added Kate\nstill service\n12/26/25, 9:08\u{202F}PM - Kate: 🙂")
        self.check(chat.messages.count == 3 && chat.messages[0].timestamp == self.time(2025, 12, 25, 21, 5), "month first is recognised")
        self.check(chat.messages[1].attachmentName == "IMG-1.jpg" && chat.messages[1].text == "caption", "android attachment with a caption")
        self.check(chat.messages[1].timestamp == chat.messages[0].timestamp, "time does not go back")
        self.check(chat.messages[2].author == "Kate" && chat.messages[2].text == "🙂" && !chat.messages[1].text.contains("added"), "service lines are left out")

        chat = self.parse("1/2/25, 10:00 - A: one\n1/3/25, 10:00 - B: two\n2/1/25, 10:00 - A: three")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 1, 2, 10, 0), self.time(2025, 1, 3, 10, 0), self.time(2025, 2, 1, 10, 0)], "order is taken from the sequence of dates")
        chat = self.parse("1/2/25, 10:00 - A: one\n2/2/25, 10:00 - B: two\n1/3/25, 10:00 - A: three")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 2, 1, 10, 0), self.time(2025, 2, 2, 10, 0), self.time(2025, 3, 1, 10, 0)], "day first is recognised the same way")
        chat = self.parse("[2025-12-25, 10:00:00] A: one\n[2025/12/26 7.05] B: two")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 12, 25, 10, 0), self.time(2025, 12, 26, 7, 5)], "year first")

        chat = self.parse("[1.1.25, 10:00:00] A: \u{200E}<прикріплено: f.pdf>\n[1.1.25, 10:00:00] A: d.mp4 (datei angehängt)\n[1.1.25, 10:00:00] A: <note: hello>\n[1.1.25, 10:00:00] A: see x (maybe)", files: ["f.pdf", "d.mp4"])
        self.check(chat.messages.map { $0.attachmentName } == ["f.pdf", "d.mp4", nil, nil] && chat.messages[2].text == "<note: hello>", "attachments in any language when the file is there")

        chat = self.parse("[1.1.25, 10:00:00] A: a: b\n[1.1.25, 10:00:00] ~ B: c\n[1.1.25, 10:00:00] C: d")
        self.check(chat.messages[0].text == "a: b" && chat.match(["b"]) == "~ B", "colon in the text and an unsaved name")
        self.check(self.parse("[1.1.25, 10:00:00] \u{202A}+1 (202) 555-01-00\u{202C}: c\n[1.1.25, 10:00:00] C: d").own(ownNames: [], peerNames: ["+12025550100"]) == .known("C"), "phone number instead of a name")
        self.check(chat.own(ownNames: [], peerNames: ["A"]) == .ambiguous, "three people are always asked about")
        chat = self.parse("[25.12.2025, 10:00:01] A: look\n12/24/25, 9:05 PM - B: pasted\n[25.12.2025, 10:01:00] A: yes")
        self.check(chat.messages.count == 2 && chat.messages[0].text == "look\n12/24/25, 9:05 PM - B: pasted" && chat.authors == ["A"], "a pasted line of the other format stays text")
        chat = self.parse("25.12.2025, 10:00 - A: look\n[24.12.2025, 9:05:00] B: pasted\n25.12.2025, 10:01 - A: yes")
        self.check(chat.messages.count == 2 && chat.messages[0].text == "look\n[24.12.2025, 9:05:00] B: pasted", "the same in an Android file")
        chat = self.parse("[25.12.2025, 10:00:01] A: look\n2025-12-24, 21:05 - B added C\n[25.12.2025, 10:01:00] A: yes")
        self.check(chat.messages.count == 2 && chat.messages[0].text.hasSuffix("B added C"), "a pasted service line stays text")

        chat = self.parse("[1.1.25, 10:00:00] A: Resume-2025.pdf • \u{200E}2 pages \u{200E}<attached: 00000047-Resume-2025.pdf>\n[1.1.25, 10:01:00] A: Some file.txt \u{200E}<attached: 00000046-Some file.txt>\n[1.1.25, 10:02:00] A: my caption \u{200E}<attached: 00000048-PHOTO.jpg>")
        self.check(chat.messages.map { $0.attachmentName } == ["00000047-Resume-2025.pdf", "00000046-Some file.txt", "00000048-PHOTO.jpg"], "documents with the name in front")
        self.check(chat.messages.map { $0.text } == ["", "", "my caption"], "the file name is not a caption: \(chat.messages.map { $0.text })")

        chat = self.parse("[1.1.25, 10:00:00] Sam: a\n[1.1.25, 10:01:00] Kate: b")
        self.check(chat.own(ownNames: ["Sam"], peerNames: ["sam"]) == .ambiguous, "both sides have the same name")

        chat = self.parse("3/4/25, 9:05 PM - A: one\n3/5/25, 9:05 PM - B: two\n3/7/25, 9:05 PM - A: three")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 3, 4, 21, 5), self.time(2025, 3, 5, 21, 5), self.time(2025, 3, 7, 21, 5)], "a short American chat")
        chat = self.parse("1/3/25, 10:00 - A: one\n2/3/25, 10:00 - B: two\n4/3/25, 10:00 - A: three")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 3, 1, 10, 0), self.time(2025, 3, 2, 10, 0), self.time(2025, 3, 4, 10, 0)], "a short European chat")

        chat = self.parse("[02.01.25, 10:00:00] A: one\n[03.05.25, 11:00:00] B: two")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 1, 2, 10, 0), self.time(2025, 5, 3, 11, 0)], "dates with dots are never month first")
        chat = self.parse("10/10/2025, 10:00 - A: one\n05/12/2025, 11:00 - B: two")
        self.check(chat.messages.map { $0.timestamp } == [self.time(2025, 10, 10, 10, 0), self.time(2025, 12, 5, 11, 0)], "padded dates are day first")

        for separator in ["\u{2028}", "\r", "\u{85}", "\u{0B}", "\u{0C}"] {
            chat = self.parse("[1.1.25, 10:00:00] A: one\(separator)two\n[1.1.25, 10:01:00] B: three")
            self.check(chat.messages.count == 2 && chat.messages[0].text == "one\(separator)two", "separator \(separator.unicodeScalars.first!.value) inside a message")
        }
        for text in ["", "hello", "[LINE] Chat history with A\n10:00\tA\thello", "99/99/99, 10:00 - A: x", "[1.1.25, 55:00:00] A: x"] {
            self.check(self.parse(text).messages.isEmpty, "not a chat: \(text)")
        }
        print("ok, \(self.checks) checks")
    }
}
