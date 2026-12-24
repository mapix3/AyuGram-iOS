import Foundation
import ObjectiveC

public struct AyuGramTabBarLayoutSettings: Codable, Equatable {
    public var order: [String] = AyuGramTabBarLayout.defaultOrder
    public var titles: [String: String] = [:]
    public var heightOffset: Double = 0.0
    public var lift: Double = 0.0
    public var hideNews: Bool = false
    public var newYearIcons: Bool = true

    public init() {}

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.order = AyuGramTabBarLayout.normalizedOrder(try container.decodeIfPresent([String].self, forKey: .order) ?? AyuGramTabBarLayout.defaultOrder)
        var titles: [String: String] = [:]
        for (key, value) in try container.decodeIfPresent([String: String].self, forKey: .titles) ?? [:] {
            let trimmed = AyuGramTabBarLayout.cleanTitle(value)
            if AyuGramTabBarLayout.allIds.contains(key), !trimmed.isEmpty {
                titles[key] = trimmed
            }
        }
        self.titles = titles
        self.heightOffset = AyuGramTabBarLayout.clampHeight(try container.decodeIfPresent(Double.self, forKey: .heightOffset) ?? 0.0)
        self.lift = AyuGramTabBarLayout.clampLift(try container.decodeIfPresent(Double.self, forKey: .lift) ?? 0.0)
        self.hideNews = try container.decodeIfPresent(Bool.self, forKey: .hideNews) ?? false
        self.newYearIcons = try container.decodeIfPresent(Bool.self, forKey: .newYearIcons) ?? true
    }

    public var isDefault: Bool {
        return self.order == AyuGramTabBarLayout.defaultOrder && self.titles.isEmpty && self.heightOffset == 0.0 && self.lift == 0.0 && !self.hideNews && self.newYearIcons
    }
}

public enum AyuGramTabBarLayout {
    public static let didChange = Notification.Name("AyuGram.TabBarLayout.didChange")
    public static let contacts = "contacts"
    public static let calls = "calls"
    public static let chats = "chats"
    public static let news = "news"
    public static let settingsTab = "settings"
    public static let allIds: [String] = [contacts, calls, news, chats, settingsTab]
    public static let defaultOrder: [String] = [contacts, calls, news, chats, settingsTab]
    public static var newsAvailable: Bool = false
    public static let heightRange: ClosedRange<Double> = 0.0 ... 24.0
    public static let liftRange: ClosedRange<Double> = 0.0 ... 40.0
    public static let titleLimit = 16

    private static let storageKey = "ayugram.tabBarLayout.v1"
    private static var cached: AyuGramTabBarLayoutSettings?
    private static var tagKey: UInt8 = 0
    public private(set) static var revision: Int = 0

    public static func clampHeight(_ value: Double) -> Double {
        return min(heightRange.upperBound, max(heightRange.lowerBound, value.rounded()))
    }

    public static func clampLift(_ value: Double) -> Double {
        return min(liftRange.upperBound, max(liftRange.lowerBound, value.rounded()))
    }

    public static func cleanTitle(_ value: String) -> String {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: "\n", with: " ")
        return String(trimmed.prefix(titleLimit))
    }

    public static func normalizedOrder(_ order: [String]) -> [String] {
        var result: [String] = []
        for id in order where allIds.contains(id) && !result.contains(id) {
            result.append(id)
        }
        for (index, id) in defaultOrder.enumerated() where !result.contains(id) {
            if let next = defaultOrder[(index + 1)...].first(where: { result.contains($0) }), let position = result.firstIndex(of: next) {
                result.insert(id, at: position)
            } else {
                result.append(id)
            }
        }
        return result
    }

    public static var settings: AyuGramTabBarLayoutSettings {
        get {
            if let cached {
                return cached
            }
            var value = AyuGramTabBarLayoutSettings()
            if let data = UserDefaults.standard.data(forKey: storageKey), let decoded = try? JSONDecoder().decode(AyuGramTabBarLayoutSettings.self, from: data) {
                value = decoded
            }
            cached = value
            return value
        }
        set {
            var value = newValue
            value.order = normalizedOrder(value.order)
            value.heightOffset = clampHeight(value.heightOffset)
            value.lift = clampLift(value.lift)
            var titles: [String: String] = [:]
            for (key, title) in value.titles {
                let trimmed = cleanTitle(title)
                if allIds.contains(key), !trimmed.isEmpty {
                    titles[key] = trimmed
                }
            }
            value.titles = titles
            let previous = settings
            cached = value
            if let data = try? JSONEncoder().encode(value) {
                UserDefaults.standard.set(data, forKey: storageKey)
            }
            if previous != value {
                notifyChanged()
            }
        }
    }

    public static func update(_ f: (inout AyuGramTabBarLayoutSettings) -> Void) {
        var value = settings
        f(&value)
        settings = value
    }

    public static func reset() {
        settings = AyuGramTabBarLayoutSettings()
    }

    public static func reloadFromStore() {
        cached = nil
        notifyChanged()
    }

    public static func notifyChanged() {
        revision += 1
        NotificationCenter.default.post(name: didChange, object: nil)
    }

    public static func ordered<T>(_ items: [(String, T)]) -> [T] {
        let order = settings.order
        return items.enumerated().sorted { lhs, rhs in
            let lhsIndex = order.firstIndex(of: lhs.element.0) ?? (order.count + lhs.offset)
            let rhsIndex = order.firstIndex(of: rhs.element.0) ?? (order.count + rhs.offset)
            if lhsIndex != rhsIndex {
                return lhsIndex < rhsIndex
            }
            return lhs.offset < rhs.offset
        }.map { $0.element.1 }
    }

    public static func tag(_ object: NSObject, id: String) {
        objc_setAssociatedObject(object, &tagKey, id, .OBJC_ASSOCIATION_COPY_NONATOMIC)
    }

    public static func id(of object: NSObject) -> String? {
        return objc_getAssociatedObject(object, &tagKey) as? String
    }

    public static func customTitle(for object: NSObject) -> String? {
        guard let id = id(of: object), let title = settings.titles[id], !title.isEmpty else {
            return nil
        }
        return title
    }

    public static var heightOffset: Double {
        return settings.heightOffset
    }

    public static var lift: Double {
        return SGSimpleSettings.shared.hideTabBar ? 0.0 : settings.lift
    }
}
