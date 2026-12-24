import Foundation

@main
enum NewYearSeasonTests {
    static func date(_ text: String) -> Date {
        let formatter = ISO8601DateFormatter()
        guard let date = formatter.date(from: text) else {
            fatalError(text)
        }
        return date
    }

    static func main() {
        guard let utc = TimeZone(secondsFromGMT: 0), let east = TimeZone(secondsFromGMT: 7200), let west = TimeZone(secondsFromGMT: -28800) else {
            fatalError("zones")
        }
        let cases: [(String, TimeZone, Bool)] = [
            ("2026-07-01T12:00:00Z", utc, false),
            ("2026-11-30T23:59:59Z", utc, false),
            ("2026-12-01T00:00:00Z", utc, true),
            ("2026-12-31T23:59:59Z", utc, true),
            ("2027-01-01T00:00:00Z", utc, true),
            ("2027-01-14T23:59:59Z", utc, true),
            ("2027-01-15T00:00:00Z", utc, false),
            ("2027-02-10T00:00:00Z", utc, false),
            ("2026-11-30T22:30:00Z", utc, false),
            ("2026-11-30T22:30:00Z", east, true),
            ("2026-12-01T05:00:00Z", west, false),
            ("2027-01-14T22:30:00Z", east, false),
            ("2027-01-15T05:00:00Z", west, true)
        ]
        for (text, zone, expected) in cases {
            precondition(AyuGramNewYearSeason.isActive(date(text), timeZone: zone) == expected, "\(text) \(zone.secondsFromGMT())")
        }
        print("New Year season: \(cases.count) dates ok")
    }
}
