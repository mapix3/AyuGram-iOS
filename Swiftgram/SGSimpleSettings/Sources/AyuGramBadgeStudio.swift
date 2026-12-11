import Foundation

private extension KeyedDecodingContainer {
    func ayuValue<T: Decodable>(_ key: Key, _ fallback: T) -> T {
        return ((try? self.decodeIfPresent(T.self, forKey: key)) ?? nil) ?? fallback
    }
}

public struct AyuBadgeLayer: Codable, Equatable {
    public enum Kind: String, Codable {
        case text
        case image
        case symbol
        case logo
    }

    public var id: String
    public var kind: Kind
    public var hidden: Bool = false
    public var x: Double = 0.0
    public var y: Double = 0.0
    public var scale: Double = 1.0
    public var rotation: Double = 0.0
    public var opacity: Double = 1.0
    public var text: String = ""
    public var font: String = ""
    public var size: Double = 12.0
    public var weight: Int = 3
    public var italic: Bool = false
    public var color: String = "FFFFFF"
    public var color2: String = ""
    public var stroke: Double = 0.0
    public var strokeColor: String = "000000"
    public var tracking: Double = 0.0
    public var glow: Double = 0.0
    public var glowColor: String = "FFFFFF"
    public var shadow: Double = 0.0
    public var file: String = ""
    public var fill: Bool = false
    public var corner: Double = 0.0
    public var tint: String = ""
    public var symbol: String = ""
    public var motion: Int = 0
    public var motionAmount: Double = 1.0
    public var motionDelay: Double = 0.0

    public static let motionCount = 10

    public init(kind: Kind) {
        self.id = UUID().uuidString.lowercased()
        self.kind = kind
        switch kind {
        case .text:
            self.text = "AYUGRAM"
        case .symbol:
            self.symbol = "sparkles"
            self.size = 11.0
        case .logo:
            self.size = 12.0
        case .image:
            break
        }
    }

    private enum CodingKeys: String, CodingKey {
        case id, kind, hidden, x, y, scale, rotation, opacity, text, font, size, weight, italic, color, color2, stroke, strokeColor, tracking, glow, glowColor, shadow, file, fill, corner, tint, symbol, motion, motionAmount, motionDelay
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.id = c.ayuValue(.id, UUID().uuidString.lowercased())
        self.kind = c.ayuValue(.kind, Kind.text)
        self.hidden = c.ayuValue(.hidden, false)
        self.x = c.ayuValue(.x, 0.0)
        self.y = c.ayuValue(.y, 0.0)
        self.scale = c.ayuValue(.scale, 1.0)
        self.rotation = c.ayuValue(.rotation, 0.0)
        self.opacity = c.ayuValue(.opacity, 1.0)
        self.text = c.ayuValue(.text, "")
        self.font = c.ayuValue(.font, "")
        self.size = c.ayuValue(.size, 12.0)
        self.weight = c.ayuValue(.weight, 3)
        self.italic = c.ayuValue(.italic, false)
        self.color = c.ayuValue(.color, "FFFFFF")
        self.color2 = c.ayuValue(.color2, "")
        self.stroke = c.ayuValue(.stroke, 0.0)
        self.strokeColor = c.ayuValue(.strokeColor, "000000")
        self.tracking = c.ayuValue(.tracking, 0.0)
        self.glow = c.ayuValue(.glow, 0.0)
        self.glowColor = c.ayuValue(.glowColor, "FFFFFF")
        self.shadow = c.ayuValue(.shadow, 0.0)
        self.file = c.ayuValue(.file, "")
        self.fill = c.ayuValue(.fill, false)
        self.corner = c.ayuValue(.corner, 0.0)
        self.tint = c.ayuValue(.tint, "")
        self.symbol = c.ayuValue(.symbol, "")
        self.motion = max(0, min(AyuBadgeLayer.motionCount - 1, c.ayuValue(.motion, 0)))
        self.motionAmount = max(0.2, min(2.0, c.ayuValue(.motionAmount, 1.0)))
        self.motionDelay = max(0.0, min(1.0, c.ayuValue(.motionDelay, 0.0)))
    }
}

