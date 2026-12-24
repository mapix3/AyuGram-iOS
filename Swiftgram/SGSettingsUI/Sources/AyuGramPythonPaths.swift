import Foundation

extension AyuGramPythonHost.Configuration {
    private static var bundled: String {
        return Bundle.main.bundlePath + "/AyuPython"
    }

    static var schemaPath: String {
        return AyuGramPythonHost.Configuration.bundled + "/telegram.tl"
    }

    static var temporaryDirectory: URL {
        return URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true).appendingPathComponent("ayugram-python", isDirectory: true)
    }

    static var cacheDirectory: URL {
        let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first ?? URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
        return caches.appendingPathComponent("ayugram-python", isDirectory: true)
    }

    static var storageDirectory: URL {
        return AyuGramPluginManager.androidDirectory.appendingPathComponent("storage", isDirectory: true)
    }

    static var applicationDirectory: URL {
        return AyuGramPluginManager.androidDirectory.appendingPathComponent("data", isDirectory: true)
    }

    static var writable: [String] {
        return [AyuGramPluginManager.baseDirectory, AyuGramPythonHost.Configuration.storageDirectory, AyuGramPythonHost.Configuration.applicationDirectory, AyuGramPythonHost.Configuration.temporaryDirectory, AyuGramPythonHost.Configuration.cacheDirectory].map { $0.path }
    }

    static var current: AyuGramPythonHost.Configuration {
        let bundled = AyuGramPythonHost.Configuration.bundled
        let frameworks = Bundle.main.privateFrameworksPath ?? Bundle.main.bundlePath + "/Frameworks"
        return AyuGramPythonHost.Configuration(
            library: frameworks + "/Python.framework/Python",
            program: Bundle.main.executablePath ?? Bundle.main.bundlePath + "/Swiftgram",
            search: ["modules.zip", "python311.zip", "lib-dynload", "packages.zip"].map { bundled + "/" + $0 },
            plugins: AyuGramPluginManager.baseDirectory.path,
            storage: AyuGramPythonHost.Configuration.storageDirectory.path,
            application: AyuGramPythonHost.Configuration.applicationDirectory.path,
            temporary: AyuGramPythonHost.Configuration.temporaryDirectory.path,
            cache: AyuGramPythonHost.Configuration.cacheDirectory.path,
            readable: [Bundle.main.bundlePath, "/usr/", "/etc", "/private/etc", "/dev/", "/System/", "/private/var/db/timezone"],
            protected: [AyuGramPluginManager.baseDirectory.appendingPathComponent("plugins.json").path],
            certificates: bundled + "/cacert.pem",
            schema: AyuGramPythonHost.Configuration.schemaPath
        )
    }

    static func shares(_ path: String) -> Bool {
        let configuration = AyuGramPythonHost.Configuration.current
        return AyuGramPythonSandbox(writable: AyuGramPythonHost.Configuration.writable, readable: configuration.readable).permits(path, writing: false)
    }
}
