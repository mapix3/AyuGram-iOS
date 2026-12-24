import Foundation

public enum AyuGramFuzzySearch {
    public struct Fields {
        public let title: String
        public let aliases: [String]
        public let keywords: [String]
        public let phrases: [String]
        public let breadcrumbs: [String]
        public let weight: Double

        public init(title: String, aliases: [String] = [], keywords: [String] = [], phrases: [String] = [], breadcrumbs: [String] = [], weight: Double = 1.0) {
            self.title = title
            self.aliases = aliases
            self.keywords = keywords
            self.phrases = phrases
            self.breadcrumbs = breadcrumbs
            self.weight = weight
        }
    }

    public struct Match {
        public let index: Int
        public let score: Double
        public let reason: String?
    }

    public struct Outcome {
        public let matches: [Match]
        public let isPartial: Bool
        public let isFiller: Bool
    }

    private struct Word: Hashable {
        let characters: [UInt32]
        let stem: [UInt32]
        let isNumber: Bool
        let isExact: Bool
        let isStop: Bool
        let group: Int?

        var count: Int {
            return self.characters.count
        }
    }

    private struct Query {
        let content: [Word]
        let actions: [Word]
        let compact: String
        let titleOnly: Bool
        let isFiller: Bool
    }

    private struct Prepared {
        let title: [Word]
        let aliases: [[Word]]
        let keywords: [[Word]]
        let phrases: [[Word]]
        let breadcrumbs: [Word]
        let compactTitle: String
        let compactAliases: [String]
    }

    private static let stopWords: Set<String> = Set([
        "как", "какой", "какая", "какие", "каких", "где", "что", "чтобы", "чтоб", "это", "этот", "эта", "мне", "мои", "моя", "мое", "мой", "меня", "мной", "я", "ты", "и", "а", "но", "в", "во", "на", "с", "со", "по", "для", "из", "к", "ко", "от", "до", "о", "об", "у", "же", "ли", "бы", "не", "нет", "так", "за", "при", "через", "его", "ее", "их", "там", "тут", "можно", "хочу", "надо", "нужно", "сделать", "делать", "будет", "было", "чего", "кто",
        "аюграм", "ayugram", "telegram", "телеграм", "телеграмм", "тг", "tg", "who", "which", "why",
        "як", "яка", "яке", "де", "що", "щоб", "та", "й", "з", "зі", "із", "мені", "мої", "мій", "треба", "можна", "ні", "немає", "це",
        "how", "to", "the", "a", "an", "of", "in", "on", "for", "my", "me", "i", "you", "your", "do", "does", "what", "where", "can", "is", "it", "with", "and", "or", "when", "from", "be", "at", "not", "are", "dont", "doesnt", "t", "s"
    ].map { fold($0).joined() })

    private static let actionGroups: [[String]] = [
        ["скрыт", "скрыв", "спрят", "прятать", "убрат", "убира", "убери", "отключ", "выключ", "выруб", "без", "запрет", "запрещ", "прихов", "сховат", "ховат", "вимкн", "вимик", "прибрат", "прибери", "hide", "hiding", "disable", "remove", "turn", "off", "stop", "without", "no"],
        ["включ", "вруб", "увімкн", "вмикат", "ввімкн", "enable", "activate"],
        ["посмотр", "просмотр", "просматр", "смотр", "показ", "перегля", "дивит", "покаж", "view", "show", "see"],
        ["измени", "изменя", "смени", "сменя", "менят", "поменя", "настро", "змінит", "змінюв", "налашт", "change", "set", "setup", "configure"],
        ["сохран", "зберег", "зберіг", "save", "keep"],
        ["режим", "mode", "функци", "функці", "function", "опци", "опці", "option", "параметр"]
    ].map { $0.map { fold($0).joined() } }

    private static let adjectives = ["измененн", "настроени", "прихован", "сохраненн", "збережен"]