public struct AyuBadgeDocument: Codable, Equatable {
    public static let maxLayers = 16
    public static let maxPictures = 6
    public static let widthRange: ClosedRange<Double> = 60.0 ... 124.0
    public static let heightRange: ClosedRange<Double> = 18.0 ... 30.0

    public var id: String
    public var name: String
    public var width: Double = 108.0
    public var height: Double = 23.0
    public var corner: Double = 1.0
    public var background: Int = 2
    public var colors: [String] = ["30264A", "5B3FA8"]
    public var angle: Double = 0.0
    public var border: Double = 0.0
    public var borderColor: String = "FFFFFF"
    public var gloss: Bool = false
    public var sparkles: Int = 0
    public var sparkleColor: String = "FFFFFF"
    public var effect: Int = 0
    public var speed: Double = 1.0
    public var layers: [AyuBadgeLayer] = []
    public var updated: Double = 0.0

    public var isAnimated: Bool {
        return self.effect != 0 || self.layers.contains(where: { !$0.hidden && $0.motion != 0 })
    }

    public init(name: String) {
        self.id = "badge-" + UUID().uuidString.lowercased()
        self.name = name
    }

    private enum CodingKeys: String, CodingKey {
        case id, name, width, height, corner, background, colors, angle, border, borderColor, gloss, sparkles, sparkleColor, effect, speed, layers, updated
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.id = c.ayuValue(.id, "badge-" + UUID().uuidString.lowercased())
        self.name = c.ayuValue(.name, "")
        self.width = min(AyuBadgeDocument.widthRange.upperBound, max(AyuBadgeDocument.widthRange.lowerBound, c.ayuValue(.width, 108.0)))
        self.height = min(AyuBadgeDocument.heightRange.upperBound, max(AyuBadgeDocument.heightRange.lowerBound, c.ayuValue(.height, 23.0)))
        self.corner = c.ayuValue(.corner, 1.0)
        self.background = c.ayuValue(.background, 2)
        let colors: [String] = c.ayuValue(.colors, ["30264A", "5B3FA8"])
        self.colors = colors.isEmpty ? ["30264A"] : Array(colors.prefix(3))
        self.angle = c.ayuValue(.angle, 0.0)
        self.border = c.ayuValue(.border, 0.0)
        self.borderColor = c.ayuValue(.borderColor, "FFFFFF")
        self.gloss = c.ayuValue(.gloss, false)
        self.sparkles = c.ayuValue(.sparkles, 0)
        self.sparkleColor = c.ayuValue(.sparkleColor, "FFFFFF")
        self.effect = c.ayuValue(.effect, 0)
        self.speed = c.ayuValue(.speed, 1.0)
        let layers: [AyuBadgeLayer] = c.ayuValue(.layers, [])
        self.layers = Array(layers.prefix(AyuBadgeDocument.maxLayers))
        self.updated = c.ayuValue(.updated, 0.0)
    }

    public func sameContent(as other: AyuBadgeDocument) -> Bool {
        var a = self
        var b = other
        a.updated = 0.0
        b.updated = 0.0
        return a == b
    }

    public var pictureCount: Int {
        return self.layers.filter { $0.kind == .image }.count
    }
}

private struct AyuBadgePackage: Codable {
    var format: String
    var version: Int
    var document: AyuBadgeDocument
    var assets: [String: String]
}

public final class AyuBadgeStore {
    public static let shared = AyuBadgeStore()
    public static let didChange = Notification.Name("AyuGram.BadgeStore.didChange")
    public static let codePrefix = "ayubadge:"

    private let lock = NSLock()
    private var cache: [AyuBadgeDocument]?

    private init() {
    }

    public var directory: URL? {
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?.appendingPathComponent("AyuBadges", isDirectory: true)
    }

    public static func isValidId(_ id: String) -> Bool {
        return id.hasPrefix("badge-") && id.count <= 64 && id.allSatisfy { $0.isLetter || $0.isNumber || $0 == "-" }
    }

