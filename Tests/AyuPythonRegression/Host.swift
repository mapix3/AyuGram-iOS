import Foundation

@main
enum AyuGramPythonHostTests {
    final class Delegate: AyuGramPythonDelegate {
        private let lock = NSLock()
        private var stores: [String: [String: Any]] = [:]
        private var lines: [String] = []
        var secret = ""

        var logs: [String] {
            self.lock.lock()
            defer {
                self.lock.unlock()
            }
            return self.lines
        }

        func pythonCall(plugin: String, method: String, arguments: String) -> String {
            let arguments = AyuGramPluginArguments(json: arguments)
            self.lock.lock()
            defer {
                self.lock.unlock()
            }
            switch method {
            case "sdk.host":
                return AyuGramPluginReply.value(["language": "en", "me": 1001, "tl": true, "screen": [390, 844]]).json
            case "kv.get":
                return AyuGramPluginReply.value(self.stores[plugin]?[arguments.string(0) ?? ""]).json
            case "kv.set":
                self.stores[plugin, default: [:]][arguments.string(0) ?? ""] = arguments[1]
                return AyuGramPluginReply.value(true).json
            case "test.secret":
                return AyuGramPluginReply.value(self.secret).json
            case "test.fail":
                return AyuGramPluginReply.failure("refused").json
            default:
                return AyuGramPluginReply.value(nil).json
            }
        }

        func pythonPost(plugin: String, method: String, arguments: String, token: String) {
            let arguments = AyuGramPluginArguments(json: arguments)
            DispatchQueue.global().asyncAfter(deadline: .now() + 0.02, execute: {
                let value = arguments.int64(0) ?? 0
                AyuGramPythonHost.shared.answer(plugin, token: token, method == "test.double" ? .value(value * 2) : .failure("unknown"))
            })
        }

        func pythonLog(plugin: String, level: String, text: String) {
            self.lock.lock()
            self.lines.append(plugin + " " + level + " " + text)
            self.lock.unlock()
        }
    }

    static let delegate = Delegate()

    static func fail(_ text: String) -> Never {
        FileHandle.standardError.write(Data(("failed: " + text + "\n" + delegate.logs.suffix(30).joined(separator: "\n") + "\n").utf8))
        exit(1)
    }

    static func expect(_ value: Bool, _ name: String) {
        if !value {
            fail(name)
        }
    }

    static func ask(_ plugin: String, _ event: String, _ payload: Any? = nil, timeout: Double = 20.0, late: (() -> Void)? = nil) -> AyuGramPythonHost.Answer {
        let done = DispatchSemaphore(value: 0)
        var result = AyuGramPythonHost.Answer.timeout
        AyuGramPythonHost.shared.ask(plugin, event, payload, timeout: timeout, late: late, completion: { answer in
            result = answer
            done.signal()
        })
        done.wait()
        return result
    }

    static func wait(_ name: String, seconds: Double = 5.0, _ check: () -> Bool) {
        let deadline = Date().addingTimeInterval(seconds)
        while !check() {
            if Date() > deadline {
                fail(name)
            }
            Thread.sleep(forTimeInterval: 0.01)
        }
    }

    static func load(_ base: URL, _ id: String, _ source: String) -> [String: Any] {
        let root = base.appendingPathComponent("plugins/" + id)
        try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        try? source.write(to: root.appendingPathComponent("main.py"), atomically: true, encoding: .utf8)
        let answer = ask(id, "load", ["meta": ["id": id, "name": id], "root": root.path, "path": root.appendingPathComponent("main.py").path])
        return answer.value as? [String: Any] ?? [:]
    }

