import Foundation

public struct AyuSendingRule: Codable, Equatable {
    public var id: String
    public var source: String
    public var replacement: String
    public var wholeWord: Bool
    public var caseSensitive: Bool
    public var isRegex: Bool
    public var enabled: Bool

    public init(id: String = UUID().uuidString, source: String, replacement: String, wholeWord: Bool = true, caseSensitive: Bool = false, isRegex: Bool = false, enabled: Bool = true) {
        self.id = id
        self.source = source
        self.replacement = replacement
        self.wholeWord = wholeWord
        self.caseSensitive = caseSensitive
        self.isRegex = isRegex
        self.enabled = enabled
    }

    public var isValid: Bool {
        let trimmed = self.source.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            return false
        }
        if self.isRegex {
            return (try? NSRegularExpression(pattern: self.source, options: [])) != nil
        }
        return true
    }
}

public struct AyuSendingSettings: Codable, Equatable {
    public var wordReplacement: Bool = false
    public var rules: [AyuSendingRule] = []
    public var antiCaps: Bool = false
    public var capitalizeFirst: Bool = false
    public var tidySpaces: Bool = false
    public var hyperlink: Bool = false
    public var hyperlinkTargets: [String: Int64] = [:]
    public var hyperlinkTitles: [String: String] = [:]
    public var hyperlinkUsernames: [String: String] = [:]
    public var skipBots: Bool = true
    public var autoQuote: Bool = false
    public var autoQuoteSkipComments: Bool = true
    public var anonymousStickers: Bool = false
    public var withoutVia: Bool = false
    public var keepInlineCaption: Bool = true
    public var previewSample: String = ""

    public init() {
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let defaults = AyuSendingSettings()
        self.wordReplacement = (try? container.decode(Bool.self, forKey: .wordReplacement)) ?? defaults.wordReplacement
        self.rules = (try? container.decode([AyuSendingRule].self, forKey: .rules)) ?? defaults.rules
        self.antiCaps = (try? container.decode(Bool.self, forKey: .antiCaps)) ?? defaults.antiCaps
        self.capitalizeFirst = (try? container.decode(Bool.self, forKey: .capitalizeFirst)) ?? defaults.capitalizeFirst
        self.tidySpaces = (try? container.decode(Bool.self, forKey: .tidySpaces)) ?? defaults.tidySpaces
        self.hyperlink = (try? container.decode(Bool.self, forKey: .hyperlink)) ?? defaults.hyperlink
        self.hyperlinkTargets = (try? container.decode([String: Int64].self, forKey: .hyperlinkTargets)) ?? defaults.hyperlinkTargets
        self.hyperlinkTitles = (try? container.decode([String: String].self, forKey: .hyperlinkTitles)) ?? defaults.hyperlinkTitles
        self.hyperlinkUsernames = (try? container.decode([String: String].self, forKey: .hyperlinkUsernames)) ?? defaults.hyperlinkUsernames
        self.skipBots = (try? container.decode(Bool.self, forKey: .skipBots)) ?? defaults.skipBots
        self.autoQuote = (try? container.decode(Bool.self, forKey: .autoQuote)) ?? defaults.autoQuote
        self.autoQuoteSkipComments = (try? container.decode(Bool.self, forKey: .autoQuoteSkipComments)) ?? defaults.autoQuoteSkipComments
        self.anonymousStickers = (try? container.decode(Bool.self, forKey: .anonymousStickers)) ?? defaults.anonymousStickers
        self.withoutVia = (try? container.decode(Bool.self, forKey: .withoutVia)) ?? defaults.withoutVia
        self.keepInlineCaption = (try? container.decode(Bool.self, forKey: .keepInlineCaption)) ?? defaults.keepInlineCaption
        self.previewSample = (try? container.decode(String.self, forKey: .previewSample)) ?? defaults.previewSample
    }

    public var activeRules: [AyuSendingRule] {
        guard self.wordReplacement else {
            return []
        }
        return self.rules.filter { $0.enabled && $0.isValid }
    }