    public static func isValidAsset(_ name: String) -> Bool {
        return !name.isEmpty && name.count <= 64 && !name.hasPrefix(".") && name.allSatisfy { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "." }
    }

    public func badgeDirectory(_ id: String) -> URL? {
        guard AyuBadgeStore.isValidId(id) else {
            return nil
        }
        return self.directory?.appendingPathComponent(id, isDirectory: true)
    }

    public func assetURL(badge id: String, file: String) -> URL? {
        guard AyuBadgeStore.isValidAsset(file) else {
            return nil
        }
        return self.badgeDirectory(id)?.appendingPathComponent("assets", isDirectory: true).appendingPathComponent(file)
    }

    public var documents: [AyuBadgeDocument] {
        self.lock.lock()
        if let cache = self.cache {
            self.lock.unlock()
            return cache
        }
        self.lock.unlock()
        var result: [AyuBadgeDocument] = []
        if let directory = self.directory, let names = try? FileManager.default.contentsOfDirectory(atPath: directory.path) {
            for name in names where AyuBadgeStore.isValidId(name) {
                let folder = directory.appendingPathComponent(name, isDirectory: true)
                let json = folder.appendingPathComponent("badge.json")
                guard let data = try? Data(contentsOf: json), let document = try? JSONDecoder().decode(AyuBadgeDocument.self, from: data), document.id == name else {
                    let attributes = try? FileManager.default.attributesOfItem(atPath: folder.path)
                    if let date = attributes?[.modificationDate] as? Date, Date().timeIntervalSince(date) > 24.0 * 60.0 * 60.0 {
                        try? FileManager.default.removeItem(at: folder)
                    }
                    continue
                }
                result.append(document)
            }
        }
        result.sort { $0.updated > $1.updated }
        self.lock.lock()
        self.cache = result
        self.lock.unlock()
        return result
    }

    public func document(id: String) -> AyuBadgeDocument? {
        return self.documents.first { $0.id == id }
    }

    public func storeAsset(badge id: String, data: Data, ext: String) -> String? {
        guard let folder = self.badgeDirectory(id)?.appendingPathComponent("assets", isDirectory: true) else {
            return nil
        }
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let name = "p-" + String(UUID().uuidString.lowercased().prefix(12)) + "." + ext
        do {
            try data.write(to: folder.appendingPathComponent(name), options: .atomic)
            return name
        } catch {
            return nil
        }
    }

    public func copyAssets(from source: String, to target: String) {
        guard let from = self.badgeDirectory(source)?.appendingPathComponent("assets", isDirectory: true), let to = self.badgeDirectory(target)?.appendingPathComponent("assets", isDirectory: true) else {
            return
        }
        try? FileManager.default.createDirectory(at: to, withIntermediateDirectories: true)
        for name in (try? FileManager.default.contentsOfDirectory(atPath: from.path)) ?? [] where AyuBadgeStore.isValidAsset(name) {
            let destination = to.appendingPathComponent(name)
            if !FileManager.default.fileExists(atPath: destination.path) {
                try? FileManager.default.copyItem(at: from.appendingPathComponent(name), to: destination)
            }
        }
    }

    @discardableResult
    public func save(_ document: AyuBadgeDocument) -> AyuBadgeDocument {
        var document = document
        document.updated = Date().timeIntervalSince1970
        guard let folder = self.badgeDirectory(document.id) else {
            return document
        }
        let assets = folder.appendingPathComponent("assets", isDirectory: true)
        try? FileManager.default.createDirectory(at: assets, withIntermediateDirectories: true)
        if let data = try? JSONEncoder().encode(document) {
            try? data.write(to: folder.appendingPathComponent("badge.json"), options: .atomic)
        }
        let used = Set(document.layers.compactMap { $0.kind == .image ? $0.file : nil })
        for name in (try? FileManager.default.contentsOfDirectory(atPath: assets.path)) ?? [] where !used.contains(name) {
            try? FileManager.default.removeItem(at: assets.appendingPathComponent(name))
        }
        self.invalidate()
        return document
    }

