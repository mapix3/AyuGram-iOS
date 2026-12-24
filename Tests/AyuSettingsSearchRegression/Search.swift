import Foundation

struct Record: Decodable {
    let id: String
    let title: String
    let keywords: [String]?
    let breadcrumbs: [String]
    let aliases: [String]?
    let phrases: [String]?
    let weight: Double?

    var ownKeywords: [String] {
        if let keywords = self.keywords {
            return keywords
        }
        let parts = self.id.split(separator: ".", maxSplits: 1).map(String.init)
        switch parts[0] {
        case "toggle":
            return ayuSearchToggleKeywords[parts[1]] ?? []
        case "link":
            return ayuSearchLinkKeywords[parts[1]] ?? []
        case "rule":
            return ayuSearchRuleKeywords[parts[1]] ?? []
        case "block":
            return ayuSearchBlockKeywords[parts[1]] ?? []
        default:
            return ayuSearchRowKeywords[parts[1].split(separator: ".", maxSplits: 1).last.map(String.init) ?? ""] ?? []
        }
    }
}

struct Fixture: Decodable {
    let ayugram: [String: [Record]]
    let telegram: [Record]
}

struct Item {
    let id: String
    let title: String
    let fields: AyuGramFuzzySearch.Fields
}

struct Row: Comparable, Identifiable {
    let id: Int
    let kind: Int
    let text: String

    var stableId: Int {
        return self.id
    }

    static func < (lhs: Row, rhs: Row) -> Bool {
        return lhs.id < rhs.id
    }
}

@main
enum SettingsSearchTests {
    static var failures: [String] = []

    static func expect(_ condition: Bool, _ message: @autoclosure () -> String) {
        if !condition {
            failures.append(message())
        }
    }

    static func top(_ items: [Item], _ query: String) -> String {
        let outcome = AyuGramFuzzySearch.search(items, query: query, fields: { $0.fields })
        return outcome.matches.first.map { items[$0.index].id } ?? (outcome.isFiller ? "filler" : "empty")
    }

    static func rows(_ items: [Item], _ state: AyuGramSettingsSearchSession.State, settings: [Row]) -> [Row] {
        if state.query.isEmpty {
            return settings
        }
        let outcome = AyuGramFuzzySearch.search(items, query: state.query, fields: { $0.fields })
        if outcome.matches.isEmpty {
            return outcome.isFiller ? settings : [Row(id: state.emptyId, kind: 11, text: "empty")]
        }
        var result = [Row(id: state.headerId, kind: 10, text: "header")]
        for (index, match) in outcome.matches.prefix(AyuGramSettingsSearchSession.State.maximumRowCount).enumerated() {
            let item = items[match.index]
            let kind: AyuGramSettingsSearchSession.RowKind = item.id.hasPrefix("toggle.") || item.id.hasPrefix("rule.") ? .toggle : .link
            result.append(Row(id: state.rowId(index: index, kind: kind), kind: kind.rawValue, text: item.title))
        }
        return result
    }

    static func checkTyping(_ items: [Item], _ query: String, settings: [Row]) -> Int {
        let session = AyuGramSettingsSearchSession()
        var shown = settings
        var typed = ""
        let letters = Array(query)
        for step in 0 ..< letters.count + 3 {
            if step < letters.count {
                typed.append(letters[step])
            } else if step == letters.count {
                typed.append(" ")
            } else if step == letters.count + 1 {
                typed.removeLast(2)
            } else {
                typed = ""
            }
            let next = rows(items, session.update(typed), settings: settings)
            expect(Set(next.map { $0.id }).count == next.count, "repeated row id for \(typed)")
            let (deletions, insertions, updates) = mergeListsStableWithUpdates(leftList: shown, rightList: next)
            for update in updates {
                expect(shown[update.2].kind == update.1.kind, "a row changed its kind while typing \(typed)")
            }
            var list = shown
            for index in deletions.sorted(by: >) {
                list.remove(at: index)
            }
            for (index, row, _) in insertions {
                list.insert(row, at: index)
            }
            for update in updates {
                list[update.0] = update.1
            }
            expect(list == next, "wrong list after typing \(typed)")
            shown = next
        }
        return letters.count + 3
    }

    static func checkSession() {
        let session = AyuGramSettingsSearchSession()
        let empty = session.update("")
        expect(!empty.isChanged && empty.query.isEmpty, "an untouched search is not a change")
        let first = session.update(" ghost ")
        expect(first.isChanged && first.query == "ghost", "a new query is a change")
        let same = session.update("ghost")
        expect(!same.isChanged && same.headerId == first.headerId, "the same query keeps its rows")
        let second = session.update("ghos")
        let last = first.rowId(index: AyuGramSettingsSearchSession.State.maximumRowCount - 1, kind: .link)
        expect(second.isChanged && second.headerId > last, "queries do not share row ids")
        expect(Set([first.headerId, first.emptyId, first.rowId(index: 0, kind: .toggle), first.rowId(index: 0, kind: .link), first.rowId(index: 1, kind: .toggle)]).count == 5, "row ids differ by kind")
    }

