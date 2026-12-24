import Foundation

enum AyuGramPluginReply {
    case value(Any?)
    case failure(String)

    static let unloaded = AyuGramPluginReply.failure("unloaded")
    static let arguments = AyuGramPluginReply.failure("bad arguments")

    var json: String {
        switch self {
        case let .value(value):
            let wrapped: [String: Any] = ["value": value ?? NSNull()]
            return AyuGramPluginReply.encode(wrapped) ?? "{\"value\":null}"
        case let .failure(text):
            return AyuGramPluginReply.encode(["error": text]) ?? "{\"error\":\"error\"}"
        }
    }

    static func encode(_ value: Any) -> String? {
        guard JSONSerialization.isValidJSONObject(value), let data = try? JSONSerialization.data(withJSONObject: value) else {
            return nil
        }
        return String(decoding: data, as: UTF8.self)
    }

    static func fragment(_ value: Any) -> String {
        guard let text = AyuGramPluginReply.encode([value]) else {
            return "null"
        }
        return String(text.dropFirst().dropLast())
    }

    static func decode(_ text: String?) -> Any? {
        guard let text, !text.isEmpty, let data = text.data(using: .utf8) else {
            return nil
        }
        return try? JSONSerialization.jsonObject(with: data, options: [.fragmentsAllowed])
    }
}

typealias AyuGramPluginCompletion = (AyuGramPluginReply) -> Void

struct AyuGramPluginArguments {
    let values: [Any]

    init(_ values: [Any]) {
        self.values = values
    }

    init(json: String) {
        self.values = AyuGramPluginReply.decode(json) as? [Any] ?? []
    }

    subscript(_ index: Int) -> Any? {
        guard index < self.values.count, !(self.values[index] is NSNull) else {
            return nil
        }
        return self.values[index]
    }

    func string(_ index: Int) -> String? {
        return AyuGramPluginArguments.string(self[index])
    }

    func int64(_ index: Int) -> Int64? {
        return AyuGramPluginArguments.int64(self[index])
    }

    func int32(_ index: Int) -> Int32? {
        return self.int64(index).flatMap { Int32(exactly: $0) }
    }

    func bool(_ index: Int) -> Bool {
        return (self[index] as? NSNumber)?.boolValue ?? false
    }

    func object(_ index: Int) -> [String: Any] {
        return self[index] as? [String: Any] ?? [:]
    }

    func ids(_ index: Int) -> [Int32] {
        return (self[index] as? [Any] ?? []).compactMap { AyuGramPluginArguments.int64($0).flatMap { Int32(exactly: $0) } }
    }

    static func string(_ value: Any?) -> String? {
        if let value = value as? String {
            return value
        }
        if let value = value as? NSNumber {
            return value.stringValue
        }
        return nil
    }

    static func int64(_ value: Any?) -> Int64? {
        if let value = value as? NSNumber {
            return value.int64Value
        }
        if let value = value as? String {
            return Int64(value)
        }
        return nil
    }
}

extension Dictionary where Key == String, Value == Any {
    func text(_ key: String) -> String? {
        return AyuGramPluginArguments.string(self[key])
    }

    func number(_ key: String) -> Int64? {
        return AyuGramPluginArguments.int64(self[key])
    }

    func real(_ key: String) -> Double? {
        if let value = self[key] as? NSNumber {
            return value.doubleValue
        }
        return (self[key] as? String).flatMap(Double.init)
    }

    func flag(_ key: String) -> Bool {
        return (self[key] as? NSNumber)?.boolValue ?? false
    }
}
