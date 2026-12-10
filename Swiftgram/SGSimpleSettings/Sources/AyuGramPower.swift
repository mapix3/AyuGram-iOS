import Foundation

public enum AyuGramPower {
    public static let didChange = Notification.Name("AyuGram.Power.didChange")
    private static let capKey = "ayuGram.power.cap60"
    private static let thermalKey = "ayuGram.power.thermalAdaptive"
    private static let backgroundKey = "ayuGram.power.backgroundPause"
    private static let heatGuardKey = "ayuGram.power.heatGuard"
    private static var capValue: Bool = UserDefaults.standard.bool(forKey: AyuGramPower.capKey)
    private static var thermalValue: Bool = AyuGramPower.load(AyuGramPower.thermalKey)
    private static var backgroundValue: Bool = AyuGramPower.load(AyuGramPower.backgroundKey)
    private static var heatGuardValue: Bool = AyuGramPower.load(AyuGramPower.heatGuardKey)

    private static func load(_ key: String) -> Bool {
        if UserDefaults.standard.object(forKey: key) == nil {
            return true
        }
        return UserDefaults.standard.bool(forKey: key)
    }

    private static func store(_ value: Bool, key: String) {
        UserDefaults.standard.set(value, forKey: key)
        NotificationCenter.default.post(name: AyuGramPower.didChange, object: nil)
    }

    public static var cap60: Bool {
        get {
            return AyuGramPower.capValue
        }
        set {
            AyuGramPower.capValue = newValue
            AyuGramPower.store(newValue, key: AyuGramPower.capKey)
        }
    }

    public static var thermalAdaptive: Bool {
        get {
            return AyuGramPower.thermalValue
        }
        set {
            AyuGramPower.thermalValue = newValue
            AyuGramPower.store(newValue, key: AyuGramPower.thermalKey)
            NotificationCenter.default.post(name: ProcessInfo.thermalStateDidChangeNotification, object: nil)
        }
    }

    public static var backgroundPause: Bool {
        get {
            return AyuGramPower.backgroundValue
        }
        set {
            AyuGramPower.backgroundValue = newValue
            AyuGramPower.store(newValue, key: AyuGramPower.backgroundKey)
            if !newValue {
                AyuGramBackgroundLean.update(isActive: false)
            }
        }
    }

    public static var heatGuard: Bool {
        get {
            return AyuGramPower.heatGuardValue
        }
        set {
            AyuGramPower.heatGuardValue = newValue
            AyuGramPower.store(newValue, key: AyuGramPower.heatGuardKey)
        }
    }
}

public enum AyuGramPowerRule: String, CaseIterable {
    case frameRate
    case resolution
    case blur
    case metal
    case motion
    case effects
    case orbits
    case profileVideo
    case chatVideo
    case badge

    public var defaultLevel: Int {
        switch self {
        case .frameRate, .resolution, .blur:
            return 1
        case .metal, .motion, .effects, .chatVideo, .badge:
            return 2
        case .orbits, .profileVideo:
            return 3
        }
    }

    public var valueOptions: [Int] {
        switch self {
        case .frameRate:
            return [30, 45, 60, 90]
        case .resolution:
            return [50, 67, 75, 85]
        default:
            return []
        }
    }

    public var defaultValue: Int? {
        switch self {
        case .frameRate:
            return 60
        case .resolution:
            return 67
        default:
            return nil
        }
    }
}

public struct AyuGramPowerRuleConfig: Codable, Equatable {
    public var enabled: Bool
    public var level: Int
    public var value: Int?

    public init(enabled: Bool, level: Int, value: Int?) {
        self.enabled = enabled
        self.level = level
        self.value = value
    }

    public static func defaults(_ rule: AyuGramPowerRule) -> AyuGramPowerRuleConfig {
        return AyuGramPowerRuleConfig(enabled: true, level: rule.defaultLevel, value: rule.defaultValue)
    }
}

extension AyuGramPower {
    private static let rulesKey = "ayuGram.power.rules.v1"
    private static let lowPowerKey = "ayuGram.power.lowPowerAsHeat"
    private static let rulesLock = NSLock()
    private static var rulesCache: [String: AyuGramPowerRuleConfig]?
    private static var lowPowerValue: Bool = AyuGramPower.loadLowPower()

    private static func loadLowPower() -> Bool {
        if UserDefaults.standard.object(forKey: AyuGramPower.lowPowerKey) == nil {
            return true
        }
        return UserDefaults.standard.bool(forKey: AyuGramPower.lowPowerKey)
    }

