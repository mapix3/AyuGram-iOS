import Foundation

final class AyuGramPluginCrashGuard {
    private struct Record: Codable {
        var loading: [String] = []
        var failures: [String: Int] = [:]
    }

    private let url: URL
    private let lock = NSLock()
    private var record = Record()

    init(url: URL) {
        self.url = url
        if let data = try? Data(contentsOf: url), let record = try? JSONDecoder().decode(Record.self, from: data) {
            self.record = record
        }
        guard !self.record.loading.isEmpty else {
            return
        }
        for id in Set(self.record.loading) {
            self.record.failures[id, default: 0] += 1
        }
        self.record.loading.removeAll()
        self.save()
    }

    private func save() {
        guard let data = try? JSONEncoder().encode(self.record) else {
            return
        }
        try? FileManager.default.createDirectory(at: self.url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: self.url, options: .atomic)
    }

    private func change(_ body: (inout Record) -> Void) {
        self.lock.lock()
        body(&self.record)
        self.save()
        self.lock.unlock()
    }

    func failures(_ id: String) -> Int {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return self.record.failures[id] ?? 0
    }

    func began(_ id: String) {
        self.change { record in
            if !record.loading.contains(id) {
                record.loading.append(id)
            }
        }
    }

    func ended(_ id: String) {
        self.change { record in
            record.loading.removeAll(where: { $0 == id })
        }
    }

    func survived(_ id: String) {
        self.change { record in
            record.loading.removeAll(where: { $0 == id })
            record.failures.removeValue(forKey: id)
        }
    }

    func paused() {
        self.change { record in
            record.loading.removeAll()
        }
    }
}
