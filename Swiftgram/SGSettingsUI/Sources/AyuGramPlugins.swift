import Foundation

public let ayuGramPythonKind = "python"

public let ayuGramPluginPermissions: [String] = ["messages.read", "messages.send", "messages.intercept", "account.basic", "ui.inject", "network.client", "notifications", "translate"]

let ayuGramPythonPermissions: [String] = ["messages.read", "messages.send", "messages.intercept", "account.basic", "ui.inject", "network.client", "notifications", "telegram.api"]

public struct AyuGramPluginInfo: Codable, Equatable {
    public var id: String
    public var name: String
    public var version: String
    public var description: String
    public var author: String
    public var permissions: [String]
    public var domains: [String]
    public var enabled: Bool
    public var installedAt: Double
    public var kind: String?
    public var launchFailed: Bool?
    public var entry: String?
    public var denied: [String]?
    public var forged: String?

    public var isPython: Bool {
        return self.kind == ayuGramPythonKind
    }
}

public struct AyuGramPluginMenuItem: Equatable {
    let runtimeToken: UUID
    public let pluginId: String
    public let itemId: String
    public var title: String
    public let hookName: String
    public let locations: [String]
    public var icon: String?
    public var subtitle: String?
    public var priority: Int
    var isConditional: Bool
    var isDynamic: Bool

    init(runtimeToken: UUID, pluginId: String, itemId: String, title: String, hookName: String, locations: [String]) {
        self.runtimeToken = runtimeToken
        self.pluginId = pluginId
        self.itemId = itemId
        self.title = title
        self.hookName = hookName
        self.locations = locations
        self.priority = 0
        self.isConditional = false
        self.isDynamic = false
    }

    func option(_ value: [String: Any]) -> AyuGramPluginMenuItem? {
        guard let id = value.text("id"), let title = value.text("title"), !title.isEmpty else {
            return nil
        }
        var result = AyuGramPluginMenuItem(runtimeToken: self.runtimeToken, pluginId: self.pluginId, itemId: self.itemId + "/" + id, title: String(title.prefix(60)), hookName: self.hookName, locations: self.locations)
        result.icon = value.text("icon")
        result.priority = self.priority
        return result
    }
}

public struct AyuGramPluginPackage {
    public var info: AyuGramPluginInfo
    public let source: String
    let resources: AyuGramPluginResources?
    public var files: URL? { self.resources?.root }
}

public enum AyuGramPluginParseError: Error {
    case notPlugin
    case password(isWrong: Bool)
    case noSource
}

func ayuGramPluginId(cleaning id: String) -> String {
    return String(id.filter { $0.isLetter || $0.isNumber || $0 == "." || $0 == "-" || $0 == "_" }.prefix(80))
}

func ayuGramPluginId(from name: String) -> String {
    return name.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: "-")
}

func ayuGramPythonPluginInfo(id: String, name: String, version: String, description: String, author: String) -> AyuGramPluginInfo {
    let cleaned = ayuGramPluginId(cleaning: id)
    return AyuGramPluginInfo(id: cleaned.isEmpty ? UUID().uuidString : AyuGramPythonRuntime.prefix + cleaned, name: String(name.prefix(60)), version: String(version.prefix(24)), description: String(description.prefix(300)), author: String(author.prefix(80)), permissions: ayuGramPythonPermissions, domains: ["*"], enabled: true, installedAt: Date().timeIntervalSince1970, kind: ayuGramPythonKind)
}

public func ayuGramParsePythonPluginSource(_ source: String, fallbackName: String) -> AyuGramPluginInfo {
    let fields = ayuGramPythonMetadata(source)
    let name = fields["name"].flatMap { $0.isEmpty ? nil : $0 } ?? fallbackName
    return ayuGramPythonPluginInfo(id: fields["id"] ?? ayuGramPluginId(from: name), name: name, version: fields["version"] ?? "1.0", description: fields["description"] ?? "", author: fields["author"] ?? "")
}

public func ayuGramParsePluginSource(_ source: String, fallbackName: String) -> AyuGramPluginInfo {
    var fields: [String: String] = [:]
    for raw in source.components(separatedBy: .newlines).prefix(60) {
        let line = raw.trimmingCharacters(in: .whitespaces)
        guard line.hasPrefix("//") else {
            if line.isEmpty || line.hasPrefix("/*") || line.hasPrefix("*") {
                continue
            }
            break
        }
        let body = line.dropFirst(2).trimmingCharacters(in: .whitespaces)
        guard body.hasPrefix("@") else {
            continue
        }
        let parts = body.dropFirst().split(separator: " ", maxSplits: 1).map(String.init)
        if parts.count == 2 {
            fields[parts[0].lowercased()] = parts[1].trimmingCharacters(in: .whitespaces)
        }
    }
    let name = fields["name"] ?? fallbackName
    let split: (String?) -> [String] = { value in
        return (value ?? "").components(separatedBy: CharacterSet(charactersIn: ", ")).map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }
    let rawId = fields["id"] ?? ayuGramPluginId(from: name)
    let id = ayuGramPluginId(cleaning: rawId.isEmpty ? UUID().uuidString : rawId)
    return AyuGramPluginInfo(id: id.isEmpty ? UUID().uuidString : id, name: String(name.prefix(60)), version: fields["version"] ?? "1.0", description: String((fields["description"] ?? "").prefix(300)), author: fields["author"] ?? "", permissions: split(fields["permissions"]).filter { ayuGramPluginPermissions.contains($0) }, domains: split(fields["domains"]).filter { $0.contains(".") }, enabled: true, installedAt: Date().timeIntervalSince1970)
}

