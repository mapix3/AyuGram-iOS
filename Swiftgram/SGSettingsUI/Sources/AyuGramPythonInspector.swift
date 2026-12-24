import Foundation
import SGStrings

struct AyuGramPythonInspection {
    let info: [String: Any]
    let error: String?
    let isEngineReady: Bool

    func list(_ key: String) -> [String] {
        return (self.info[key] as? [Any] ?? []).map { String(describing: $0) }.filter { !$0.isEmpty }
    }

    var isPlugin: Bool {
        return self.info.flag("plugin")
    }

    var forgery: [String] {
        return self.list("forgery")
    }

    func refusal(locale: String) -> String? {
        if !self.isEngineReady {
            return i18n("Ayu.Py.EngineUnavailable", locale, self.error ?? "")
        }
        if let error = self.error, !error.isEmpty {
            return i18n("Ayu.Py.BrokenFile", locale, String(error.prefix(500)))
        }
        if !self.forgery.isEmpty {
            return i18n("Ayu.Plugins.ForgedInstall", locale, self.forgery.prefix(6).joined(separator: ", "))
        }
        if !self.isPlugin {
            return i18n("Ayu.Py.NotPlugin", locale)
        }
        return nil
    }

    func summary(locale: String) -> [String] {
        var lines: [String] = []
        let missing = self.list("missing")
        lines.append(missing.isEmpty ? i18n("Ayu.Py.Compat.Full", locale) : i18n("Ayu.Py.Compat.Unsupported", locale, missing.prefix(6).joined(separator: ", ")))
        let requirements = self.list("requirements")
        if !requirements.isEmpty {
            lines.append(i18n("Ayu.Py.Requirements", locale, requirements.prefix(12).joined(separator: ", ")))
        }
        let installed = Set(AyuGramPluginManager.shared.plugins.map { AyuGramPythonRuntime.name(of: $0.id).lowercased() })
        let requires = self.list("requires").filter { !installed.contains($0.lowercased()) }
        if !requires.isEmpty {
            lines.append(i18n("Ayu.Py.Requires", locale, requires.prefix(6).joined(separator: ", ")))
        }
        return lines
    }
}

extension AyuGramPluginManager {
    func inspect(_ package: AyuGramPluginPackage, completion: @escaping (AyuGramPluginPackage, AyuGramPythonInspection) -> Void) {
        self.startPython()
        let folder = AyuGramPythonHost.Configuration.temporaryDirectory.appendingPathComponent("inspect-" + UUID().uuidString, isDirectory: true)
        DispatchQueue.global(qos: .userInitiated).async {
            let finish: (AyuGramPythonInspection) -> Void = { inspection in
                try? FileManager.default.removeItem(at: folder)
                var package = package
                if inspection.error == nil {
                    package.info = package.info.inspected(inspection)
                }
                let result = package
                DispatchQueue.main.async {
                    completion(result, inspection)
                }
            }
            let request: [String: Any]
            do {
                try FileManager.default.createDirectory(at: folder.deletingLastPathComponent(), withIntermediateDirectories: true)
                if let files = package.files {
                    try FileManager.default.copyItem(at: files, to: folder)
                    let isElyx = package.source.isEmpty
                    request = isElyx ? ["root": folder.path] : ["path": folder.appendingPathComponent("main.py").path]
                    if !isElyx {
                        try Data(package.source.utf8).write(to: folder.appendingPathComponent("main.py"))
                    }
                } else {
                    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
                    try Data(package.source.utf8).write(to: folder.appendingPathComponent("main.py"))
                    request = ["path": folder.appendingPathComponent("main.py").path]
                }
            } catch {
                finish(AyuGramPythonInspection(info: [:], error: error.localizedDescription, isEngineReady: true))
                return
            }
            AyuGramPythonHost.shared.ask("", "inspect", request, timeout: 30.0, completion: { answer in
                switch answer {
                case .timeout:
                    finish(AyuGramPythonInspection(info: [:], error: "timeout", isEngineReady: true))
                case let .unavailable(text):
                    finish(AyuGramPythonInspection(info: [:], error: text, isEngineReady: false))
                case let .value(value):
                    let result = value as? [String: Any] ?? [:]
                    finish(AyuGramPythonInspection(info: result["info"] as? [String: Any] ?? [:], error: result.text("error") ?? (result["info"] == nil ? "no answer" : nil), isEngineReady: true))
                }
            })
        }
    }
}

extension AyuGramPluginInfo {
    func inspected(_ inspection: AyuGramPythonInspection) -> AyuGramPluginInfo {
        let text: (String, String) -> String = { key, fallback in
            return inspection.info.text(key).flatMap { $0.isEmpty ? nil : $0 } ?? fallback
        }
        let name = text("name", self.name)
        var info = ayuGramPythonPluginInfo(id: text("id", AyuGramPythonRuntime.name(of: self.id)), name: name, version: text("version", self.version), description: text("description", self.description), author: text("author", self.author))
        info.entry = inspection.info.text("entry") ?? self.entry
        info.installedAt = self.installedAt
        return info
    }
}