    public var transformsText: Bool {
        return !self.activeRules.isEmpty || self.antiCaps || self.capitalizeFirst || self.tidySpaces || (self.hyperlink && !self.hyperlinkTargets.isEmpty)
    }

    public func hyperlinkTarget(accountPeerId: Int64) -> Int64? {
        guard self.hyperlink else {
            return nil
        }
        return self.hyperlinkTargets["\(accountPeerId)"]
    }
}

public enum AyuGramSending {
    public static let didChange = Notification.Name("AyuGram.Sending.didChange")
    public static let storeKey = "ayuGram.sending.v1"
    private static let lock = NSLock()
    private static var cache: AyuSendingSettings?

    public static var settings: AyuSendingSettings {
        AyuGramSending.lock.lock()
        defer {
            AyuGramSending.lock.unlock()
        }
        if let cache = AyuGramSending.cache {
            return cache
        }
        var value = AyuSendingSettings()
        if let data = UserDefaults.standard.data(forKey: AyuGramSending.storeKey), let decoded = try? JSONDecoder().decode(AyuSendingSettings.self, from: data) {
            value = decoded
        }
        AyuGramSending.cache = value
        return value
    }

    public static func update(_ f: (inout AyuSendingSettings) -> Void) {
        AyuGramSending.lock.lock()
        var value = AyuGramSending.cache ?? {
            if let data = UserDefaults.standard.data(forKey: AyuGramSending.storeKey), let decoded = try? JSONDecoder().decode(AyuSendingSettings.self, from: data) {
                return decoded
            }
            return AyuSendingSettings()
        }()
        let previous = value
        f(&value)
        if value == previous {
            AyuGramSending.lock.unlock()
            return
        }
        AyuGramSending.cache = value
        if let data = try? JSONEncoder().encode(value) {
            UserDefaults.standard.set(data, forKey: AyuGramSending.storeKey)
        }
        AyuGramSending.lock.unlock()
        NotificationCenter.default.post(name: AyuGramSending.didChange, object: nil)
    }

    public static func reloadFromStore() {
        AyuGramSending.lock.lock()
        AyuGramSending.cache = nil
        AyuGramSending.lock.unlock()
        NotificationCenter.default.post(name: AyuGramSending.didChange, object: nil)
    }
}

public struct AyuSendingEntity: Equatable {
    public var range: Range<Int>
    public var isProtected: Bool
    public var excludesOverlay: Bool
    public var tag: Int

    public static let addedOverlay: Int = -1

    public init(range: Range<Int>, isProtected: Bool, excludesOverlay: Bool, tag: Int) {
        self.range = range
        self.isProtected = isProtected
        self.excludesOverlay = excludesOverlay
        self.tag = tag
    }
}

public struct AyuSendingEdit: Equatable {
    public let range: Range<Int>
    public let replacement: String

    public init(range: Range<Int>, replacement: String) {
        self.range = range
        self.replacement = replacement
    }
}

public struct AyuSendingText: Equatable {
    public var text: String
    public var entities: [AyuSendingEntity]

    public init(text: String, entities: [AyuSendingEntity]) {
        self.text = text
        self.entities = entities
    }

    public var utf16Count: Int {
        return self.text.utf16.count
    }