    private static let cyrillicEndings: [[UInt32]] = [
        "иями", "ами", "ями", "ого", "его", "ому", "ему", "ими", "иях", "иев", "ией", "иям",
        "ов", "ев", "ив", "еи", "ам", "ям", "ах", "ях", "ом", "ем", "им", "их", "ои", "ая", "яя", "ую", "юю", "ое", "ее", "ие", "ии", "ия", "ию", "ою", "ею",
        "а", "я", "о", "е", "и", "у", "ю"
    ].map { $0.unicodeScalars.map { $0.value } }

    private static let latinLayout = Array("qwertyuiop[]asdfghjkl;'zxcvbnm,.`")
    private static let russianLayout = Array("йцукенгшщзхъфывапролджэячсмитьбюё")
    private static let ukrainianLayout = Array("йцукенгшщзхїфівапролджєячсмитьбюґ")

    private static let latinToCyrillic: [(String, String)] = [
        ("shch", "щ"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ch", "ч"), ("sh", "ш"), ("ya", "я"), ("yu", "ю"), ("yo", "е"), ("ts", "ц"),
        ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "и"), ("j", "и"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "в"), ("x", "кс"), ("y", "и"), ("z", "з")
    ]

    private static let cyrillicToLatin: [Character: String] = [
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ю": "yu", "я": "ya"
    ]

    private static var wordCache: [String: [Word]] = [:]
    private static let wordCacheLock = NSLock()

    private static func fold(_ string: String) -> [String] {
        let folded = string.lowercased().folding(options: [.diacriticInsensitive, .widthInsensitive], locale: nil)
        var result: [String] = []
        var current = ""
        var currentIsNumber = false
        for character in folded {
            let mapped: Character
            switch character {
            case "ё", "є", "э":
                mapped = "е"
            case "й", "і", "ї", "ы":
                mapped = "и"
            case "ґ":
                mapped = "г"
            case "ь", "ъ", "'", "’", "ʼ", "`":
                continue
            default:
                mapped = character
            }
            guard mapped.isLetter || mapped.isNumber else {
                if !current.isEmpty {
                    result.append(current)
                    current = ""
                }
                continue
            }
            if !current.isEmpty && mapped.isNumber != currentIsNumber {
                result.append(current)
                current = ""
            }
            current.append(mapped)
            currentIsNumber = mapped.isNumber
        }
        if !current.isEmpty {
            result.append(current)
        }
        return result
    }

    public static func normalize(_ string: String) -> String {
        return fold(string).joined(separator: " ")
    }

    private static func makeWord(_ string: String, isExact: Bool = false) -> Word {
        let characters = string.unicodeScalars.map { $0.value }
        return Word(characters: characters, stem: self.stem(characters), isNumber: string.first?.isNumber ?? false, isExact: isExact, isStop: self.stopWords.contains(string), group: self.actionGroup(string))
    }

    private static func words(_ string: String) -> [Word] {
        self.wordCacheLock.lock()
        let cached = self.wordCache[string]
        self.wordCacheLock.unlock()
        if let cached {
            return cached
        }
        let result = fold(string).map { self.makeWord($0) }
        self.wordCacheLock.lock()
        if self.wordCache.count > 50000 {
            self.wordCache.removeAll()
        }
        self.wordCache[string] = result
        self.wordCacheLock.unlock()
        return result
    }

    private static func stem(_ word: [UInt32]) -> [UInt32] {
        guard let first = word.first, word.count >= 3 else {
            return word
        }
        if first >= 0x0400 && first <= 0x04ff {
            for ending in self.cyrillicEndings where word.count - ending.count >= 3 && word.suffix(ending.count).elementsEqual(ending) {
                return Array(word.dropLast(ending.count))
            }
            return word
        }
        if word[word.count - 1] == 0x73 && word[word.count - 2] != 0x73 {
            return Array(word.dropLast())
        }
        return word
    }

