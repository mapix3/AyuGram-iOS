import Foundation

final class AyuGramSettingsSearchSession {
    enum RowKind: Int {
        case toggle
        case link
    }

    struct State {
        static let maximumRowCount = 40

        let query: String
        let isChanged: Bool
        fileprivate let firstId: Int

        var headerId: Int {
            return self.firstId
        }

        var emptyId: Int {
            return self.firstId + 1
        }

        func rowId(index: Int, kind: RowKind) -> Int {
            return self.firstId + (index + 1) * 4 + kind.rawValue
        }
    }

    private var query = ""
    private var generation = 0

    func update(_ query: String) -> State {
        let query = query.trimmingCharacters(in: .whitespacesAndNewlines)
        let isChanged = query != self.query
        if isChanged {
            self.query = query
            self.generation += 1
        }
        return State(query: query, isChanged: isChanged, firstId: 1_000_000 + self.generation * 1_000)
    }
}
