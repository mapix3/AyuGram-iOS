import Foundation

func ayuGramPythonMetadata(_ source: String) -> [String: String] {
    var fields: [String: String] = [:]
    let pattern = "(?:^\\x{FEFF}?|;[ \\t]*)__(id|name|description|author|version|min_version|icon|app_version|sdk_version)__(?:[ \\t]*:[ \\t]*str)?[ \\t]*=[ \\t]*(?:\"\"\"([\\s\\S]*?)\"\"\"|'''([\\s\\S]*?)'''|\"((?:[^\"\\\\\\n]|\\\\.)*)\"|'((?:[^'\\\\\\n]|\\\\.)*)')"
    guard let regex = try? NSRegularExpression(pattern: pattern, options: [.anchorsMatchLines]) else {
        return fields
    }
    let text = source as NSString
    regex.enumerateMatches(in: source, range: NSRange(location: 0, length: text.length)) { match, _, _ in
        guard let match else {
            return
        }
        let key = text.substring(with: match.range(at: 1))
        if fields[key] != nil {
            return
        }
        for index in 2 ... 5 {
            let range = match.range(at: index)
            if range.location != NSNotFound && range.length <= 4096 {
                fields[key] = text.substring(with: range).replacingOccurrences(of: "\\n", with: "\n").replacingOccurrences(of: "\\\"", with: "\"").replacingOccurrences(of: "\\'", with: "'").trimmingCharacters(in: .whitespacesAndNewlines)
                break
            }
        }
    }
    return fields
}

public func ayuGramLooksLikePythonPlugin(_ source: String) -> Bool {
    guard source.contains("__id__") || source.contains("__name__") else {
        return false
    }
    if source.contains("BasePlugin") && (source.contains("import ") || source.contains("class ")) {
        return true
    }
    guard source.contains("__sdk_version__"), source.contains("from base_plugin import ") || source.contains("from hook_utils import ") else {
        return false
    }
    let fields = ayuGramPythonMetadata(source)
    return ["id", "name", "sdk_version"].allSatisfy { fields[$0]?.isEmpty == false }
}

public func ayuGramHasPythonPluginHeader(_ source: String) -> Bool {
    guard source.contains("__id__") else {
        return false
    }
    return ayuGramPythonMetadata(source)["id"]?.isEmpty == false
}
