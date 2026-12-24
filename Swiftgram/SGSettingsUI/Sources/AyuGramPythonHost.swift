import Foundation

protocol AyuGramPythonDelegate: AnyObject {
    func pythonCall(plugin: String, method: String, arguments: String) -> String
    func pythonPost(plugin: String, method: String, arguments: String, token: String)
    func pythonLog(plugin: String, level: String, text: String)
}

private func ayuGramPythonPool<T>(_ body: () -> T) -> T {
    #if canImport(ObjectiveC)
    return autoreleasepool(invoking: body)
    #else
    return body()
    #endif
}

private final class AyuGramPythonThread {
    private let condition = NSCondition()
    private var jobs: [() -> Void] = []

    init() {
        let thread = Thread(block: { [self] in
            while true {
                self.condition.lock()
                while self.jobs.isEmpty {
                    self.condition.wait()
                }
                let batch = self.jobs
                self.jobs.removeAll(keepingCapacity: true)
                self.condition.unlock()
                for job in batch {
                    ayuGramPythonPool(job)
                }
            }
        })
        thread.name = "ayugram.python"
        thread.stackSize = 8 * 1024 * 1024
        thread.qualityOfService = .userInitiated
        thread.start()
    }

    func perform(_ job: @escaping () -> Void) {
        self.condition.lock()
        self.jobs.append(job)
        self.condition.signal()
        self.condition.unlock()
    }
}

private let ayuGramPythonCall: AyuGramPythonLibrary.Function = { _, arguments in
    return AyuGramPythonHost.shared.handleCall(arguments)
}

private let ayuGramPythonPost: AyuGramPythonLibrary.Function = { _, arguments in
    return AyuGramPythonHost.shared.handlePost(arguments)
}

private let ayuGramPythonReply: AyuGramPythonLibrary.Function = { _, arguments in
    return AyuGramPythonHost.shared.handleReply(arguments)
}

private let ayuGramPythonLog: AyuGramPythonLibrary.Function = { _, arguments in
    return AyuGramPythonHost.shared.handleLog(arguments)
}

private let ayuGramPythonInterrupt: AyuGramPythonLibrary.Function = { _, arguments in
    return AyuGramPythonHost.shared.handleInterrupt(arguments)
}

private let ayuGramPythonAudit: AyuGramPythonLibrary.AuditHook = { event, arguments, _ in
    return AyuGramPythonHost.shared.handleAudit(event, arguments)
}

final class AyuGramPythonHost {
    struct Configuration {
        var library: String
        var program: String
        var search: [String]
        var plugins: String
        var storage: String
        var application: String
        var temporary: String
        var cache: String
        var readable: [String]
        var protected: [String] = []
        var certificates: String
        var schema: String

        var payload: [String: Any] {
            return [
                "plugins": self.plugins,
                "storage": self.storage,
                "application": self.application,
                "temporary": self.temporary,
                "cache": self.cache,
                "readable": self.readable,
                "certificates": self.certificates,
                "schema": self.schema
            ]
        }
    }

    enum Answer {
        case value(Any?)
        case timeout
        case unavailable(String)

        var value: Any? {
            if case let .value(value) = self {
                return value
            }
            return nil
        }
    }

    private enum State {
        case idle
        case running
        case failed(String)
    }

    private struct Question {
        let completion: (Answer) -> Void
        let late: (() -> Void)?
        var expired: Bool
    }

    static let shared = AyuGramPythonHost()

    weak var delegate: AyuGramPythonDelegate?

    private let lock = NSLock()
    private var state = State.idle
    private var thread: AyuGramPythonThread?
    private var questions: [String: Question] = [:]
    private var order: UInt64 = 0
    private var library: AyuGramPythonLibrary?
    private var sandbox: AyuGramPythonSandbox?
    private var receiver: AyuGramPythonObject?

    private func guarded<T>(_ body: () -> T) -> T {
        self.lock.lock()
        defer {
            self.lock.unlock()
        }
        return body()
    }

