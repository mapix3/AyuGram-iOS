import Foundation

@main
enum AyuGramPluginArchiveTests {
    static let samples = [
        "plain": "UEsDBBQAAAAIAF1ZmF0gMrvAEAAAABAAAAAKAAAAcmVmbWFwLnltbMtNzMyzUnDUzwXSegWVXABQSwMEFAAAAAgAXVmYXTPx2CEQAAAAaAEAAAkAAABBL21haW4ucHkrKMrMK9Ew1OQqGGXQkgEAUEsDBBQAAAAIAF1ZmF0AAAAAAgAAAAAAAAALAAAAQS9lbXB0eS50eHQDAFBLAwQUAAAICABdWZhdYLSx0wkAAAAHAAAADgAAAEEv0YTQsNC50LsudHh0K83LTM5PSQUAUEsBAhQDFAAAAAgAXVmYXSAyu8AQAAAAEAAAAAoAAAAAAAAAAAAAAIABAAAAAHJlZm1hcC55bWxQSwECFAMUAAAACABdWZhdM/HYIRAAAABoAQAACQAAAAAAAAAAAAAAgAE4AAAAQS9tYWluLnB5UEsBAhQDFAAAAAgAXVmYXQAAAAACAAAAAAAAAAsAAAAAAAAAAAAAAIABbwAAAEEvZW1wdHkudHh0UEsBAhQDFAAACAgAXVmYXWC0sdMJAAAABwAAAA4AAAAAAAAAAAAAAIABmgAAAEEv0YTQsNC50LsudHh0UEsFBgAAAAAEAAQA5AAAAM8AAAAAAA==",
        "aes256": "UEsDBBQAAQBjAF1ZmF0gMrvALAAAABAAAAAKAAsAcmVmbWFwLnltbAGZBwABAEFFAwgA7C2XJRwrGZ+C7N54sxQmw315snIyyflabCirxZ+fW7fZnZ96U2cYRRqhb2hQSwMEFAABAGMAXVmYXTPx2CEsAAAAaAEAAAkACwBBL21haW4ucHkBmQcAAQBBRQMIAEtSDFOPySDsc5DAkYr94i6RFxP6jMYY+nx0dgbN48BNS4VAOArdTw0veEFdUEsDBBQAAQBjAF1ZmF0AAAAAHgAAAAAAAAALAAsAQS9lbXB0eS50eHQBmQcAAQBBRQMIAB4JFuBXpkXPwLqYjVItn6NCSn8tfdKFagfNipWoRlBLAwQUAAEIYwBdWZhdYLSx0yUAAAAHAAAADgALAEEv0YTQsNC50LsudHh0AZkHAAEAQUUDCABLsDChxepSl+EJSzMwH4zd8OZpUFLPNAIX0UAxicwfIdXUMCoAUEsBAhQDFAABAGMAXVmYXSAyu8AsAAAAEAAAAAoACwAAAAAAAAAAAIABAAAAAHJlZm1hcC55bWwBmQcAAQBBRQMIAFBLAQIUAxQAAQBjAF1ZmF0z8dghLAAAAGgBAAAJAAsAAAAAAAAAAACAAV8AAABBL21haW4ucHkBmQcAAQBBRQMIAFBLAQIUAxQAAQBjAF1ZmF0AAAAAHgAAAAAAAAALAAsAAAAAAAAAAACAAb0AAABBL2VtcHR5LnR4dAGZBwABAEFFAwgAUEsBAhQDFAABCGMAXVmYXWC0sdMlAAAABwAAAA4ACwAAAAAAAAAAAIABDwEAAEEv0YTQsNC50LsudHh0AZkHAAEAQUUDCABQSwUGAAAAAAQABAAQAQAAawEAAAAA",
        "zipcrypto": "UEsDBBQAAQgIAAAAAFAgMrvAHAAAABAAAAAKAAAAcmVmbWFwLnltbD7UI/O3ZOymMunskuyu58Em7ghQb1DHfBDQtpVQSwMEFAABCAgAAAAAUDPx2CEcAAAAaAEAAAkAAABBL21haW4ucHnH3XU2I29Oa5EkrrAGL4HpaZm5NyXgzlEtjZihUEsDBBQAAQgIAAAAAFAAAAAADgAAAAAAAAALAAAAQS9lbXB0eS50eHSROlMdWGgZQoKZKpJLLVBLAwQUAAEICAAAAABQYLSx0xUAAAAHAAAADgAAAEEv0YTQsNC50LsudHh05U3f4d1UxHcxpktlVfCCgFKX/xz4UEsBAhQDFAABCAgAAAAAUCAyu8AcAAAAEAAAAAoAAAAAAAAAAAAAAKSBAAAAAHJlZm1hcC55bWxQSwECFAMUAAEICAAAAABQM/HYIRwAAABoAQAACQAAAAAAAAAAAAAApIFEAAAAQS9tYWluLnB5UEsBAhQDFAABCAgAAAAAUAAAAAAOAAAAAAAAAAsAAAAAAAAAAAAAAKSBhwAAAEEvZW1wdHkudHh0UEsBAhQDFAABCAgAAAAAUGC0sdMVAAAABwAAAA4AAAAAAAAAAAAAAKSBvgAAAEEv0YTQsNC50LsudHh0UEsFBgAAAAAEAAQA5AAAAP8AAAAAAA==",
        "link": "UEsDBBQAAAAAAAAAIQAKuR8pCwAAAAsAAAAEAAAAZXZpbC9ldGMvcGFzc3dkUEsDBBQAAAAAAF1ZmF2SVKm+BAAAAAQAAAAGAAAAb2sudHh0ZmluZVBLAQIUAxQAAAAAAAAAIQAKuR8pCwAAAAsAAAAEAAAAAAAAAAAAAAD/oQAAAABldmlsUEsBAhQDFAAAAAAAXVmYXZJUqb4EAAAABAAAAAYAAAAAAAAAAAAAAIABLQAAAG9rLnR4dFBLBQYAAAAAAgACAGYAAABVAAAAAAA="
    ]
    static let contents = ["refmap.yml": "main: A/main.py\n", "A/main.py": String(repeating: "print(1)\n", count: 40), "A/empty.txt": "", "A/файл.txt": "unicode"]

