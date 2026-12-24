import Foundation

@main
enum AyuGramPluginStorageTests {
    static func main() throws {
        let fm = FileManager.default
        let base = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        defer { try? fm.removeItem(at: base) }
        let directory = base.appendingPathComponent("py.sample")
        let file = directory.appendingPathComponent("main.py")
        let settings = directory.appendingPathComponent("kv.json")
        let files = directory.appendingPathComponent("files")
        let local = files.appendingPathComponent("note.txt")
        let resources = base.appendingPathComponent("package")
        let update = try AyuGramPluginStorage(base: base, id: "py.sample")
        try fm.createDirectory(at: files, withIntermediateDirectories: true)
        try fm.createDirectory(at: resources, withIntermediateDirectories: true)
        try "old".write(to: file, atomically: true, encoding: .utf8)
        try "{}".write(to: settings, atomically: true, encoding: .utf8)
        try "data".write(to: local, atomically: true, encoding: .utf8)
        try "ignored".write(to: resources.appendingPathComponent("kv.json"), atomically: true, encoding: .utf8)
        try "new asset".write(to: resources.appendingPathComponent("asset.txt"), atomically: true, encoding: .utf8)
        let read: (URL) -> String? = { try? String(contentsOf: $0, encoding: .utf8) }
        try update.activate(source: "new", python: true, files: resources)
        precondition(read(file) == "new")
        precondition(read(settings) == "{}" && read(local) == "data")
        precondition(read(directory.appendingPathComponent("asset.txt")) == "new asset")
        try "changed".write(to: local, atomically: true, encoding: .utf8)
        try update.rollback()
        precondition(read(file) == "old" && read(settings) == "{}" && read(local) == "data")
        precondition(read(directory.appendingPathComponent("asset.txt")) == nil)
        let failed = try AyuGramPluginStorage(base: base, id: "py.sample")
        do {
            try failed.activate(source: "bad", python: true, files: base.appendingPathComponent("missing"))
            preconditionFailure("Missing stage source was accepted")
        } catch {
            precondition(read(file) == "old" && read(local) == "data")
        }
        let success = try AyuGramPluginStorage(base: base, id: "py.sample")
        try success.activate(source: "final", python: true, files: nil)
        success.finish()
        precondition(read(file) == "final" && read(settings) == "{}" && read(local) == "data")
        let fresh = try AyuGramPluginStorage(base: base, id: "sample.js")
        try fresh.activate(source: "new", python: false, files: nil)
        precondition(read(base.appendingPathComponent("sample.js/main.js")) == "new")
        try fresh.rollback()
        precondition(!fm.fileExists(atPath: base.appendingPathComponent("sample.js").path))
        let remaining = try fm.contentsOfDirectory(atPath: base.path)
        precondition(Set(remaining) == ["py.sample", "package"])
        for key in ["", ".", "..", "plugins.json", "PLUGINS.JSON", "python-cache-1", "a/b"] {
            precondition(!AyuGramPluginStorage.validId(key))
        }
        precondition(AyuGramPluginStorage.child("note.txt", in: files)?.path == local.path)
        precondition(AyuGramPluginStorage.child("/", in: files, allowRoot: true)?.path == files.path)
        precondition(AyuGramPluginStorage.child(".", in: files) == nil)
        precondition(AyuGramPluginStorage.child("note.txt/child", in: files) == nil)
        precondition(AyuGramPluginStorage.child("new/note.txt", in: files)?.lastPathComponent == "note.txt")
        let extracted = try testResources()
        precondition(!fm.fileExists(atPath: extracted.path))
        for entries: [(path: String, size: Int)] in [
            [("notes.txt", AyuGramPluginResources.byteLimit), ("extra.txt", 1)],
            [("readme.txt", 1), ("README.txt", 2)],
            Array(repeating: ("item", 0), count: AyuGramPluginResources.entryLimit + 1)
        ] {
            let archive = try AyuGramPluginResources()
            do {
                try archive.unpack(entries) { _ in preconditionFailure("Expected preflight rejection") }
                preconditionFailure("Invalid resource manifest accepted")
            } catch {
                precondition((error as? CocoaError)?.code == .fileReadCorruptFile)
            }
        }
        print("Plugin import, staging, data preservation and rollback passed")
    }

    static func testResources() throws -> URL {
        let archive = try AyuGramPluginResources()
        defer { withExtendedLifetime(archive) {} }
        let folder = archive.root
        let contents = ["Sample/plugin.json": "{}", "Sample/files/label.txt": "Hello"]
        let entries = [("Sample/", 0)] + contents.map { ($0.key, $0.value.utf8.count) }
        try archive.unpack(entries) { targets in
            for (name, target) in targets {
                try contents[name]!.write(to: target, atomically: true, encoding: .utf8)
            }
        }
        precondition(archive.root.lastPathComponent == "Sample")
        let label = archive.root.appendingPathComponent("files/label.txt")
        precondition((try? String(contentsOf: label, encoding: .utf8)) == "Hello")
        return folder
    }
}
