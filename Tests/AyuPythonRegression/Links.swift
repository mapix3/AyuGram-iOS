import Foundation

@main
enum AyuGramPluginLinkTests {
    static func address(_ url: String) -> String {
        guard let value = AyuGramPluginLink.Address(url) else {
            return "-"
        }
        return value.scheme + " " + value.host + (value.isTelegram ? " telegram" : "")
    }

    static func check(_ condition: Bool, _ text: String) {
        guard condition else {
            print("FAIL " + text)
            exit(1)
        }
    }

    static func main() {
        let addresses: [(String, String)] = [
            ("tg://resolve?domain=a", "tg resolve telegram"),
            ("tg:resolve?domain=a", "tg resolve telegram"),
            ("TG://MyPlugin/open/7", "tg myplugin telegram"),
            ("https://t.me/durov", "https t.me telegram"),
            ("t.me/durov", "https t.me telegram"),
            ("durov.t.me", "https durov.t.me telegram"),
            ("t.me:443/durov", "https t.me telegram"),
            ("https://user:pass@t.me.evil.com/x", "https t.me.evil.com"),
            ("https://evil.com/?q=t.me", "https evil.com"),
            ("http://telegram.dog", "http telegram.dog telegram"),
            ("ayugram://chat?user=1", "ayugram chat"),
            ("mailto:a@b.c", "mailto b.c"),
            ("  ", "-"),
            ("", "-")
        ]
        for (url, expected) in addresses {
            check(address(url) == expected, url + " -> " + address(url))
        }
        let matches: (AyuGramPluginLink, String) -> Bool = { link, url in
            return AyuGramPluginLink.Address(url).map { link.matches($0) } ?? false
        }
        let anything = AyuGramPluginLink(scheme: "", host: "", isBefore: true)
        check(matches(anything, "tg://settings") && matches(anything, "https://t.me/a"), "every Telegram link")
        check(!matches(anything, "https://example.com") && !matches(anything, "tel:+100"), "no other links")
        let scheme = AyuGramPluginLink(scheme: "TG", host: "", isBefore: true)
        check(matches(scheme, "tg://anything") && !matches(scheme, "https://t.me/a"), "scheme")
        let web = AyuGramPluginLink(scheme: "https", host: "", isBefore: true)
        check(matches(web, "https://t.me/a") && !matches(web, "https://example.com/a"), "web scheme without a host")
        let host = AyuGramPluginLink(scheme: "tg", host: "MyPlugin", isBefore: false)
        check(matches(host, "tg://myplugin/a") && !matches(host, "tg://other/a") && !matches(host, "https://myplugin/a"), "host")
        let own = AyuGramPluginLink(scheme: "ayugram", host: "", isBefore: true)
        check(matches(own, "ayugram://plugin"), "own scheme")
        var passed = AyuGramPluginPassedLink()
        check(!passed.contains("", at: 0.0), "empty")
        passed.remember("tg://a", at: 10.0)
        check(passed.contains("tg://a", at: 11.0) && !passed.contains("tg://b", at: 11.0) && !passed.contains("tg://a", at: 14.0), "passed")
        print("ok")
    }
}