    public func discardDraft(_ document: AyuBadgeDocument, saved: AyuBadgeDocument?) {
        guard let folder = self.badgeDirectory(document.id) else {
            return
        }
        if let saved {
            let assets = folder.appendingPathComponent("assets", isDirectory: true)
            let used = Set(saved.layers.compactMap { $0.kind == .image ? $0.file : nil })
            for name in (try? FileManager.default.contentsOfDirectory(atPath: assets.path)) ?? [] where !used.contains(name) {
                try? FileManager.default.removeItem(at: assets.appendingPathComponent(name))
            }
        } else if !FileManager.default.fileExists(atPath: folder.appendingPathComponent("badge.json").path) {
            try? FileManager.default.removeItem(at: folder)
        }
    }

    public func delete(id: String) {
        if let folder = self.badgeDirectory(id) {
            try? FileManager.default.removeItem(at: folder)
        }
        if AyuGramPersonalization.shared.settings.appBadgeStudio == id {
            AyuGramPersonalization.shared.update { $0.appBadgeStudio = "" }
        }
        self.invalidate()
    }

    public func duplicate(_ document: AyuBadgeDocument, name: String) -> AyuBadgeDocument {
        var copy = document
        copy.id = "badge-" + UUID().uuidString.lowercased()
        copy.name = name
        self.copyAssets(from: document.id, to: copy.id)
        return self.save(copy)
    }

    public func exportData(_ document: AyuBadgeDocument) -> Data? {
        var assets: [String: String] = [:]
        for layer in document.layers where layer.kind == .image {
            if let url = self.assetURL(badge: document.id, file: layer.file), let data = try? Data(contentsOf: url) {
                assets[layer.file] = data.base64EncodedString()
            }
        }
        return try? JSONEncoder().encode(AyuBadgePackage(format: "ayubadge", version: 1, document: document, assets: assets))
    }

    public func exportCode(_ document: AyuBadgeDocument) -> String? {
        return self.exportData(document).map { AyuBadgeStore.codePrefix + $0.base64EncodedString() }
    }

    public func importDocument(data: Data) -> AyuBadgeDocument? {
        var payload = data
        if let text = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines), text.hasPrefix(AyuBadgeStore.codePrefix), let decoded = Data(base64Encoded: String(text.dropFirst(AyuBadgeStore.codePrefix.count))) {
            payload = decoded
        }
        guard payload.count < 24 * 1024 * 1024 else {
            return nil
        }
        if let root = (try? JSONSerialization.jsonObject(with: payload)) as? [String: Any], (root["format"] as? String) != "ayubadge" {
            return self.importGhostgram(root)
        }
        guard payload.count < 6 * 1024 * 1024, let package = try? JSONDecoder().decode(AyuBadgePackage.self, from: payload), package.format == "ayubadge" else {
            return nil
        }
        var document = package.document
        document.id = "badge-" + UUID().uuidString.lowercased()
        var layers: [AyuBadgeLayer] = []
        var pictures = 0
        for var layer in document.layers {
            if layer.kind == .image {
                guard pictures < AyuBadgeDocument.maxPictures, AyuBadgeStore.isValidAsset(layer.file), let encoded = package.assets[layer.file], let bytes = Data(base64Encoded: encoded), bytes.count < 1024 * 1024 else {
                    continue
                }
                let ext = (layer.file as NSString).pathExtension.lowercased() == "jpg" ? "jpg" : "png"
                guard let stored = self.storeAsset(badge: document.id, data: bytes, ext: ext) else {
                    continue
                }
                layer.file = stored
                pictures += 1
            }
            layer.id = UUID().uuidString.lowercased()
            layers.append(layer)
        }
        document.layers = layers
        return self.save(document)
    }

    public func invalidate() {
        self.lock.lock()
        self.cache = nil
        self.lock.unlock()
        NotificationCenter.default.post(name: AyuBadgeStore.didChange, object: self)
    }
}