    var isStarted: Bool {
        return self.guarded { self.thread != nil }
    }

    var failure: String? {
        return self.guarded {
            if case let .failed(text) = self.state {
                return text
            }
            return nil
        }
    }

    func start(_ configuration: @escaping () throws -> Configuration, finished: ((String?) -> Void)? = nil) {
        let fresh: AyuGramPythonThread? = self.guarded {
            guard self.thread == nil else {
                return nil
            }
            let thread = AyuGramPythonThread()
            self.thread = thread
            return thread
        }
        if let fresh {
            fresh.perform {
                let outcome: State
                do {
                    try self.boot(configuration())
                    outcome = .running
                } catch let error as AyuGramPythonLibrary.Failure {
                    outcome = .failed(error.text)
                } catch {
                    outcome = .failed(error.localizedDescription)
                }
                self.guarded {
                    self.state = outcome
                }
            }
        }
        if let finished {
            self.guarded({ self.thread })?.perform {
                finished(self.failure)
            }
        }
    }

    private func boot(_ configuration: Configuration) throws {
        let manager = FileManager.default
        for path in [configuration.library] + configuration.search where !manager.fileExists(atPath: path) {
            throw AyuGramPythonLibrary.Failure(text: (path as NSString).lastPathComponent + " is missing from this build")
        }
        for path in [configuration.plugins, configuration.storage, configuration.application, configuration.temporary, configuration.cache] {
            try manager.createDirectory(atPath: path, withIntermediateDirectories: true)
        }
        let library = try AyuGramPythonLibrary(path: configuration.library)
        let sandbox = AyuGramPythonSandbox(writable: [configuration.plugins, configuration.storage, configuration.application, configuration.temporary, configuration.cache], readable: configuration.readable, protected: configuration.protected)
        try library.start(program: configuration.program, search: configuration.search)
        self.library = library
        self.sandbox = sandbox
        defer {
            library.detach()
        }
        try library.module("_ayu_native", functions: [
            ("call", ayuGramPythonCall),
            ("post", ayuGramPythonPost),
            ("reply", ayuGramPythonReply),
            ("log", ayuGramPythonLog),
            ("interrupt", ayuGramPythonInterrupt)
        ])
        let host = try library.importModule("_ayu_host")
        let boot = try library.member("boot", of: host)
        try library.call(boot, [AyuGramPluginReply.encode(configuration.payload) ?? "{}"])
        self.receiver = try library.member("dispatch", of: host)
        guard library.audit(ayuGramPythonAudit) else {
            throw library.failure()
        }
    }

    private func deliver(_ plugin: String, _ event: String, _ payload: String, _ token: String) {
        guard let library = self.library, let receiver = self.receiver, self.failure == nil else {
            if !token.isEmpty {
                self.finish(token, .unavailable(self.failure ?? "the Python engine is not running"))
            }
            return
        }
        do {
            try library.locked {
                try library.call(receiver, [plugin, event, payload, token])
            }
        } catch {
            let text = (error as? AyuGramPythonLibrary.Failure)?.text ?? error.localizedDescription
            self.delegate?.pythonLog(plugin: plugin, level: "error", text: event + ": " + text)
            if !token.isEmpty {
                self.finish(token, .value(nil))
            }
        }
    }

    func tell(_ plugin: String, _ event: String, _ payload: Any? = nil) {
        let text = payload.map(AyuGramPluginReply.fragment) ?? ""
        self.guarded({ self.thread })?.perform {
            self.deliver(plugin, event, text, "")
        }
    }

    func answer(_ plugin: String, token: String, _ reply: AyuGramPluginReply) {
        self.guarded({ self.thread })?.perform {
            self.deliver(plugin, "resolve", reply.json, token)
        }
    }

