import Foundation

struct AyuGramChatImportText: Equatable {
    struct Message: Equatable {
        let timestamp: Int32
        let author: String
        let text: String
        let attachmentName: String?
    }

    enum Own: Equatable {
        case known(String?)
        case ambiguous
    }

    let messages: [Message]
    let authors: [String]

    private static let date = "(\\d{1,4})[./-](\\d{1,2})[./-](\\d{1,4}),?\\s(\\d{1,2})[:.](\\d{2})(?:[:.](\\d{2}))?(?:\\s?([AaPp])\\.?\\s?[Mm]\\.?)?"
    private static let messagePatterns = ["^\\[" + date + "\\]\\s([^:]+?):\\s?(.*)\\z", "^" + date + "\\s-\\s([^:]+?):\\s(.*)\\z"].map { try! NSRegularExpression(pattern: $0, options: [.dotMatchesLineSeparators]) }
    private static let servicePatterns = ["^\\[" + date + "\\]\\s", "^" + date + "\\s-\\s"].map { try! NSRegularExpression(pattern: $0) }
    private static let attachedPattern = try! NSRegularExpression(pattern: "^(.*?)[\\u200E\\u200F\\s]*(<[^:<>]{1,40}: )([^<>]+)>$")
    private static let marks = CharacterSet(charactersIn: "\u{200E}\u{200F}\u{202A}\u{202C}\u{FEFF}")

    private struct Line {
        let style: Int
        let isMonthFirstLikely: Bool
        let isMonthFirstPossible: Bool
        let first: Int
        let second: Int
        let third: Int
        let hour: Int
        let minute: Int
        let second60: Int
        let author: String
        var text: String
    }

    private enum Order: CaseIterable {
        case dayMonthYear
        case monthDayYear
        case yearMonthDay

        func parts(_ line: Line) -> (year: Int, month: Int, day: Int) {
            switch self {
            case .dayMonthYear:
                return (line.third, line.second, line.first)
            case .monthDayYear:
                return (line.third, line.first, line.second)
            case .yearMonthDay:
                return (line.first, line.second, line.third)
            }
        }
    }

