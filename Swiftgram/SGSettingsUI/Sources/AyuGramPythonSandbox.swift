import Foundation
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

struct AyuGramPythonSandbox {
    enum Rule {
        case open
        case database
        case path(Int, folder: Int)
        case entry(folder: Int)
        case rename
        case link
        case symlink
        case refused
    }

    private let writable: [String]
    private let readable: [String]
    private let protected: [String]
    private let rules: [String: Rule]

    init(writable: [String], readable: [String], protected: [String] = []) {
        self.writable = writable.compactMap(AyuGramPythonSandbox.root)
        self.readable = readable.compactMap(AyuGramPythonSandbox.root)
        self.protected = protected.compactMap(AyuGramPythonSandbox.root).map { $0.lowercased() }
        var rules: [String: Rule] = [
            "open": .open,
            "sqlite3.connect": .database,
            "os.listdir": .path(0, folder: -1),
            "os.scandir": .path(0, folder: -1),
            "os.chdir": .path(0, folder: -1),
            "os.remove": .entry(folder: 1),
            "os.rmdir": .entry(folder: 1),
            "os.mkdir": .path(0, folder: 2),
            "os.truncate": .path(0, folder: -1),
            "os.chmod": .path(0, folder: 2),
            "os.chown": .path(0, folder: 3),
            "os.chflags": .path(0, folder: -1),
            "os.utime": .path(0, folder: 3),
            "os.setxattr": .path(0, folder: -1),
            "os.getxattr": .path(0, folder: -1),
            "os.listxattr": .path(0, folder: -1),
            "os.removexattr": .path(0, folder: -1),
            "os.rename": .rename,
            "os.link": .link,
            "os.symlink": .symlink
        ]
        for name in ["os.exec", "os.fork", "os.forkpty", "os.posix_spawn", "os.spawn", "os.system", "os.kill", "os.killpg", "pty.spawn", "resource.prlimit", "resource.setrlimit", "signal.pthread_kill", "subprocess.Popen", "sqlite3.enable_load_extension", "sqlite3.load_extension"] {
            rules[name] = .refused
        }
        self.rules = rules
    }

    private static func root(_ path: String) -> String? {
        return AyuGramPythonSandbox.resolve(path).map { $0.hasSuffix("/") ? $0 : $0 + "/" }
    }

    static func resolve(_ path: String) -> String? {
        guard !path.isEmpty, !path.utf8.contains(0) else {
            return nil
        }
        var current = path
        if !path.hasPrefix("/") {
            guard let folder = getcwd(nil, 0) else {
                return nil
            }
            current = String(cString: folder) + "/" + path
            free(folder)
        }
        var rest: [String] = []
        while true {
            if let found = realpath(current, nil) {
                let base = String(cString: found)
                free(found)
                if rest.isEmpty {
                    return base
                }
                if rest.contains("..") {
                    return nil
                }
                return (base == "/" ? "" : base) + "/" + rest.reversed().joined(separator: "/")
            }
            guard errno == ENOENT || errno == ENOTDIR, current != "/" else {
                return nil
            }
            var details = stat()
            if lstat(current, &details) == 0 {
                return nil
            }
            while current.count > 1, current.hasSuffix("/") {
                current.removeLast()
            }
            guard let slash = current.lastIndex(of: "/") else {
                return nil
            }
            let name = String(current[current.index(after: slash)...])
            if !name.isEmpty, name != "." {
                rest.append(name)
            }
            current = slash == current.startIndex ? "/" : String(current[..<slash])
        }
    }

    static func entry(_ path: String) -> String? {
        var trimmed = path
        while trimmed.count > 1, trimmed.hasSuffix("/") {
            trimmed.removeLast()
        }
        let slash = trimmed.lastIndex(of: "/")
        let name = slash.map { String(trimmed[trimmed.index(after: $0)...]) } ?? trimmed
        guard !name.isEmpty, name != ".", name != "..", !name.utf8.contains(0) else {
            return AyuGramPythonSandbox.resolve(path)
        }
        let parent = slash.map { $0 == trimmed.startIndex ? "/" : String(trimmed[..<$0]) } ?? "."
        return AyuGramPythonSandbox.resolve(parent).map { ($0 == "/" ? "" : $0) + "/" + name }
    }

    func permits(_ path: String, writing: Bool, entry: Bool = false) -> Bool {
        guard let resolved = entry ? AyuGramPythonSandbox.entry(path) : AyuGramPythonSandbox.resolve(path) else {
            return false
        }
        let folder = resolved + "/"
        if writing, self.protected.contains(folder.lowercased()) || (entry && self.writable.contains(folder)) {
            return false
        }
        if self.writable.contains(where: { folder.hasPrefix($0) }) {
            return true
        }
        return !writing && self.readable.contains(where: { folder.hasPrefix($0) })
    }