    static let first = """
    __id__ = "first"
    __name__ = "First"
    import time
    import _ayu
    from base_plugin import BasePlugin, HookResult, HookStrategy

    class First(BasePlugin):
        def on_plugin_load(self):
            self.add_on_send_message_hook()
            self.set_setting("times", 3)
            _ayu.call_async("test.double", [21], lambda value, error: self.log("doubled " + str(value)))
            _ayu.call_async("test.wrong", [], lambda value, error: self.log("error " + str(error)))
            try:
                _ayu.call("test.fail")
            except RuntimeError as error:
                self.log("caught " + str(error))

        def on_send_message_hook(self, account, params):
            if params.message == "slow":
                time.sleep(1.2)
            if params.message == "no":
                return HookResult(strategy=HookStrategy.CANCEL)
            params.message = params.message * self.get_setting("times") + "\\U0001F600"
            return HookResult(strategy=HookStrategy.MODIFY, params=params)

        def on_plugin_unload(self):
            self.log("unloaded")
    """

    static let guarded = """
    __id__ = "guarded"
    __name__ = "Guarded"
    import importlib.machinery, io, mmap, os, pathlib, resource, runpy, shutil, sqlite3, subprocess, tarfile, tempfile, zipfile
    import _ayu
    from base_plugin import BasePlugin
    from file_utils import get_cache_dir

    def native():
        try:
            import _ctypes
        except ModuleNotFoundError:
            raise PermissionError("not shipped")
        _ctypes.dlopen(None, 0)

    class Guarded(BasePlugin):
        def on_plugin_load(self):
            secret = _ayu.call("test.secret")
            folder = os.path.dirname(secret)
            inside = os.path.join(get_cache_dir(), "inside")
            os.makedirs(inside, exist_ok=True)
            mine = os.path.join(inside, "mine.txt")
            spare = os.path.join(inside, "spare.txt")
            open(spare, "w").close()
            handle = os.open(inside, os.O_RDONLY)
            plugins = os.path.join(os.path.dirname(folder), "plugins")
            listed = os.path.join(plugins, "plugins.json")
            assert open(listed).read() == "{}"
            forbidden = {
                "open": lambda: open(secret),
                "write": lambda: open(secret, "w"),
                "append": lambda: open(folder + "/new.txt", "a"),
                "bytes": lambda: open(os.fsencode(secret), "rb"),
                "pathlib": lambda: pathlib.Path(secret).read_text(),
                "fileio": lambda: io.FileIO(secret),
                "opencode": lambda: io.open_code(secret),
                "osopen": lambda: os.open(secret, os.O_RDONLY),
                "relative": lambda: os.open("../../../secret/secret.txt", os.O_RDONLY, dir_fd=handle),
                "dots": lambda: open(inside + "/../../../secret/secret.txt"),
                "missing": lambda: open(inside + "/none/../../../../secret/secret.txt"),
                "listdir": lambda: os.listdir(folder),
                "scandir": lambda: os.scandir(folder),
                "symlink": lambda: os.symlink(secret, inside + "/link"),
                "symlink2": lambda: os.symlink("../../../secret/secret.txt", inside + "/link2"),
                "hardlink": lambda: os.link(secret, inside + "/hard"),
                "rename": lambda: os.rename(secret, inside + "/moved"),
                "remove": lambda: os.remove(secret),
                "mkdir": lambda: os.mkdir(folder + "/x"),
                "rmdir": lambda: os.rmdir(folder),
                "truncate": lambda: os.truncate(secret, 0),
                "chmod": lambda: os.chmod(secret, 0o777),
                "utime": lambda: os.utime(secret),
                "copy": lambda: shutil.copy(secret, inside + "/copy"),
                "move": lambda: shutil.move(secret, inside + "/moved"),
                "rmtree": lambda: shutil.rmtree(folder),
                "sqlite": lambda: sqlite3.connect(secret),
                "sqliteuri": lambda: sqlite3.connect("file:" + secret + "?mode=ro", uri=True),
                "sqliteuri2": lambda: sqlite3.connect("file://localhost" + secret, uri=True),
                "sqliteuri3": lambda: sqlite3.connect("file:" + secret.replace("s", "%73"), uri=True),
                "run": lambda: subprocess.run(["ls"]),
                "system": lambda: os.system("ls"),
                "kill": lambda: os.kill(os.getpid(), 0),
                "fork": lambda: os.fork(),
                "spawn": lambda: os.posix_spawn("/bin/ls", ["ls"], {}),
                "exec": lambda: os.execv("/bin/ls", ["ls"]),
                "ctypes": native,
                "limit": lambda: resource.setrlimit(resource.RLIMIT_NOFILE, resource.getrlimit(resource.RLIMIT_NOFILE)),
                "list": lambda: open(listed, "w"),
                "listcase": lambda: open(os.path.join(plugins, "PLUGINS.json"), "w"),
                "listdots": lambda: open(os.path.join(plugins, "guarded", "..", "plugins.json"), "r+"),
                "listremove": lambda: os.remove(listed),
                "listrename": lambda: os.rename(listed, inside + "/list"),
                "listreplace": lambda: os.replace(spare, listed),
                "listlink": lambda: os.link(listed, inside + "/list"),
                "listtruncate": lambda: os.truncate(listed, 0),
                "folder": lambda: os.rename(plugins, inside + "/plugins"),
                "loader": lambda: importlib.machinery.SourceFileLoader("sneaky", secret).get_data(secret),
                "runpy": lambda: runpy.run_path(secret),
                "zip": lambda: zipfile.ZipFile(secret),
                "tar": lambda: tarfile.open(secret),
            }
            for name, action in forbidden.items():
                try:
                    action()
                    self.log("LEAK " + name)
                except PermissionError as error:
                    pass
                except Exception as error:
                    self.log("LEAK " + name + " " + type(error).__name__ + ": " + str(error))
            with open(mine, "w") as file:
                file.write("text")
            os.rename(mine, mine + "2")
            os.symlink(mine + "2", inside + "/own")
            assert open(inside + "/own").read() == "text"
            with tempfile.TemporaryDirectory() as place:
                pathlib.Path(place, "a", "b").mkdir(parents=True)
                pathlib.Path(place, "a", "b", "c.txt").write_text("1")
            base = sqlite3.connect(os.path.join(inside, "base.db"))
            base.execute("create table t (a)")
            base.commit()
            base.close()
            memory = sqlite3.connect(":memory:")
            memory.execute("select 1")
            memory.close()
            with zipfile.ZipFile(inside + "/x.zip", "w") as archive:
                archive.write(mine + "2", "x")
            shutil.rmtree(inside)
            assert not os.path.exists(inside)
            pathlib.Path("/sdcard/Download").mkdir(parents=True, exist_ok=True)
            pathlib.Path("/sdcard/Download/a.txt").write_text("shared")
            assert os.listdir("/storage/emulated/0/Download") == ["a.txt"]
            assert len(os.urandom(8)) == 8
            import json, encodings.idna, platform, uuid, zoneinfo
            uuid.uuid4()
            assert platform.system() and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 0
            self.log("allowed is fine")
    """