    public func applying(_ edits: [AyuSendingEdit]) -> AyuSendingText {
        let length = self.utf16Count
        var sorted = edits.filter { $0.range.lowerBound >= 0 && $0.range.upperBound <= length }
        sorted.sort(by: { lhs, rhs in
            if lhs.range.lowerBound != rhs.range.lowerBound {
                return lhs.range.lowerBound < rhs.range.lowerBound
            }
            return lhs.range.upperBound < rhs.range.upperBound
        })
        var accepted: [AyuSendingEdit] = []
        var lastEnd = 0
        for edit in sorted {
            if edit.range.lowerBound < lastEnd {
                continue
            }
            if self.substring(edit.range) == edit.replacement {
                continue
            }
            accepted.append(edit)
            lastEnd = edit.range.upperBound
        }
        if accepted.isEmpty {
            return self
        }
        let source = Array(self.text.utf16)
        var result: [UInt16] = []
        result.reserveCapacity(source.count + 16)
        var mapped: [(old: Range<Int>, new: Range<Int>)] = []
        var cursor = 0
        for edit in accepted {
            if cursor < edit.range.lowerBound {
                result.append(contentsOf: source[cursor ..< edit.range.lowerBound])
            }
            let newStart = result.count
            result.append(contentsOf: Array(edit.replacement.utf16))
            mapped.append((old: edit.range, new: newStart ..< result.count))
            cursor = edit.range.upperBound
        }
        if cursor < source.count {
            result.append(contentsOf: source[cursor ..< source.count])
        }
        func map(_ position: Int, isStart: Bool) -> Int {
            var delta = 0
            for item in mapped {
                let old = item.old
                let change = item.new.count - old.count
                if old.upperBound < position {
                    delta += change
                } else if old.upperBound == position {
                    if old.isEmpty {
                        if isStart {
                            delta += change
                        }
                    } else {
                        delta += change
                    }
                } else if old.lowerBound < position {
                    return isStart ? item.new.lowerBound : item.new.upperBound
                } else {
                    break
                }
            }
            return position + delta
        }
        var entities: [AyuSendingEntity] = []
        for entity in self.entities {
            let start = map(entity.range.lowerBound, isStart: true)
            let end = map(entity.range.upperBound, isStart: false)
            if end > start {
                var updated = entity
                updated.range = start ..< end
                entities.append(updated)
            }
        }
        return AyuSendingText(text: String(decoding: result, as: UTF16.self), entities: entities)
    }

    public func substring(_ range: Range<Int>) -> String {
        let utf16 = self.text.utf16
        guard range.lowerBound >= 0, range.upperBound <= utf16.count, !range.isEmpty else {
            return ""
        }
        let start = utf16.index(utf16.startIndex, offsetBy: range.lowerBound)
        let end = utf16.index(start, offsetBy: range.count)
        return String(utf16[start ..< end]) ?? ""
    }
}

public struct AyuSendingContext: Equatable {
    public var isBot: Bool
    public var isSavedMessages: Bool
    public var hasHyperlinkTarget: Bool

    public init(isBot: Bool, isSavedMessages: Bool, hasHyperlinkTarget: Bool) {
        self.isBot = isBot
        self.isSavedMessages = isSavedMessages
        self.hasHyperlinkTarget = hasHyperlinkTarget
    }
}

public enum AyuSendingPipeline {
    public static func run(_ input: AyuSendingText, settings: AyuSendingSettings, context: AyuSendingContext) -> AyuSendingText {
        if input.text.isEmpty {
            return input
        }
        if context.isBot && settings.skipBots {
            return input
        }
        let isCommand = input.text.hasPrefix("/")
        var current = input
        let rules = settings.activeRules
        if !rules.isEmpty {
            current = current.applying(AyuSendingReplacement.edits(current.text, rules: rules, protected: AyuSendingProtected.compute(current)))
        }
        if settings.tidySpaces {
            let tidied = current.applying(AyuSendingTidy.edits(current.text, protected: AyuSendingProtected.compute(current)))
            if !tidied.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                current = tidied
            }
        }
        if settings.antiCaps && !isCommand {
            current = current.applying(AyuSendingAntiCaps.edits(current.text, protected: AyuSendingProtected.compute(current)))
        }
        if settings.capitalizeFirst && !isCommand {
            current = current.applying(AyuSendingCapitalize.edits(current.text, protected: AyuSendingProtected.compute(current)))
        }
        if settings.hyperlink && context.hasHyperlinkTarget && !isCommand && !context.isSavedMessages {
            current = AyuSendingHyperlink.apply(current)
        }
        return current
    }
}