    func ask(_ plugin: String, _ event: String, _ payload: Any? = nil, timeout: Double, late: (() -> Void)? = nil, completion: @escaping (Answer) -> Void) {
        let text = payload.map(AyuGramPluginReply.fragment) ?? ""
        let (thread, token): (AyuGramPythonThread?, String) = self.guarded {
            guard let thread = self.thread else {
                return (nil, "")
            }
            self.order += 1
            let token = "n" + String(self.order)
            self.questions[token] = Question(completion: completion, late: late, expired: false)
            return (thread, token)
        }
        guard let thread else {
            completion(.unavailable("the Python engine is not running"))
            return
        }
        thread.perform {
            self.deliver(plugin, event, text, token)
        }
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + timeout, execute: { [weak self] in
            self?.expire(token)
        })
    }

    private func expire(_ token: String) {
        let completion: ((Answer) -> Void)? = self.guarded {
            guard var question = self.questions[token], !question.expired else {
                return nil
            }
            if question.late == nil {
                self.questions.removeValue(forKey: token)
            } else {
                question.expired = true
                self.questions[token] = question
            }
            return question.completion
        }
        completion?(.timeout)
    }

    private func finish(_ token: String, _ answer: Answer) {
        guard let question = self.guarded({ self.questions.removeValue(forKey: token) }) else {
            return
        }
        if question.expired {
            question.late?()
        } else {
            question.completion(answer)
        }
    }

    fileprivate func handleCall(_ arguments: AyuGramPythonObject?) -> AyuGramPythonObject? {
        guard let library = self.library, let plugin = library.text(library.item(arguments, 0)), let method = library.text(library.item(arguments, 1)), let values = library.text(library.item(arguments, 2)) else {
            return nil
        }
        let reply = library.unlocked {
            return ayuGramPythonPool { self.delegate?.pythonCall(plugin: plugin, method: method, arguments: values) ?? AyuGramPluginReply.unloaded.json }
        }
        return library.string(reply)
    }

    fileprivate func handlePost(_ arguments: AyuGramPythonObject?) -> AyuGramPythonObject? {
        guard let library = self.library, let plugin = library.text(library.item(arguments, 0)), let method = library.text(library.item(arguments, 1)), let values = library.text(library.item(arguments, 2)), let token = library.text(library.item(arguments, 3)) else {
            return nil
        }
        library.unlocked {
            ayuGramPythonPool {
                self.delegate?.pythonPost(plugin: plugin, method: method, arguments: values, token: token)
            }
        }
        return library.string("")
    }

    fileprivate func handleReply(_ arguments: AyuGramPythonObject?) -> AyuGramPythonObject? {
        guard let library = self.library, let token = library.text(library.item(arguments, 0)), let value = library.text(library.item(arguments, 1)) else {
            return nil
        }
        library.unlocked {
            ayuGramPythonPool {
                let decoded = AyuGramPluginReply.decode(value)
                self.finish(token, .value(decoded is NSNull ? nil : decoded))
            }
        }
        return library.string("")
    }

    fileprivate func handleLog(_ arguments: AyuGramPythonObject?) -> AyuGramPythonObject? {
        guard let library = self.library, let plugin = library.text(library.item(arguments, 0)), let level = library.text(library.item(arguments, 1)), let text = library.text(library.item(arguments, 2)) else {
            return nil
        }
        library.unlocked {
            ayuGramPythonPool {
                self.delegate?.pythonLog(plugin: plugin, level: level, text: text)
            }
        }
        return library.string("")
    }

    fileprivate func handleInterrupt(_ arguments: AyuGramPythonObject?) -> AyuGramPythonObject? {
        guard let library = self.library, let value = library.item(arguments, 0) else {
            return nil
        }
        library.interrupt(value)
        return library.string("")
    }

    fileprivate func handleAudit(_ event: UnsafePointer<CChar>?, _ arguments: AyuGramPythonObject?) -> Int32 {
        guard let event, let library = self.library, let sandbox = self.sandbox, let text = sandbox.violation(event, arguments, library) else {
            return 0
        }
        library.refuse(text)
        return -1
    }
}