    static func checkOtherScripts() {
        let titles = ["通知とサウンド", "データとストレージ", "聊天文件夹", "隐藏已读回执", "알림 및 소리", "الإشعارات والأصوات", "Benachrichtigungen und Töne", "Confidentialité et sécurité"]
        let items = titles.map { Item(id: $0, title: $0, fields: AyuGramFuzzySearch.Fields(title: $0)) }
        for (query, title) in [("通知", titles[0]), ("サウンド", titles[0]), ("データ", titles[1]), ("文件夹", titles[2]), ("已读", titles[3]), ("알림", titles[4]), ("الإشعارات", titles[5]), ("tone", titles[6]), ("benachr", titles[6]), ("securite", titles[7])] {
            expect(top(items, query) == title, "\(query) found \(top(items, query)), expected \(title)")
        }
        expect(top(items, "設定") == "empty", "unrelated words find nothing")
    }

    static func main() throws {
        let arguments = CommandLine.arguments
        let fixture = try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: URL(fileURLWithPath: arguments[1])))
        let ayugram = fixture.ayugram.mapValues { records in
            return records.map { record in
                return Item(id: record.id, title: record.title, fields: AyuGramFuzzySearch.Fields(title: record.title, aliases: record.aliases ?? [], keywords: record.ownKeywords, phrases: record.phrases ?? [], breadcrumbs: record.breadcrumbs, weight: record.weight ?? 1.0))
            }
        }
        var everywhere = fixture.telegram.map { Item(id: $0.id, title: $0.title, fields: AyuGramFuzzySearch.Fields(title: $0.title, keywords: $0.keywords ?? [], breadcrumbs: $0.breadcrumbs)) }
        everywhere.append(Item(id: "ayugram.root", title: "AyuGram", fields: AyuGramFuzzySearch.Fields(title: "AyuGram", keywords: ["аюграм", "аю", "ayu", "настройки аюграм", "налаштування аюграм", "ayugram settings"])))
        everywhere += (ayugram["en"] ?? []).map { item in
            let isAppearance = item.id == "link.appearance"
            let fields = item.fields
            return Item(id: "ayugram." + item.id, title: item.title, fields: AyuGramFuzzySearch.Fields(title: isAppearance ? "AyuGram appearance" : item.title, aliases: (isAppearance ? [item.title] : []) + fields.aliases, keywords: fields.keywords, phrases: fields.phrases, breadcrumbs: ["AyuGram"] + fields.breadcrumbs, weight: fields.weight * 0.9))
        }

        let known = Set(ayugram.values.flatMap { $0.map { $0.id } })
        for id in ayuSearchToggleKeywords.keys.map({ "toggle." + $0 }) + ayuSearchLinkKeywords.keys.map({ "link." + $0 }) + ayuSearchRuleKeywords.keys.map({ "rule." + $0 }) + ayuSearchBlockKeywords.keys.map({ "block." + $0 }) {
            expect(known.contains(id), "keywords for a missing setting: \(id)")
        }
        for key in ayuSearchRowKeywords.keys {
            expect(known.contains(where: { $0.hasPrefix("row.") && $0.hasSuffix("." + key) }), "keywords for a missing row: \(key)")
        }

        let settings = (0 ..< 60).map { Row(id: $0, kind: $0 % 3, text: "\($0)") }
        var queries = 0
        var presses = 0
        for line in try String(contentsOfFile: arguments[2], encoding: .utf8).split(separator: "\n") {
            let parts = line.components(separatedBy: "|")
            guard let items = parts[0] == "tg-en" ? everywhere : ayugram[parts[0]], parts.count == 3 else {
                failures.append("bad line: \(line)")
                continue
            }
            let found = top(items, parts[1])
            expect(found == parts[2], "\(parts[0]) \"\(parts[1])\" found \(found), expected \(parts[2])")
            queries += 1
            if parts[0] != "tg-en" {
                presses += checkTyping(items, parts[1], settings: settings)
            }
        }

        var titles = 0
        for (language, items) in ayugram {
            for item in items {
                let outcome = AyuGramFuzzySearch.search(items, query: item.title, fields: { $0.fields })
                let place = outcome.matches.firstIndex(where: { items[$0.index].id == item.id })
                let same = items.filter { $0.title == item.title }.count
                expect(place.map { $0 < 4 + same } ?? false, "\(language): \(item.title) (\(item.id)) is at place \(place.map { "\($0 + 1)" } ?? "none") for its own title")
                titles += 1
            }
        }
        checkSession()
        checkOtherScripts()
        if !failures.isEmpty {
            print(failures.joined(separator: "\n"))
            print("Settings search: \(failures.count) failures")
            exit(1)
        }
        print("Settings search: \(queries) queries, \(titles) titles and \(presses) key presses passed")
    }
}