    static func unpack(_ url: URL, password: String?) throws -> [String: String] {
        let resources = try AyuGramPluginResources()
        defer { withExtendedLifetime(resources) {} }
        let items = try AyuGramPluginArchive.items(at: url)
        try resources.unpack(items.map { ($0.path, $0.size) }) { targets in
            try AyuGramPluginArchive.extract(targets, from: url, password: password)
        }
        return Dictionary(uniqueKeysWithValues: items.map { item in
            let file = resources.root.appendingPathComponent(item.path)
            return (item.path, (try? String(contentsOf: file, encoding: .utf8)) ?? "?")
        })
    }

    static func failure(_ url: URL, password: String?) -> AyuGramPluginArchive.Failure? {
        do {
            _ = try self.unpack(url, password: password)
            return nil
        } catch {
            return error as? AyuGramPluginArchive.Failure
        }
    }

    static func main() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        var urls: [String: URL] = [:]
        for (name, text) in self.samples {
            let url = folder.appendingPathComponent(name + ".eaf")
            try Data(base64Encoded: text)!.write(to: url)
            urls[name] = url
        }
        let plain = urls["plain"]!
        let listed = try AyuGramPluginArchive.items(at: plain)
        precondition(listed.allSatisfy { !$0.isEncrypted && !$0.isLink })
        let unpacked = try self.unpack(plain, password: nil)
        precondition(unpacked == self.contents)
        for name in ["aes256", "zipcrypto"] {
            let url = urls[name]!
            let items = try AyuGramPluginArchive.items(at: url)
            precondition(items.allSatisfy { $0.isEncrypted })
            precondition(self.failure(url, password: nil) == .password(isWrong: false), name)
            precondition(self.failure(url, password: "wrong") == .password(isWrong: true), name)
            let files = try self.unpack(url, password: "пароль1")
            precondition(files == self.contents, name)
        }
        let links = try AyuGramPluginArchive.items(at: urls["link"]!)
        precondition(links.map { $0.isLink } == [true, false])
        let text = folder.appendingPathComponent("text.eaf")
        try Data("not an archive".utf8).write(to: text)
        precondition(self.failure(text, password: nil) == .notArchive)
        var damaged = try Data(contentsOf: plain)
        damaged.replaceSubrange(100 ..< 112, with: Data(repeating: 255, count: 12))
        try damaged.write(to: text)
        precondition(self.failure(text, password: nil) == .corrupt)
        print("Plugin archives, passwords and damaged files passed")
    }
}