    private static func actionGroup(_ string: String) -> Int? {
        if string.count < 2 || self.adjectives.contains(where: { string.hasPrefix($0) }) || (string.hasPrefix("скрит") && string.count > 5) {
            return nil
        }
        for (index, group) in self.actionGroups.enumerated() {
            if group.contains(where: { string == $0 || ($0.count >= 4 && string.hasPrefix($0)) }) {
                return index
            }
        }
        return nil
    }

    private static func isWithinEdits(_ a: [UInt32], _ b: [UInt32], limit: Int) -> Bool {
        if a.isEmpty || b.isEmpty || abs(a.count - b.count) > limit {
            return false
        }
        var beforePrevious = [Int](repeating: 0, count: b.count + 1)
        var previous = Array(0 ... b.count)
        var current = previous
        for i in 1 ... a.count {
            current[0] = i
            var minimum = i
            for j in 1 ... b.count {
                var value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a[i - 1] == b[j - 1] ? 0 : 1))
                if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
                    value = min(value, beforePrevious[j - 2] + 1)
                }
                current[j] = value
                minimum = min(minimum, value)
            }
            if minimum > limit {
                return false
            }
            beforePrevious = previous
            previous = current
        }
        return previous[b.count] <= limit
    }

    private static func contains(_ word: [UInt32], _ query: [UInt32]) -> Bool {
        guard query.count < word.count else {
            return false
        }
        for start in 1 ... (word.count - query.count) where word[start] == query[0] {
            if word[start ..< start + query.count].elementsEqual(query) {
                return true
            }
        }
        return false
    }

    private static func isIdeographic(_ value: UInt32) -> Bool {
        return (value >= 0x0e00 && value <= 0x0eff) || (value >= 0x1780 && value <= 0x17ff) || (value >= 0x3040 && value <= 0x30ff) || (value >= 0x3400 && value <= 0x9fff) || (value >= 0xac00 && value <= 0xd7af)
    }

    private static func wordScore(_ query: Word, _ word: Word, inside: Bool, typos: Bool) -> Double {
        let lhs = query.characters
        let rhs = word.characters
        if lhs == rhs {
            return 1.0
        }
        if let first = lhs.first, self.isIdeographic(first), !query.isExact, rhs.count > lhs.count {
            if rhs.starts(with: lhs) {
                return 0.75 + 0.2 * Double(lhs.count) / Double(rhs.count)
            }
            return self.contains(rhs, lhs) ? 0.7 : 0.0
        }
        if query.isExact || query.isNumber || word.isNumber {
            return 0.0
        }
        let shortest = min(lhs.count, rhs.count)
        var common = 0
        while common < shortest && lhs[common] == rhs[common] {
            common += 1
        }
        if common == lhs.count {
            return common == 1 ? 0.6 : 0.75 + 0.2 * Double(lhs.count) / Double(rhs.count)
        }
        if common >= 2 && query.stem == word.stem {
            return 0.88
        }
        let queryTail = lhs.count - common
        let wordTail = rhs.count - common
        if (common >= 6 && queryTail <= 4 && wordTail <= 5) || (common == 5 && (max(queryTail, wordTail) <= 2 || (wordTail == 0 && queryTail <= 4))) {
            return 0.55 + 0.25 * Double(common) / Double(max(lhs.count, rhs.count))
        }
        if typos && lhs.count >= 5 && rhs.count >= 4 && self.isWithinEdits(lhs, rhs, limit: shortest >= 8 ? 2 : 1) {
            return 0.5
        }
        if inside && lhs.count >= 4 && self.contains(rhs, lhs) {
            return 0.4
        }
        return 0.0
    }

    private static func best(_ query: Word, _ list: [Word], inside: Bool, typos: Bool) -> Double {
        var result = 0.0
        for word in list {
            result = max(result, self.wordScore(query, word, inside: inside, typos: typos))
            if result >= 1.0 {
                break
            }
        }
        return result
    }

    private static func parse(_ string: String, isVariant: Bool = false) -> Query {
        let all = fold(string)
        let compact = all.joined()
        let isExact = isVariant && compact.count < 3
        let meaningful = all.filter { !self.stopWords.contains($0) }
        if meaningful.isEmpty {
            return Query(content: all.map { self.makeWord($0, isExact: isExact) }, actions: [], compact: compact, titleOnly: true, isFiller: true)
        }
        var content: [Word] = []
        var actions: [Word] = []
        for word in meaningful.map({ self.makeWord($0, isExact: isExact) }) {
            if word.group != nil {
                actions.append(word)
            } else {
                content.append(word)
            }
        }
        if content.count > 1, let last = content.last, last.count == 1, !last.isNumber {
            content.removeLast()
        }
        return Query(content: content, actions: actions, compact: compact, titleOnly: content.count == 1 && content[0].count == 1 && !content[0].isNumber, isFiller: false)
    }

    private static func compact(_ words: [Word]) -> String {
        var scalars = String.UnicodeScalarView()
        for word in words {
            for value in word.characters {
                if let scalar = Unicode.Scalar(value) {
                    scalars.append(scalar)
                }
            }
        }
        return String(scalars)
    }

    private static func prepare(_ fields: Fields) -> Prepared {
        let title = self.words(fields.title)
        let aliases = fields.aliases.map(self.words)
        return Prepared(title: title, aliases: aliases, keywords: fields.keywords.map(self.words), phrases: fields.phrases.map(self.words), breadcrumbs: fields.breadcrumbs.flatMap(self.words), compactTitle: self.compact(title), compactAliases: aliases.map(self.compact))
    }

    private static func contentScore(_ word: Word, _ item: Prepared, typos: Bool, inside: Bool, titleOnly: Bool) -> (score: Double, title: Bool) {
        if titleOnly {
            let candidates = word.count == 1 ? Array(item.title.prefix(1)) : item.title.filter { !$0.isStop || $0 == item.title.first }
            let value = self.best(word, candidates, inside: false, typos: false)
            if value > 0.0 {
                return (value, true)
            }
            if word.count >= 3 && (item.keywords + item.aliases).contains(where: { $0.count == 1 && $0[0].characters == word.characters }) {
                return (0.85, false)
            }
            return (0.0, false)
        }
        let direct = self.best(word, item.title, inside: inside, typos: typos)
        var result = direct
        if result < 0.95 {
            for alias in item.aliases {
                result = max(result, self.best(word, alias, inside: false, typos: typos) * 0.95)
            }
            if result < 0.85 {
                for keyword in item.keywords {
                    result = max(result, self.best(word, keyword, inside: false, typos: typos) * 0.85)
                }
            }
        }
        return (result, direct > 0.0 && direct >= result * 0.9)
    }

    private static func actionScore(_ action: Word, _ item: Prepared) -> Double {
        if item.title.contains(where: { $0.group == action.group }) {
            return 1.0
        }
        let title = self.best(action, item.title, inside: false, typos: false)
        let keyword = item.keywords.reduce(0.0, { max($0, self.best(action, $1, inside: false, typos: false)) })
        return max(title, keyword * 0.7)
    }

    private static func strongScore(_ query: Query, _ item: Prepared, typos: Bool, inside: Bool) -> Double {
        if query.content.isEmpty {
            var total = 0.0
            for action in query.actions {
                var value = self.best(action, item.title, inside: false, typos: typos)
                if value < 0.7 && item.title.contains(where: { $0.group == action.group }) {
                    value = 0.7
                }
                if value <= 0.0 {
                    value = item.keywords.reduce(0.0, { max($0, self.best(action, $1, inside: false, typos: typos)) }) * 0.6
                }
                if value <= 0.0 {
                    return 0.0
                }
                total += value
            }
            var result = total / Double(max(1, query.actions.count))
            if !query.compact.isEmpty && item.compactTitle.hasPrefix(query.compact) {
                result += 0.2
            }
            return result
        }
        var total = 0.0
        var strong = 0
        var titleHits = 0
        var startsTitle = false
        for word in query.content {
            let hit = self.contentScore(word, item, typos: typos, inside: inside, titleOnly: query.titleOnly)
            var value = hit.score
            if value > 0.0 {
                strong += 1
                if hit.title {
                    titleHits += 1
                    if let first = item.title.first, self.wordScore(word, first, inside: false, typos: typos) > 0.0 {
                        startsTitle = true
                    }
                }
            } else {
                value = query.titleOnly ? 0.0 : self.best(word, item.breadcrumbs, inside: false, typos: false) * 0.4
            }
            if value <= 0.0 {
                return 0.0
            }
            total += value
        }
        if strong == 0 {
            return 0.0
        }
        var result = total / Double(query.content.count)
        if titleHits == query.content.count {
            result += 0.1 + 0.05 * Double(min(titleHits, item.title.count)) / Double(max(1, item.title.count))
            if item.compactTitle == query.compact {
                result += 0.3
            } else if item.compactTitle.hasPrefix(query.compact) {
                result += 0.2
            } else if startsTitle {
                result += 0.05
            }
        } else if item.compactAliases.contains(query.compact) {
            result += 0.25
        }
        if !query.actions.isEmpty {
            result += 0.25 * query.actions.reduce(0.0, { $0 + self.actionScore($1, item) }) / Double(query.actions.count) - 0.1
        }
        let every = query.content + query.actions
        if every.count > 1 && item.keywords.contains(where: { keyword in every.allSatisfy { self.best($0, keyword, inside: false, typos: false) >= 0.7 } }) {
            result += 0.3
        }
        return max(0.05, result)
    }

    private static func phraseScore(_ query: Query, _ item: Prepared) -> (score: Double, index: Int)? {
        let needed = query.content.isEmpty ? query.actions : query.content
        if query.titleOnly || needed.isEmpty || needed.contains(where: { $0.count < 4 || $0.isNumber }) {
            return nil
        }
        var result: (score: Double, index: Int)?
        for (index, phrase) in item.phrases.enumerated() {
            var total = 0.0
            for word in needed {
                let value = self.best(word, phrase, inside: false, typos: false)
                if value < 0.75 {
                    total = 0.0
                    break
                }
                total += value
            }
            let score = 0.5 * total / Double(needed.count)
            if score > (result?.score ?? 0.0) {
                result = (score, index)
            }
        }
        return result
    }

    private static func pass(_ query: Query, _ items: [Prepared], _ fields: [Fields], typos: Bool, inside: Bool = false, factor: Double) -> [Match] {
        if query.content.isEmpty && query.actions.isEmpty {
            return []
        }
        var result: [Match] = []
        for (index, item) in items.enumerated() {
            let strong = self.strongScore(query, item, typos: typos, inside: inside)
            let factor = factor * fields[index].weight
            if let phrase = self.phraseScore(query, item), phrase.score > strong {
                result.append(Match(index: index, score: phrase.score * factor, reason: fields[index].phrases[phrase.index]))
            } else if strong > 0.0 {
                result.append(Match(index: index, score: strong * factor, reason: nil))
            }
        }
        return result
    }

    private static func partialPass(_ query: Query, _ items: [Prepared], _ fields: [Fields]) -> [Match] {
        if query.content.count < 2 {
            return []
        }
        var hits: [[Double]] = []
        var isRare: [Bool] = []
        for word in query.content {
            let scores = items.map { item -> Double in
                let value = self.contentScore(word, item, typos: false, inside: false, titleOnly: false).score
                return value >= 0.6 ? value : 0.0
            }
            hits.append(scores)
            isRare.append(scores.filter { $0 > 0.0 }.count <= 2)
        }
        var result: [Match] = []
        for index in items.indices {
            let matched = query.content.indices.filter { hits[$0][index] > 0.0 }
            if matched.count * 2 < query.content.count || (matched.count < 2 && !matched.contains(where: { isRare[$0] })) {
                continue
            }
            var score = 0.6 * matched.reduce(0.0, { $0 + hits[$1][index] }) / Double(query.content.count)
            if !query.actions.isEmpty {
                score += 0.1 * query.actions.reduce(0.0, { $0 + self.actionScore($1, items[index]) }) / Double(query.actions.count)
            }
            result.append(Match(index: index, score: score * fields[index].weight, reason: nil))
        }
        let top = result.map { $0.score }.max() ?? 0.0
        return Array(self.sorted(result.filter { $0.score >= top * 0.7 }).prefix(5))
    }

    private static func sorted(_ matches: [Match]) -> [Match] {
        return matches.sorted { lhs, rhs in
            if lhs.score != rhs.score {
                return lhs.score > rhs.score
            }
            return lhs.index < rhs.index
        }
    }

    private static func layoutVariants(_ string: String) -> [String] {
        let lowered = Array(string.lowercased())
        var result: [String] = []
        for (from, to) in [(self.latinLayout, self.russianLayout), (self.latinLayout, self.ukrainianLayout), (self.russianLayout, self.latinLayout), (self.ukrainianLayout, self.latinLayout)] {
            let variant = String(lowered.map { character in
                return from.firstIndex(of: character).map { to[$0] } ?? character
            })
            if variant != String(lowered) && !result.contains(variant) && fold(variant).joined().count >= 2 {
                result.append(variant)
            }
        }
        return result
    }

    private static func transliterations(_ string: String) -> [String] {
        let folded = self.normalize(string)
        if folded.count < 2 {
            return []
        }
        var cyrillic = ""
        var rest = Substring(folded)
        while let first = rest.first {
            if let pair = self.latinToCyrillic.first(where: { rest.hasPrefix($0.0) }) {
                cyrillic += pair.1
                rest = rest.dropFirst(pair.0.count)
            } else {
                cyrillic.append(first)
                rest = rest.dropFirst()
            }
        }
        let latin = folded.map { self.cyrillicToLatin[$0] ?? String($0) }.joined()
        return [cyrillic, latin].filter { $0 != folded }
    }

    public static func search<T>(_ items: [T], query: String, allowPartial: Bool = true, fields: (T) -> Fields) -> Outcome {
        let values = items.map(fields)
        let prepared = values.map(self.prepare)
        let direct = self.parse(query)
        var matches = self.pass(direct, prepared, values, typos: false, inside: true, factor: 1.0)
        if (matches.map { $0.score }.max() ?? 0.0) < 0.6 {
            var alternatives: [Match] = []
            let variants = self.layoutVariants(query).map { self.parse($0, isVariant: true) }
            let steps: [() -> [Match]] = [
                { variants.flatMap { self.pass($0, prepared, values, typos: false, factor: 0.95) } },
                { self.pass(direct, prepared, values, typos: true, factor: 1.0) },
                { self.transliterations(query).map({ self.parse($0, isVariant: true) }).flatMap { self.pass($0, prepared, values, typos: false, factor: 0.9) } },
                { variants.flatMap { self.pass($0, prepared, values, typos: true, factor: 0.9) } }
            ]
            for step in steps {
                alternatives = step().filter { $0.reason == nil || matches.isEmpty }
                if !alternatives.isEmpty {
                    break
                }
            }
            var merged: [Int: Match] = [:]
            for match in matches + alternatives where match.score > (merged[match.index]?.score ?? 0.0) {
                merged[match.index] = match
            }
            matches = Array(merged.values)
        }
        let top = matches.map { $0.score }.max() ?? 0.0
        if top >= 0.75 {
            matches = matches.filter { $0.score >= top * 0.5 }
        }
        if matches.isEmpty {
            let partial = allowPartial ? self.partialPass(direct, prepared, values) : []
            return Outcome(matches: partial, isPartial: !partial.isEmpty, isFiller: direct.isFiller)
        }
        return Outcome(matches: self.sorted(matches), isPartial: false, isFiller: direct.isFiller)
    }
}