public enum AyuSendingProtected {
    private static let expressions: [NSRegularExpression] = {
        let patterns = [
            "(?i)\\b(?:https?://|tg://|www\\.)[^\\s]+",
            "(?i)(?<![\\p{L}\\p{N}_@])(?:[\\p{L}\\p{N}](?:[\\p{L}\\p{N}-]{0,61}[\\p{L}\\p{N}])?\\.)+(?:[a-z]{2,24}|рф|бел|укр|срб|мкд|қаз)\\b(?:[/?#][^\\s]*)?",
            "[\\p{L}\\p{N}._%+-]+@[\\p{L}\\p{N}-]+(?:\\.[\\p{L}\\p{N}-]+)+",
            "(?<![\\p{L}\\p{N}_@])@[A-Za-z0-9_]{3,32}",
            "(?<![\\p{L}\\p{N}_/])/[A-Za-z0-9_]{1,64}(?:@[A-Za-z0-9_]{3,32})?",
            "(?<![\\p{L}\\p{N}_#])#[\\p{L}\\p{N}_]+",
            "(?<![\\p{L}\\p{N}_$])\\$[A-Z]{1,8}\\b"
        ]
        return patterns.compactMap { try? NSRegularExpression(pattern: $0, options: []) }
    }()

    public static func compute(_ text: AyuSendingText) -> [Range<Int>] {
        var result: [Range<Int>] = []
        for entity in text.entities where entity.isProtected {
            result.append(entity.range)
        }
        let string = text.text as NSString
        let fullRange = NSRange(location: 0, length: string.length)
        for expression in AyuSendingProtected.expressions {
            for match in expression.matches(in: text.text, options: [], range: fullRange) where match.range.location != NSNotFound && match.range.length > 0 {
                result.append(match.range.location ..< (match.range.location + match.range.length))
            }
        }
        return AyuSendingProtected.merged(result)
    }

    static func merged(_ ranges: [Range<Int>]) -> [Range<Int>] {
        let sorted = ranges.sorted(by: { $0.lowerBound < $1.lowerBound })
        var result: [Range<Int>] = []
        for range in sorted {
            if let last = result.last, range.lowerBound <= last.upperBound {
                result[result.count - 1] = last.lowerBound ..< max(last.upperBound, range.upperBound)
            } else {
                result.append(range)
            }
        }
        return result
    }

    public static func intersects(_ range: Range<Int>, _ protected: [Range<Int>]) -> Bool {
        for item in protected {
            if item.lowerBound >= range.upperBound {
                break
            }
            if item.overlaps(range) {
                return true
            }
        }
        return false
    }
}

struct AyuSendingCharacters {
    struct Item {
        let character: Character
        let range: Range<Int>
    }

    static func items(_ text: String) -> [Item] {
        var result: [Item] = []
        var offset = 0
        for character in text {
            let length = character.utf16.count
            result.append(Item(character: character, range: offset ..< (offset + length)))
            offset += length
        }
        return result
    }
}

enum AyuSendingReplacement {
    private struct Match {
        let range: Range<Int>
        let replacement: String
    }

    static func isWordCharacter(_ unit: UInt16) -> Bool {
        guard let scalar = Unicode.Scalar(unit) else {
            return false
        }
        return CharacterSet.alphanumerics.contains(scalar) || scalar == "_"
    }