    init(_ text: String, files: Set<String> = [], timeZone: TimeZone = .current) {
        var lines: [Line] = []
        var isService = false
        for rawLine in text.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: "\n") {
            let line = rawLine.trimmingCharacters(in: AyuGramChatImportText.marks)
            let style = lines.first?.style
            if let parsed = AyuGramChatImportText.line(line, style: style) {
                lines.append(parsed)
                isService = false
            } else if AyuGramChatImportText.servicePatterns.enumerated().contains(where: { (style == nil || $0.offset == style) && $0.element.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)) != nil }) {
                isService = true
            } else if !isService, !lines.isEmpty {
                lines[lines.count - 1].text += "\n" + line
            }
        }
        if let first = lines.first, first.text.hasPrefix("\u{200E}") || first.text.contains("end-to-end encrypted"), AyuGramChatImportText.attachment(first.text, files: files) == nil {
            lines.removeFirst()
        }

        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let order = AyuGramChatImportText.order(lines, calendar: calendar, now: Int32(clamping: Int64(Date().timeIntervalSince1970)))
        var result: [Message] = []
        var counts: [String: Int] = [:]
        var lastTimestamp: Int32 = 0
        for line in lines {
            guard let timestamp = AyuGramChatImportText.timestamp(line, order: order, calendar: calendar) else {
                continue
            }
            lastTimestamp = max(lastTimestamp, timestamp)
            counts[line.author, default: 0] += 1
            if let attachment = AyuGramChatImportText.attachment(line.text, files: files) {
                result.append(Message(timestamp: lastTimestamp, author: line.author, text: attachment.text, attachmentName: attachment.name))
            } else {
                result.append(Message(timestamp: lastTimestamp, author: line.author, text: AyuGramChatImportText.clean(line.text), attachmentName: nil))
            }
        }
        self.messages = result
        self.authors = counts.sorted { $0.value != $1.value ? $0.value > $1.value : $0.key < $1.key }.map { $0.key }
    }

    func own(ownNames: [String], peerNames: [String]) -> Own {
        if let own = self.match(ownNames) {
            return own == self.match(peerNames) ? .ambiguous : .known(own)
        }
        if self.authors.count <= 2, let peer = self.match(peerNames) {
            return .known(self.authors.first(where: { $0 != peer }))
        }
        return .ambiguous
    }

    func match(_ names: [String]) -> String? {
        let names = Set(names.map { AyuGramChatImportText.fold($0) }.filter { !$0.isEmpty })
        let matching = self.authors.filter { names.contains(AyuGramChatImportText.fold($0)) }
        return matching.count == 1 ? matching[0] : nil
    }

    private static func fold(_ name: String) -> String {
        let name = name.trimmingCharacters(in: marks.union(.whitespaces).union(CharacterSet(charactersIn: "~")))
        if name.hasPrefix("+") {
            return "+" + name.filter { $0.isASCII && $0.isNumber }
        }
        return name.folding(options: [.caseInsensitive, .diacriticInsensitive, .widthInsensitive], locale: nil)
    }

    private static func clean(_ text: String) -> String {
        return text.trimmingCharacters(in: marks.union(.whitespacesAndNewlines))
    }

    private static func line(_ line: String, style: Int?) -> Line? {
        let range = NSRange(line.startIndex..., in: line)
        for (index, pattern) in messagePatterns.enumerated() where style == nil || index == style {
            guard let match = pattern.firstMatch(in: line, range: range) else {
                continue
            }
            func group(_ index: Int) -> String? {
                return Range(match.range(at: index), in: line).map { String(line[$0]) }
            }
            func number(_ index: Int) -> Int? {
                return group(index).flatMap { Int($0) }
            }
            guard let first = number(1), let second = number(2), let third = number(3), var hour = number(4), let minute = number(5), let author = group(8), let text = group(9), hour < 24, minute < 60 else {
                continue
            }
            if let half = group(7)?.lowercased() {
                if half == "p" && hour < 12 {
                    hour += 12
                } else if half == "a" && hour == 12 {
                    hour = 0
                }
            }
            let isUnpadded = line.first(where: { "./-".contains($0) }) == "/" && ![group(1), group(2)].contains(where: { $0?.hasPrefix("0") == true })
            let isMonthFirstLikely = isUnpadded && ["A", "P"].contains(group(7))
            let isMonthFirstPossible = isMonthFirstLikely || (isUnpadded && min(first, second) < 10)
            return Line(style: index, isMonthFirstLikely: isMonthFirstLikely, isMonthFirstPossible: isMonthFirstPossible, first: first, second: second, third: third, hour: hour, minute: minute, second60: min(59, number(6) ?? 0), author: author.trimmingCharacters(in: marks.union(.whitespaces)), text: text)
        }
        return nil
    }

    private static func order(_ lines: [Line], calendar: Calendar, now: Int32) -> Order {
        let years = lines.filter { $0.first > 31 }.count
        let days = lines.filter { (13 ... 31).contains($0.first) }.count
        let months = lines.filter { $0.second > 12 }.count
        if max(years, days, months) > 0 {
            return years >= max(days, months) ? .yearMonthDay : (days >= months ? .dayMonthYear : .monthDayYear)
        }
        func jumps(_ order: Order) -> Int {
            var result = 0
            var last = 0
            for line in lines {
                let parts = order.parts(line)
                let value = parts.year * 10000 + parts.month * 100 + parts.day
                if value < last {
                    result += 1
                }
                last = value
            }
            return result
        }
        func last(_ order: Order) -> Int32 {
            return lines.compactMap { timestamp($0, order: order, calendar: calendar) }.max() ?? 0
        }
        func span(_ order: Order) -> Int32 {
            let values = lines.compactMap { timestamp($0, order: order, calendar: calendar) }
            return (values.max() ?? 0) - (values.min() ?? 0)
        }
        let limit = now + 86400
        let candidates: [(order: Order, isLate: Bool, jumps: Int, span: Int32)] = [Order.dayMonthYear, .monthDayYear].map { ($0, last($0) > limit, jumps($0), span($0)) }
        let day = candidates[0], month = candidates[1]
        if day.isLate != month.isLate {
            return day.isLate ? .monthDayYear : .dayMonthYear
        }
        if day.jumps != month.jumps {
            return month.jumps < day.jumps ? .monthDayYear : .dayMonthYear
        }
        guard lines.contains(where: { $0.isMonthFirstPossible }) else {
            return .dayMonthYear
        }
        if day.span != month.span {
            return month.span < day.span ? .monthDayYear : .dayMonthYear
        }
        return lines.contains(where: { $0.isMonthFirstLikely }) ? .monthDayYear : .dayMonthYear
    }

    private static func timestamp(_ line: Line, order: Order, calendar: Calendar) -> Int32? {
        let parts = order.parts(line)
        guard (1 ... 12).contains(parts.month), (1 ... 31).contains(parts.day) else {
            return nil
        }
        let year = parts.year < 100 ? parts.year + 2000 : parts.year
        guard (1970 ... 2037).contains(year), let date = calendar.date(from: DateComponents(year: year, month: parts.month, day: parts.day, hour: line.hour, minute: line.minute, second: line.second60)) else {
            return nil
        }
        return Int32(clamping: Int64(date.timeIntervalSince1970))
    }

    private static func attachment(_ text: String, files: Set<String>) -> (name: String, text: String)? {
        let parts = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false).map(String.init)
        guard let head = parts.first.map({ clean($0) }) else {
            return nil
        }
        let rest = parts.count > 1 ? clean(parts[1]) : ""
        let range = NSRange(head.startIndex..., in: head)
        if let match = attachedPattern.firstMatch(in: head, range: range), let textRange = Range(match.range(at: 1), in: head), let markRange = Range(match.range(at: 2), in: head), let nameRange = Range(match.range(at: 3), in: head) {
            let name = String(head[nameRange])
            if files.contains(name) || head[markRange] == "<attached: " {
                let title = clean(String(head[textRange]))
                let isFileName = !title.isEmpty && title.components(separatedBy: " • ").first.map { name.hasSuffix($0) } == true
                return (name, clean((isFileName ? "" : title) + "\n" + rest))
            }
        }
        if head.hasSuffix(")"), let bracket = head.range(of: " (", options: .backwards) {
            let name = String(head[..<bracket.lowerBound])
            if files.contains(name) || [" (file attached)", " (файл прикреплён)", " (файл прикреплен)", " (файл добавлен)"].contains(String(head[bracket.lowerBound...])) {
                return (name, rest)
            }
        }
        return nil
    }
}