public func ayuGramReadPluginPackage(at url: URL, password: String? = nil) throws -> AyuGramPluginPackage {
    guard url.isFileURL, let attributes = try? FileManager.default.attributesOfItem(atPath: url.path),
          attributes[.type] as? FileAttributeType == .typeRegular,
          let size = (attributes[.size] as? NSNumber)?.intValue, size > 0, size <= AyuGramPluginResources.byteLimit else {
        throw AyuGramPluginParseError.notPlugin
    }
    let lower = url.pathExtension.lowercased()
    if lower == "py" || lower == "plugin" || lower == "txt" || lower == "js" {
        if let data = try? Data(contentsOf: url), data.count >= 2, !(data[0] == 0x50 && data[1] == 0x4B), let source = String(data: data, encoding: .utf8), !source.isEmpty {
            if ayuGramLooksLikePythonPlugin(source) || ((lower == "py" || lower == "plugin") && ayuGramHasPythonPluginHeader(source)) {
                return AyuGramPluginPackage(info: ayuGramParsePythonPluginSource(source, fallbackName: url.deletingPathExtension().lastPathComponent), source: source, resources: nil)
            }
            if lower == "py" {
                throw AyuGramPluginParseError.notPlugin
            }
        }
    }
    if lower == "js" || lower == "txt" {
        guard let source = try? String(contentsOf: url, encoding: .utf8), !source.isEmpty else {
            throw AyuGramPluginParseError.noSource
        }
        return AyuGramPluginPackage(info: ayuGramParsePluginSource(source, fallbackName: url.deletingPathExtension().lastPathComponent), source: source, resources: nil)
    }
    let resources = try AyuGramPluginResources()
    do {
        let items = try AyuGramPluginArchive.items(at: url)
        guard !items.contains(where: { $0.isLink }) else {
            throw AyuGramPluginParseError.notPlugin
        }
        try resources.unpack(items.map { ($0.path, $0.size) }) { targets in
            try AyuGramPluginArchive.extract(targets, from: url, password: password)
        }
    } catch AyuGramPluginArchive.Failure.password(let isWrong) {
        throw AyuGramPluginParseError.password(isWrong: isWrong)
    } catch {
        throw AyuGramPluginParseError.notPlugin
    }
    let root = resources.root
    if !FileManager.default.fileExists(atPath: root.appendingPathComponent("plugin.json").path) {
        let name = url.deletingPathExtension().lastPathComponent
        if lower == "elyx" || lower == "eaf" || ["refmap", "metainfo", "meta"].contains(where: { title in ["yml", "yaml", "json"].contains(where: { FileManager.default.fileExists(atPath: root.appendingPathComponent(title + "." + $0).path) }) }) {
            return AyuGramPluginPackage(info: ayuGramPythonPluginInfo(id: ayuGramPluginId(from: name), name: name, version: "1.0", description: "", author: ""), source: "", resources: resources)
        }
        if let main = AyuGramPluginStorage.child("main.py", in: root), let source = try? String(contentsOf: main, encoding: .utf8), ayuGramLooksLikePythonPlugin(source) || ayuGramHasPythonPluginHeader(source) {
            return AyuGramPluginPackage(info: ayuGramParsePythonPluginSource(source, fallbackName: name), source: source, resources: resources)
        }
    }
    var manifest: [String: Any] = [:]
    if let data = try? Data(contentsOf: root.appendingPathComponent("plugin.json")), let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
        manifest = object
    }
    let entry = (manifest["main"] as? String) ?? ((manifest["entryPoints"] as? [String: Any])?["main"] as? String) ?? "main.js"
    guard let main = AyuGramPluginStorage.child(entry, in: root), let source = try? String(contentsOf: main, encoding: .utf8), !source.isEmpty else {
        throw AyuGramPluginParseError.noSource
    }
    var info = ayuGramParsePluginSource(source, fallbackName: url.deletingPathExtension().lastPathComponent)
    if let id = manifest["id"] as? String, !id.isEmpty {
        info.id = ayuGramPluginId(cleaning: id)
    }
    if let name = manifest["name"] as? String {
        info.name = String(name.prefix(60))
    }
    if let version = manifest["version"] as? String {
        info.version = version
    }
    if let description = manifest["description"] as? String {
        info.description = String(description.prefix(300))
    }
    if let author = manifest["author"] as? String {
        info.author = author
    }
    if let permissions = manifest["permissions"] as? [Any] {
        info.permissions = permissions.compactMap { item -> String? in
            if let text = item as? String {
                return text
            }
            return (item as? [String: Any])?["id"] as? String
        }.filter { ayuGramPluginPermissions.contains($0) }
    }
    if let domains = manifest["domains"] as? [String] {
        info.domains = domains.filter { $0.contains(".") }
    }
    return AyuGramPluginPackage(info: info, source: source, resources: resources)
}