    static func edits(_ text: String, rules: [AyuSendingRule], protected: [Range<Int>]) -> [AyuSendingEdit] {
        let string = text as NSString
        let units = Array(text.utf16)
        var matches: [Match] = []
        for rule in rules {
            if rule.isRegex {
                var options: NSRegularExpression.Options = []
                if !rule.caseSensitive {
                    options.insert(.caseInsensitive)
                }
                guard let expression = try? NSRegularExpression(pattern: rule.source, options: options) else {
                    continue
                }
                for found in expression.matches(in: text, options: [], range: NSRange(location: 0, length: string.length)) {
                    guard found.range.location != NSNotFound, found.range.length > 0 else {
                        continue
                    }
                    let range = found.range.location ..< (found.range.location + found.range.length)
                    if rule.wholeWord && !AyuSendingReplacement.isWholeWord(range, units: units) {
                        continue
                    }
                    if AyuSendingProtected.intersects(range, protected) {
                        continue
                    }
                    let replacement = expression.replacementString(for: found, in: text, offset: 0, template: rule.replacement)
                    matches.append(Match(range: range, replacement: replacement))
                }
                continue
            }
            let source = rule.source.trimmingCharacters(in: .whitespacesAndNewlines)
            if source.isEmpty {
                continue
            }
            var options: NSString.CompareOptions = []
            if !rule.caseSensitive {
                options.insert(.caseInsensitive)
            }
            var searchRange = NSRange(location: 0, length: string.length)
            while searchRange.length > 0 {
                let found = string.range(of: source, options: options, range: searchRange)
                if found.location == NSNotFound || found.length == 0 {
                    break
                }
                let range = found.location ..< (found.location + found.length)
                searchRange = NSRange(location: range.upperBound, length: string.length - range.upperBound)
                if rule.wholeWord && !AyuSendingReplacement.isWholeWord(range, units: units) {
                    continue
                }
                if AyuSendingProtected.intersects(range, protected) {
                    continue
                }
                let matched = string.substring(with: found)
                let replacement = rule.caseSensitive ? rule.replacement : AyuSendingReplacement.adaptCase(of: matched, to: rule.replacement)
                matches.append(Match(range: range, replacement: replacement))
            }
        }
        matches.sort(by: { lhs, rhs in
            if lhs.range.lowerBound != rhs.range.lowerBound {
                return lhs.range.lowerBound < rhs.range.lowerBound
            }
            return lhs.range.count > rhs.range.count
        })
        var result: [AyuSendingEdit] = []
        var lastEnd = 0
        for match in matches {
            if match.range.lowerBound < lastEnd {
                continue
            }
            result.append(AyuSendingEdit(range: match.range, replacement: match.replacement))
            lastEnd = match.range.upperBound
        }
        return result
    }

    static func isWholeWord(_ range: Range<Int>, units: [UInt16]) -> Bool {
        if range.lowerBound > 0, AyuSendingReplacement.isWordCharacter(units[range.lowerBound - 1]) {
            return false
        }
        if range.upperBound < units.count, AyuSendingReplacement.isWordCharacter(units[range.upperBound]) {
            return false
        }
        return true
    }

    static func adaptCase(of matched: String, to replacement: String) -> String {
        let letters = matched.filter { $0.isLetter }
        if letters.count > 1 && letters.allSatisfy({ $0.isUppercase }) {
            return replacement.uppercased()
        }
        if let first = letters.first, first.isUppercase, let replacementFirst = replacement.first {
            return String(replacementFirst).uppercased() + replacement.dropFirst()
        }
        return replacement
    }
}

enum AyuSendingAntiCaps {
    static func edits(_ text: String, protected: [Range<Int>]) -> [AyuSendingEdit] {
        let items = AyuSendingCharacters.items(text)
        var letters = 0
        var uppercase = 0
        var lowercase = 0
        for item in items where item.character.isLetter && !AyuSendingProtected.intersects(item.range, protected) {
            letters += 1
            if item.character.isUppercase {
                uppercase += 1
            } else if item.character.isLowercase {
                lowercase += 1
            }
        }
        guard letters >= 4 else {
            return []
        }
        guard lowercase == 0 || Double(uppercase) / Double(letters) >= 0.8 else {
            return []
        }
        var result: [AyuSendingEdit] = []
        var sentenceStart = true
        for item in items {
            let character = item.character
            let isProtected = AyuSendingProtected.intersects(item.range, protected)
            if character.isLetter {
                if !isProtected {
                    let updated = sentenceStart ? String(character).uppercased() : String(character).lowercased()
                    if updated != String(character) {
                        result.append(AyuSendingEdit(range: item.range, replacement: updated))
                    }
                }
                sentenceStart = false
            } else if character == "." || character == "!" || character == "?" || character == "…" || character.isNewline {
                sentenceStart = true
            } else if character.isNumber || isProtected {
                sentenceStart = false
            }
        }
        return result
    }
}

enum AyuSendingCapitalize {
    static func edits(_ text: String, protected: [Range<Int>]) -> [AyuSendingEdit] {
        for item in AyuSendingCharacters.items(text) {
            if item.character.isWhitespace || item.character.isNewline {
                continue
            }
            guard item.character.isLetter, item.character.isLowercase, !AyuSendingProtected.intersects(item.range, protected) else {
                return []
            }
            return [AyuSendingEdit(range: item.range, replacement: String(item.character).uppercased())]
        }
        return []
    }
}

