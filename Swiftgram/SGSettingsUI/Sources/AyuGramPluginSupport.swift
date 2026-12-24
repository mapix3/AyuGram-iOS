import Foundation
import SwiftSignalKit

final class AyuGramPluginBox<Value> {
    private let lock = NSLock()
    private var stored: Value?

    init(_ value: Value? = nil) {
        self.stored = value
    }

    var value: Value? {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return self.stored
    }

    func put(_ value: Value) {
        self.lock.lock()
        self.stored = value
        self.lock.unlock()
    }

    func change(_ body: (inout Value?) -> Void) {
        self.lock.lock()
        body(&self.stored)
        self.lock.unlock()
    }

    func take() -> Value? {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        let current = self.stored
        self.stored = nil
        return current
    }
}

func ayuGramPluginOnMain<T>(timeout: Double = 5.0, _ body: @escaping () -> T) -> T? {
    if Thread.isMainThread {
        return body()
    }
    let box = AyuGramPluginBox<T>()
    let semaphore = DispatchSemaphore(value: 0)
    DispatchQueue.main.async {
        box.put(body())
        semaphore.signal()
    }
    guard semaphore.wait(timeout: .now() + timeout) == .success else {
        return nil
    }
    return box.value
}

func ayuGramPluginAwait<T>(_ signal: Signal<T, NoError>, timeout: Double = 10.0) -> T? {
    let box = AyuGramPluginBox<T>()
    let semaphore = DispatchSemaphore(value: 0)
    let disposable = (signal |> take(1)).startStrict(next: { value in
        box.put(value)
    }, completed: {
        semaphore.signal()
    })
    let _ = semaphore.wait(timeout: .now() + timeout)
    disposable.dispose()
    return box.value
}

final class AyuGramPluginStore {
    private let url: URL?
    private let lock = NSLock()
    private var values: [String: Any] = [:]
    private var loaded = false
    private var closed = false

    init(url: URL?) {
        self.url = url
    }

    private func access<T>(_ body: () -> T) -> T {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        if !self.loaded {
            self.loaded = true
            if let url = self.url, let data = try? Data(contentsOf: url), let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                self.values = object
            }
        }
        return body()
    }

    private func save() {
        guard !self.closed, let url = self.url, JSONSerialization.isValidJSONObject(self.values), let data = try? JSONSerialization.data(withJSONObject: self.values) else {
            return
        }
        try? data.write(to: url, options: .atomic)
    }

    func value(_ key: String) -> Any? {
        return self.access {
            return self.values[key]
        }
    }

    func set(_ key: String, _ value: Any?) {
        self.access {
            if let value, !(value is NSNull) {
                self.values[key] = value
            } else if self.values.removeValue(forKey: key) == nil {
                return
            }
            self.save()
        }
    }

    func keys(_ prefix: String) -> [String] {
        return self.access {
            return self.values.keys.filter { prefix.isEmpty || $0.hasPrefix(prefix) }.sorted()
        }
    }

    func clear(_ prefix: String) {
        self.access {
            for key in self.values.keys where prefix.isEmpty || key.hasPrefix(prefix) {
                self.values.removeValue(forKey: key)
            }
            self.save()
        }
    }

    func close() {
        self.access {
            self.closed = true
        }
    }
}
