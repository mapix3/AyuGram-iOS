import Foundation

@main
enum AyuGramPluginRowPlanTests {
    static var count = 0

    static func check(_ got: [String], _ wanted: [String], _ name: String) {
        self.count += 1
        guard got == wanted else {
            print("failed: \(name)\n  got    \(got)\n  wanted \(wanted)")
            exit(1)
        }
    }

    static func plan(_ native: [[String?]], _ cards: [AyuGramPluginRowCard<String>]) -> [String] {
        let plan = AyuGramPluginRowPlan(native: native, cards: cards, isPlain: { $0.hasPrefix("~") })
        return plan.sections.map { section in
            let pieces = section.pieces.map { piece -> String in
                switch piece {
                case let .native(index):
                    return String(index)
                case let .part(part):
                    return part
                }
            }
            return (section.source.map { "#\($0)" } ?? "own") + ":" + pieces.joined(separator: ",") + (section.notes.isEmpty ? "" : "|" + section.notes.joined(separator: ","))
        }
    }

    static func card(_ place: AyuGramPluginRowPlace, _ anchor: String, _ parts: String...) -> AyuGramPluginRowCard<String> {
        return AyuGramPluginRowCard(anchor: anchor, place: place, parts: parts)
    }

    static func main() {
        let native: [[String?]] = [["phoneRow", "usernameRow", nil], [], ["reportRow"]]
        check(plan(native, []), ["#0:0,1,2", "#1:", "#2:0"], "without cards nothing changes")
        check(plan(native, [card(.after, "usernameRow", "a", "b")]), ["#0:0,1,a,b,2", "#1:", "#2:0"], "rows follow their anchor in order")
        check(plan(native, [card(.before, "phoneRow", "a")]), ["#0:a,0,1,2", "#1:", "#2:0"], "rows stand before their anchor")
        check(plan(native, [card(.after, "phoneRow", "a", "~n")]), ["#0:0,a,1,2|~n", "#1:", "#2:0"], "a note goes under the whole card")
        check(plan(native, [card(.below, "phoneRow", "a", "~n"), card(.below, "usernameRow", "b")]), ["#0:0,1,2", "own:a|~n", "own:b", "#1:", "#2:0"], "cards of one section keep their order")
        check(plan(native, [card(.start, "", "a"), card(.start, "", "b")]), ["own:a", "own:b", "#0:0,1,2", "#1:", "#2:0"], "cards at the start come first")
        check(plan(native, [card(.after, "goneRow", "a")]), ["#0:0,1,2", "#1:", "#2:0", "own:a"], "a card without its anchor comes last")
        check(plan(native, [card(.after, "phoneRow")]), ["#0:0,1,2", "#1:", "#2:0"], "an empty card is dropped")
        check(plan(native, [card(.after, "phoneRow", "a"), card(.after, "phoneRow", "b"), card(.before, "usernameRow", "c")]), ["#0:0,a,b,c,1,2", "#1:", "#2:0"], "several plugins share an anchor")
        check(plan([["x"], ["x"]], [card(.after, "x", "a")]), ["#0:0,a", "#1:0"], "the first of equal keys wins")
        check(plan([], [card(.start, "", "~n")]), ["own:|~n"], "a note can stand alone")

        var seed: UInt64 = 7
        func random(_ limit: Int) -> Int {
            seed = seed &* 6364136223846793005 &+ 1442695040888963407
            return Int((seed >> 33) % UInt64(limit))
        }
        for round in 0 ..< 400 {
            let native = (0 ..< random(5)).map { section in (0 ..< random(5)).map { row -> String? in random(4) == 0 ? nil : "\(section).\(row)" } }
            var parts: [String] = []
            let cards = (0 ..< random(6)).map { index -> AyuGramPluginRowCard<String> in
                let own = (0 ..< random(4)).map { (random(3) == 0 ? "~" : "p") + "\(index).\($0)" }
                parts += own
                let place = [AyuGramPluginRowPlace.after, .before, .below, .start][random(4)]
                return AyuGramPluginRowCard(anchor: "\(random(6)).\(random(6))", place: place, parts: own)
            }
            let plan = AyuGramPluginRowPlan(native: native, cards: cards, isPlain: { $0.hasPrefix("~") })
            var rows: [String] = []
            var seen: [String] = []
            for section in plan.sections {
                for piece in section.pieces {
                    switch piece {
                    case let .native(index):
                        rows.append("\(section.source ?? -1).\(index)")
                    case let .part(part):
                        seen.append(part)
                    }
                }
                seen += section.notes
            }
            let wanted = native.enumerated().flatMap { section, keys in keys.indices.map { "\(section).\($0)" } }
            check(rows, wanted, "native rows are never lost or moved, round \(round)")
            check(seen.sorted(), parts.sorted(), "every part is shown once, round \(round)")
            check(plan.sections.compactMap { $0.source }.map(String.init), native.indices.map(String.init), "native sections keep their order, round \(round)")
        }
        print("ok, \(self.count) checks")
    }
}