    private static func loadRules() -> [String: AyuGramPowerRuleConfig] {
        if let cached = AyuGramPower.rulesCache {
            return cached
        }
        var result: [String: AyuGramPowerRuleConfig] = [:]
        if let data = UserDefaults.standard.data(forKey: AyuGramPower.rulesKey), let decoded = try? JSONDecoder().decode([String: AyuGramPowerRuleConfig].self, from: data) {
            result = decoded
        }
        AyuGramPower.rulesCache = result
        return result
    }

    public static var lowPowerAsHeat: Bool {
        get {
            return AyuGramPower.lowPowerValue
        }
        set {
            AyuGramPower.lowPowerValue = newValue
            UserDefaults.standard.set(newValue, forKey: AyuGramPower.lowPowerKey)
            NotificationCenter.default.post(name: AyuGramPower.didChange, object: nil)
            NotificationCenter.default.post(name: ProcessInfo.thermalStateDidChangeNotification, object: nil)
        }
    }

    public static func rule(_ rule: AyuGramPowerRule) -> AyuGramPowerRuleConfig {
        AyuGramPower.rulesLock.lock()
        let stored = AyuGramPower.loadRules()[rule.rawValue]
        AyuGramPower.rulesLock.unlock()
        guard var config = stored else {
            return AyuGramPowerRuleConfig.defaults(rule)
        }
        config.level = max(1, min(3, config.level))
        if rule.valueOptions.isEmpty {
            config.value = nil
        } else if let value = config.value, !rule.valueOptions.contains(value) {
            config.value = rule.defaultValue
        } else if config.value == nil {
            config.value = rule.defaultValue
        }
        return config
    }

    public static func setRule(_ rule: AyuGramPowerRule, _ config: AyuGramPowerRuleConfig?) {
        AyuGramPower.rulesLock.lock()
        var rules = AyuGramPower.loadRules()
        if let config, config != AyuGramPowerRuleConfig.defaults(rule) {
            rules[rule.rawValue] = config
        } else {
            rules.removeValue(forKey: rule.rawValue)
        }
        AyuGramPower.rulesCache = rules
        if rules.isEmpty {
            UserDefaults.standard.removeObject(forKey: AyuGramPower.rulesKey)
        } else if let data = try? JSONEncoder().encode(rules) {
            UserDefaults.standard.set(data, forKey: AyuGramPower.rulesKey)
        }
        AyuGramPower.rulesLock.unlock()
        NotificationCenter.default.post(name: AyuGramPower.didChange, object: nil)
        NotificationCenter.default.post(name: ProcessInfo.thermalStateDidChangeNotification, object: nil)
    }

    public static var allRulesEnabled: Bool {
        return AyuGramPowerRule.allCases.allSatisfy { AyuGramPower.rule($0).enabled }
    }

    public static func setAllRulesEnabled(_ enabled: Bool) {
        for item in AyuGramPowerRule.allCases {
            var config = AyuGramPower.rule(item)
            if config.enabled != enabled {
                config.enabled = enabled
                AyuGramPower.setRule(item, config)
            }
        }
    }

    public static var heatLevel: Int {
        let info = ProcessInfo.processInfo
        switch info.thermalState {
        case .critical:
            return 3
        case .serious:
            return 2
        case .fair:
            return 1
        default:
            return info.isLowPowerModeEnabled && AyuGramPower.lowPowerAsHeat ? 1 : 0
        }
    }

    public static func limitLevel(_ rule: AyuGramPowerRule) -> Int? {
        guard AyuGramPower.thermalAdaptive else {
            return nil
        }
        let config = AyuGramPower.rule(rule)
        guard config.enabled else {
            return nil
        }
        let level = AyuGramPower.heatLevel
        if level >= config.level {
            return level - config.level
        }
        return nil
    }

    public static func limits(_ rule: AyuGramPowerRule) -> Bool {
        return AyuGramPower.limitLevel(rule) != nil
    }

    public static var maxFramesPerSecond: Int {
        guard let steps = AyuGramPower.limitLevel(.frameRate) else {
            return 120
        }
        let base = AyuGramPower.rule(.frameRate).value ?? 60
        var value = base
        for _ in 0 ..< steps {
            value = value / 2
        }
        return max(min(30, base), value)
    }

    public static var effectScale: Double {
        guard let steps = AyuGramPower.limitLevel(.resolution) else {
            return 1.0
        }
        var value = Double(AyuGramPower.rule(.resolution).value ?? 67) / 100.0
        for _ in 0 ..< steps {
            value *= 0.75
        }
        return max(0.35, value)
    }
}
