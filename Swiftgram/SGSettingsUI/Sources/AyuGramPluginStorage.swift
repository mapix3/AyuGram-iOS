import Foundation

final class AyuGramPluginStorage {
    private let manager = FileManager.default
    private let destination: URL
    private let staging: URL
    private let next: URL
    private let previous: URL
    private var swapped = false
    private var backedUp = false

    static func validId(_ id: String) -> Bool {
        let key = id.lowercased()
        return !id.isEmpty && id != "." && id != ".." && id.count <= 80 && key != "plugins.json" && !key.hasPrefix("python-cache-") && !key.hasPrefix(".ayu-install-") && id.allSatisfy { $0.isLetter || $0.isNumber || $0 == "." || $0 == "-" || $0 == "_" }
    }

    static func child(_ relative: String, in root: URL, allowRoot: Bool = false) -> URL? {
        guard root.isFileURL, relative.utf8.count <= 4096, !relative.utf8.contains(0) else { return nil }
        let parts = relative.utf8.split(separator: 47).map { String(decoding: $0, as: UTF8.self) }.filter { $0 != "." }
        guard (allowRoot || !parts.isEmpty), parts.count <= 128, !parts.contains("..") else { return nil }
        var current = root
        for index in 0...parts.count {
            if index > 0 {
                current = current.appendingPathComponent(parts[index - 1], isDirectory: false)
            }
            do {
                let attributes = try FileManager.default.attributesOfItem(atPath: current.path)
                let type = attributes[.type] as? FileAttributeType
                guard type == .typeDirectory || (index > 0 && index == parts.count && type == .typeRegular) else { return nil }
            } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
                continue
            } catch {
                return nil
            }
        }
        return current
    }

    init(base: URL, id: String) throws {
        guard Self.validId(id) else {
            throw CocoaError(.fileWriteInvalidFileName)
        }
        self.destination = base.appendingPathComponent(id, isDirectory: true)
        self.staging = base.appendingPathComponent(".ayu-install-" + UUID().uuidString, isDirectory: true)
        self.next = self.staging.appendingPathComponent("next", isDirectory: true)
        self.previous = self.staging.appendingPathComponent("previous", isDirectory: true)
    }

    func activate(source: String, python: Bool, files: URL?, entry packaged: String? = nil) throws {
        guard packaged != nil || !source.isEmpty, !self.swapped, !self.backedUp else {
            throw CocoaError(.fileWriteUnknown)
        }
        do {
            try self.manager.createDirectory(at: self.next, withIntermediateDirectories: true)
            let entry = python ? "main.py" : "main.js"
            var reserved = Set(["kv.json"])
            if packaged == nil {
                reserved.insert(entry)
            }
            if self.manager.fileExists(atPath: self.destination.path) {
                let values = try self.destination.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
                guard values.isDirectory == true, values.isSymbolicLink != true else {
                    throw CocoaError(.fileWriteInvalidFileName)
                }
                for name in ["kv.json", "files", "site-packages"] {
                    let existing = self.destination.appendingPathComponent(name)
                    if self.manager.fileExists(atPath: existing.path) {
                        try self.manager.copyItem(at: existing, to: self.next.appendingPathComponent(name))
                        reserved.insert(name)
                    }
                }
            }
            if let files {
                for item in try self.manager.contentsOfDirectory(at: files, includingPropertiesForKeys: nil) {
                    guard !reserved.contains(item.lastPathComponent.lowercased()) else {
                        continue
                    }
                    try self.manager.copyItem(at: item, to: self.next.appendingPathComponent(item.lastPathComponent))
                }
            }
            if let packaged {
                guard let main = Self.child(packaged, in: self.next), self.manager.fileExists(atPath: main.path) else {
                    throw CocoaError(.fileReadNoSuchFile)
                }
            } else {
                try source.write(to: self.next.appendingPathComponent(entry), atomically: true, encoding: .utf8)
            }
            if self.manager.fileExists(atPath: self.destination.path) {
                try self.manager.moveItem(at: self.destination, to: self.previous)
                self.backedUp = true
            }
            try self.manager.moveItem(at: self.next, to: self.destination)
            self.swapped = true
        } catch {
            try self.rollback()
            throw error
        }
    }

    func rollback() throws {
        if self.swapped {
            try self.manager.moveItem(at: self.destination, to: self.next)
            self.swapped = false
        }
        if self.backedUp {
            try self.manager.moveItem(at: self.previous, to: self.destination)
            self.backedUp = false
        }
        self.finish()
    }

    func finish() {
        try? self.manager.removeItem(at: self.staging)
    }
}

final class AyuGramPluginResources {
    static let byteLimit = 64 * 1024 * 1024
    static let entryLimit = 2048
    private let temporary: URL
    private(set) var root: URL

    init() throws {
        self.temporary = FileManager.default.temporaryDirectory.appendingPathComponent("ayugram-plugin-" + UUID().uuidString, isDirectory: true)
        self.root = self.temporary
        try FileManager.default.createDirectory(at: self.temporary, withIntermediateDirectories: false)
    }

    deinit {
        try? FileManager.default.removeItem(at: self.temporary)
    }

    func unpack(_ entries: [(path: String, size: Int)], extract: ([String: URL]) throws -> Void) throws {
        let manager = FileManager.default
        guard !entries.isEmpty, entries.count <= Self.entryLimit else { throw CocoaError(.fileReadCorruptFile) }
        var remaining = Self.byteLimit
        var names = Set<String>()
        var files: [(path: String, size: Int, target: URL)] = []
        for entry in entries {
            guard entry.size >= 0, entry.size <= remaining, !entry.path.hasPrefix("/"), !entry.path.contains("\\"),
                  let target = AyuGramPluginStorage.child(entry.path, in: self.temporary),
                  names.insert(target.path.lowercased()).inserted else { throw CocoaError(.fileReadCorruptFile) }
            remaining -= entry.size
            if entry.path.hasSuffix("/") {
                guard entry.size == 0 else { throw CocoaError(.fileReadCorruptFile) }
                try manager.createDirectory(at: target, withIntermediateDirectories: true)
            } else {
                files.append((entry.path, entry.size, target))
            }
        }
        for file in files {
            try manager.createDirectory(at: file.target.deletingLastPathComponent(), withIntermediateDirectories: true)
            guard !manager.fileExists(atPath: file.target.path) else { throw CocoaError(.fileReadCorruptFile) }
        }
        try extract(Dictionary(files.map { ($0.path, $0.target) }, uniquingKeysWith: { first, _ in first }))
        for file in files {
            let attributes = try manager.attributesOfItem(atPath: file.target.path)
            guard attributes[.type] as? FileAttributeType == .typeRegular,
                  (attributes[.size] as? NSNumber)?.intValue == file.size else { throw CocoaError(.fileReadCorruptFile) }
        }
        let items = try manager.contentsOfDirectory(at: self.temporary, includingPropertiesForKeys: [.isDirectoryKey])
        if items.count == 1, try items[0].resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true {
            self.root = items[0]
        }
    }
}