    static func main() {
        let environment = ProcessInfo.processInfo.environment
        guard let library = environment["AYU_PYTHON_LIBRARY"], let search = environment["AYU_PYTHON_SEARCH"]?.components(separatedBy: ":"), let schema = environment["AYU_PYTHON_SCHEMA"] else {
            fail("AYU_PYTHON_LIBRARY, AYU_PYTHON_SEARCH and AYU_PYTHON_SCHEMA are required")
        }
        let parent = environment["AYU_PYTHON_ROOT"].map { URL(fileURLWithPath: $0) } ?? FileManager.default.temporaryDirectory
        let base = parent.appendingPathComponent("ayu-host-" + UUID().uuidString)
        defer {
            try? FileManager.default.removeItem(at: base)
        }
        let secret = base.appendingPathComponent("secret/secret.txt")
        try? FileManager.default.createDirectory(at: secret.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? "secret".write(to: secret, atomically: true, encoding: .utf8)
        let list = base.appendingPathComponent("plugins/plugins.json")
        try? FileManager.default.createDirectory(at: list.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? "{}".write(to: list, atomically: true, encoding: .utf8)
        delegate.secret = secret.path
        let place: (String) -> String = { base.appendingPathComponent($0).path }
        var configuration = AyuGramPythonHost.Configuration(library: library + ".none", program: search[0] + "/App", search: search, plugins: place("plugins"), storage: place("storage"), application: place("application"), temporary: place("temporary"), cache: place("cache"), readable: search + ["/dev", "/etc", "/usr"], protected: [list.path], certificates: "", schema: schema)

        let broken = AyuGramPythonHost()
        let failed = DispatchSemaphore(value: 0)
        broken.start({ configuration }, finished: { error in
            expect(error?.hasSuffix("is missing from this build") == true, "a missing library is reported, got " + (error ?? "nothing"))
            failed.signal()
        })
        failed.wait()
        broken.ask("x", "settings", nil, timeout: 1.0, completion: { answer in
            guard case .unavailable = answer else {
                fail("a broken host answers")
            }
            failed.signal()
        })
        failed.wait()

        configuration.library = library
        let host = AyuGramPythonHost.shared
        host.delegate = delegate
        let started = Date()
        host.start({ configuration }, finished: { error in
            if let error {
                fail(error)
            }
            failed.signal()
        })
        failed.wait()
        print("started in", Int(Date().timeIntervalSince(started) * 1000.0), "ms")

        let loaded = load(base, "first", first)
        expect(loaded.flag("ok"), "the first plugin loads")
        wait("async answers") { delegate.logs.contains(where: { $0.hasSuffix("doubled 42") }) && delegate.logs.contains(where: { $0.hasSuffix("error unknown") }) }
        expect(delegate.logs.contains(where: { $0.hasSuffix("caught refused") }), "native errors are raised")
        let send: (String) -> [String: Any] = { text in
            return ask("first", "send", ["text": text, "dialogId": 5, "entities": [Any]()] as [String: Any]).value as? [String: Any] ?? [:]
        }
        expect((send("ab")["data"] as? [String: Any])?.text("text") == "ababab\u{1F600}", "the text is changed")
        expect(send("no").flag("cancel"), "the message is cancelled")
        var late = false
        let answer = ask("first", "send", ["text": "slow", "dialogId": 5, "entities": [Any]()] as [String: Any], timeout: 0.2, late: { late = true })
        guard case .timeout = answer else {
            fail("a slow hook times out")
        }
        wait("a late answer") { late }
        let began = Date()
        for _ in 0 ..< 200 {
            let _ = send("a")
        }
        print("round trip", String(format: "%.2f", Date().timeIntervalSince(began) * 5.0), "ms")

        expect(load(base, "guarded", guarded).flag("ok"), "the second plugin loads")
        expect(delegate.logs.contains(where: { $0.hasSuffix("allowed is fine") }), "allowed files work")
        let leaks = delegate.logs.filter { $0.contains("LEAK") }
        expect(leaks.isEmpty, "the sandbox leaks: " + leaks.joined(separator: "; "))
        expect((try? String(contentsOf: secret, encoding: .utf8)) == "secret", "the secret is intact")
        expect((try? String(contentsOf: list, encoding: .utf8)) == "{}", "the list of plugins is intact")

        let bad = load(base, "bad", "def (")
        expect(!bad.flag("ok") && bad.text("error")?.contains("SyntaxError") == true, "a syntax error is reported")
        let _ = ask("first", "unload")
        expect(delegate.logs.contains(where: { $0.hasSuffix("unloaded") }), "the plugin is unloaded")
        guard case .value(nil) = ask("first", "settings") else {
            fail("a closed plugin answers null")
        }
        print("ok")
    }
}
