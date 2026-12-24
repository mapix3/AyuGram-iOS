import Foundation

public enum AyuGramNewYearSeason {
    public static func isActive(_ date: Date = Date(), timeZone: TimeZone = .current) -> Bool {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let parts = calendar.dateComponents([.month, .day], from: date)
        guard let month = parts.month, let day = parts.day else {
            return false
        }
        return month == 12 || (month == 1 && day <= 14)
    }
}