    func violation(_ event: UnsafePointer<CChar>, _ arguments: AyuGramPythonObject?, _ library: AyuGramPythonLibrary) -> String? {
        switch UInt8(bitPattern: event[0]) {
        case UInt8(ascii: "o"), UInt8(ascii: "p"), UInt8(ascii: "r"):
            break
        case UInt8(ascii: "s"):
            let second = UInt8(bitPattern: event[1])
            guard second == UInt8(ascii: "q") || second == UInt8(ascii: "i") || second == UInt8(ascii: "u") else {
                return nil
            }
        case UInt8(ascii: "c"):
            return strncmp(event, "ctypes.", 7) == 0 ? "native calls are not available" : nil
        default:
            return nil
        }
        let name = String(cString: event)
        guard let rule = self.rules[name] else {
            return nil
        }
        switch rule {
        case .refused:
            return name + " is not available on iOS"
        case .open:
            let flags = library.number(library.item(arguments, 2)) ?? 0
            let writing = flags & Int64(O_WRONLY | O_RDWR | O_CREAT | O_TRUNC | O_APPEND) != 0
            return self.check(library.item(arguments, 0), writing: writing, library)
        case .database:
            guard let path = library.path(library.item(arguments, 0)), !path.isEmpty, path != ":memory:" else {
                return nil
            }
            guard path.hasPrefix("file:") else {
                return self.permits(path, writing: true) ? nil : self.refusal(path)
            }
            let address = String(path.dropFirst(5).prefix(while: { $0 != "?" && $0 != "#" }))
            let location = address.hasPrefix("//") ? "/" + address.dropFirst(2).drop(while: { $0 != "/" }).drop(while: { $0 == "/" }) : address
            let decoded = location.removingPercentEncoding ?? location
            if decoded.isEmpty || decoded == ":memory:" || path.contains("mode=memory") && !decoded.contains("/") {
                return nil
            }
            return self.permits(decoded, writing: true) ? nil : self.refusal(decoded)
        case let .path(index, folder):
            let value = library.item(arguments, index)
            if let path = self.floating(value, arguments, folder, library) {
                return self.refusal(path)
            }
            let reading = name == "os.listdir" || name == "os.scandir" || name == "os.chdir" || name == "os.getxattr" || name == "os.listxattr"
            return self.check(value, writing: !reading, library)
        case let .entry(folder):
            let value = library.item(arguments, 0)
            if let path = self.floating(value, arguments, folder, library) {
                return self.refusal(path)
            }
            return self.check(value, writing: true, entry: true, library)
        case .rename:
            return self.check(library.item(arguments, 0), writing: true, entry: true, library) ?? self.check(library.item(arguments, 1), writing: true, entry: true, library)
        case .link:
            return self.check(library.item(arguments, 0), writing: true, library) ?? self.check(library.item(arguments, 1), writing: true, entry: true, library)
        case .symlink:
            guard let target = library.path(library.item(arguments, 0)), let place = library.path(library.item(arguments, 1)) else {
                return name + " needs two paths"
            }
            var source = target
            if !target.hasPrefix("/") {
                let base = place.hasPrefix("/") ? place : "./" + place
                source = String(base[...(base.lastIndex(of: "/") ?? base.startIndex)]) + target
            }
            guard self.permits(source, writing: false) else {
                return self.refusal(target)
            }
            return self.permits(place, writing: true, entry: true) ? nil : self.refusal(place)
        }
    }

    private func floating(_ value: AyuGramPythonObject?, _ arguments: AyuGramPythonObject?, _ folder: Int, _ library: AyuGramPythonLibrary) -> String? {
        guard folder >= 0, folder < library.count(arguments), let descriptor = library.number(library.item(arguments, folder)), descriptor >= 0, let path = library.path(value), !path.hasPrefix("/") else {
            return nil
        }
        return path
    }

    private func check(_ value: AyuGramPythonObject?, writing: Bool, entry: Bool = false, _ library: AyuGramPythonLibrary) -> String? {
        if library.kind(value) == .number {
            return nil
        }
        let path = library.path(value) ?? "."
        return self.permits(path, writing: writing, entry: entry) ? nil : self.refusal(path)
    }

    private func refusal(_ path: String) -> String {
        return "Permission denied: '" + path + "'"
    }
}