enum AyuSendingTidy {
    static func edits(_ text: String, protected: [Range<Int>]) -> [AyuSendingEdit] {
        let items = AyuSendingCharacters.items(text)
        var result: [AyuSendingEdit] = []
        var index = 0
        while index < items.count {
            let item = items[index]
            guard item.character == " " else {
                index += 1
                continue
            }
            var end = index
            while end + 1 < items.count && items[end + 1].character == " " {
                end += 1
            }
            let range = item.range.lowerBound ..< items[end].range.upperBound
            let atStart = index == 0 || items[index - 1].character.isNewline
            let atEnd = end + 1 >= items.count || items[end + 1].character.isNewline
            if !AyuSendingProtected.intersects(range, protected) {
                if atStart || atEnd {
                    result.append(AyuSendingEdit(range: range, replacement: ""))
                } else if end > index {
                    result.append(AyuSendingEdit(range: range, replacement: " "))
                }
            }
            index = end + 1
        }
        var newlineRun = 0
        var runStart = 0
        for (offset, item) in items.enumerated() {
            if item.character.isNewline {
                if newlineRun == 0 {
                    runStart = offset
                }
                newlineRun += 1
            } else {
                if newlineRun > 2 {
                    let range = items[runStart + 2].range.lowerBound ..< items[offset - 1].range.upperBound
                    if !AyuSendingProtected.intersects(range, protected) {
                        result.append(AyuSendingEdit(range: range, replacement: ""))
                    }
                }
                newlineRun = 0
            }
        }
        var tailStart = items.count
        while tailStart > 0 && (items[tailStart - 1].character.isNewline || items[tailStart - 1].character == " ") {
            tailStart -= 1
        }
        if tailStart < items.count && tailStart > 0 {
            let range = items[tailStart].range.lowerBound ..< items[items.count - 1].range.upperBound
            if !AyuSendingProtected.intersects(range, protected) {
                result.removeAll(where: { $0.range.overlaps(range) })
                result.append(AyuSendingEdit(range: range, replacement: ""))
            }
        }
        var headEnd = 0
        while headEnd < items.count && (items[headEnd].character.isNewline || items[headEnd].character == " ") {
            headEnd += 1
        }
        if headEnd > 0 && headEnd < items.count {
            let range = 0 ..< items[headEnd - 1].range.upperBound
            if !AyuSendingProtected.intersects(range, protected) {
                result.removeAll(where: { $0.range.overlaps(range) })
                result.append(AyuSendingEdit(range: range, replacement: ""))
            }
        }
        return result
    }
}

enum AyuSendingHyperlink {
    static func apply(_ text: AyuSendingText) -> AyuSendingText {
        let length = text.utf16Count
        let covered = AyuSendingProtected.merged(text.entities.filter { $0.excludesOverlay }.map { $0.range })
        var gaps: [Range<Int>] = []
        var cursor = 0
        for range in covered {
            if range.lowerBound > cursor {
                gaps.append(cursor ..< range.lowerBound)
            }
            cursor = max(cursor, range.upperBound)
        }
        if cursor < length {
            gaps.append(cursor ..< length)
        }
        let units = Array(text.text.utf16)
        func isSpace(_ unit: UInt16) -> Bool {
            guard let scalar = Unicode.Scalar(unit) else {
                return false
            }
            return CharacterSet.whitespacesAndNewlines.contains(scalar)
        }
        var result = text
        for gap in gaps {
            var lower = gap.lowerBound
            var upper = gap.upperBound
            while lower < upper && isSpace(units[lower]) {
                lower += 1
            }
            while upper > lower && isSpace(units[upper - 1]) {
                upper -= 1
            }
            if lower < upper {
                result.entities.append(AyuSendingEntity(range: lower ..< upper, isProtected: true, excludesOverlay: true, tag: AyuSendingEntity.addedOverlay))
            }
        }
        return result
    }
}
