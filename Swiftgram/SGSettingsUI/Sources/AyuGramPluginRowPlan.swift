import Foundation

enum AyuGramPluginRowPlace: String {
    case after
    case before
    case below
    case start
}

struct AyuGramPluginRowCard<Part> {
    let anchor: String
    let place: AyuGramPluginRowPlace
    var parts: [Part]
}

struct AyuGramPluginRowPlan<Part> {
    enum Piece {
        case native(Int)
        case part(Part)
    }

    struct Section {
        let source: Int?
        var pieces: [Piece]
        var notes: [Part]
    }

    private(set) var sections: [Section] = []

    init(native: [[String?]], cards: [AyuGramPluginRowCard<Part>], isPlain: (Part) -> Bool) {
        var spots: [String: (section: Int, row: Int)] = [:]
        for (section, keys) in native.enumerated() {
            for (row, key) in keys.enumerated() {
                if let key, spots[key] == nil {
                    spots[key] = (section, row)
                }
            }
        }
        var leading: [Int: [Int: [Part]]] = [:]
        var trailing: [Int: [Int: [Part]]] = [:]
        var notes: [Int: [Part]] = [:]
        var below: [Int: [[Part]]] = [:]
        var first: [[Part]] = []
        var last: [[Part]] = []
        for card in cards where !card.parts.isEmpty {
            guard card.place != .start else {
                first.append(card.parts)
                continue
            }
            guard let spot = spots[card.anchor] else {
                last.append(card.parts)
                continue
            }
            switch card.place {
            case .below:
                below[spot.section, default: []].append(card.parts)
            case .before:
                leading[spot.section, default: [:]][spot.row, default: []] += card.parts.filter { !isPlain($0) }
                notes[spot.section, default: []] += card.parts.filter(isPlain)
            case .after, .start:
                trailing[spot.section, default: [:]][spot.row, default: []] += card.parts.filter { !isPlain($0) }
                notes[spot.section, default: []] += card.parts.filter(isPlain)
            }
        }
        func own(_ parts: [Part]) -> Section {
            return Section(source: nil, pieces: parts.filter { !isPlain($0) }.map { .part($0) }, notes: parts.filter(isPlain))
        }
        self.sections = first.map(own)
        for (index, keys) in native.enumerated() {
            var pieces: [Piece] = []
            for row in keys.indices {
                pieces += (leading[index]?[row] ?? []).map { .part($0) }
                pieces.append(.native(row))
                pieces += (trailing[index]?[row] ?? []).map { .part($0) }
            }
            self.sections.append(Section(source: index, pieces: pieces, notes: notes[index] ?? []))
            self.sections += (below[index] ?? []).map(own)
        }
        self.sections += last.map(own)
    }
}
