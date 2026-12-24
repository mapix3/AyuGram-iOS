import Foundation

struct AyuGramPluginLink {
    struct Address: Equatable {
        private static let telegramHosts: Set<String> = ["t.me", "telegram.me", "telegram.dog"]

        let scheme: String
        let host: String

        init?(_ url: String) {
            let text = url.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !text.isEmpty else {
                return nil
            }
            var scheme = "https"
            var rest = Substring(text)
            if let colon = text.firstIndex(of: ":") {
                let head = text[..<colon]
                if let first = head.unicodeScalars.first, CharacterSet.letters.contains(first), head.unicodeScalars.allSatisfy({ CharacterSet.alphanumerics.contains($0) || $0 == "+" || $0 == "-" }) {
                    scheme = head.lowercased()
                    rest = text[text.index(after: colon)...]
                }
            }
            rest = rest.drop(while: { $0 == "/" })
            var host = rest.prefix(while: { $0 != "/" && $0 != "?" && $0 != "#" })
            if let at = host.lastIndex(of: "@") {
                host = host[host.index(after: at)...]
            }
            if let colon = host.firstIndex(of: ":") {
                host = host[..<colon]
            }
            self.scheme = scheme
            self.host = host.lowercased()
        }

        var isWeb: Bool {
            return self.scheme == "http" || self.scheme == "https"
        }

        var isTelegram: Bool {
            if self.isWeb {
                return Address.telegramHosts.contains(self.host) || self.host.hasSuffix(".t.me")
            }
            return self.scheme == "tg" || self.scheme == "ton"
        }
    }

    let scheme: String
    let host: String
    let isBefore: Bool

    init(scheme: String, host: String, isBefore: Bool) {
        self.scheme = scheme.lowercased()
        self.host = host.lowercased()
        self.isBefore = isBefore
    }

    func matches(_ address: Address) -> Bool {
        if !self.scheme.isEmpty, self.scheme != address.scheme {
            return false
        }
        if !self.host.isEmpty {
            return self.host == address.host
        }
        return address.isTelegram || (!self.scheme.isEmpty && !address.isWeb)
    }
}

struct AyuGramPluginPassedLink {
    private var url = ""
    private var time = 0.0

    mutating func remember(_ url: String, at time: Double) {
        self.url = url
        self.time = time
    }

    func contains(_ url: String, at time: Double) -> Bool {
        return !self.url.isEmpty && self.url == url && time - self.time < 3.0
    }
}
