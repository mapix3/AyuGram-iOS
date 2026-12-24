import Foundation
import UIKit
import WebKit
import CryptoKit
import Display

enum AyuGramPluginWebData {
    private static let key = "ayugram.plugins.web"
    private static var shared: [String: WKWebsiteDataStore] = [:]

    private static func identifier(_ plugin: String) -> UUID {
        let digest = SHA256.hash(data: Data(("ayugram.plugin.web." + plugin).utf8))
        var text = ""
        for (index, byte) in digest.prefix(16).enumerated() {
            if [4, 6, 8, 10].contains(index) {
                text += "-"
            }
            text += String(format: "%02x", Int(byte))
        }
        return UUID(uuidString: text) ?? UUID()
    }

    static func store(_ plugin: String) -> WKWebsiteDataStore {
        if let known = self.shared[plugin] {
            return known
        }
        let store: WKWebsiteDataStore
        if #available(iOS 17.0, *) {
            store = WKWebsiteDataStore(forIdentifier: self.identifier(plugin))
        } else {
            store = WKWebsiteDataStore.nonPersistent()
        }
        self.shared[plugin] = store
        let used = UserDefaults.standard.stringArray(forKey: self.key) ?? []
        if !used.contains(plugin) {
            UserDefaults.standard.set(used + [plugin], forKey: self.key)
        }
        return store
    }

    static func erase(_ plugin: String) {
        DispatchQueue.main.async {
            guard let used = UserDefaults.standard.stringArray(forKey: self.key), used.contains(plugin) else {
                return
            }
            let store = self.store(plugin)
            self.shared.removeValue(forKey: plugin)
            UserDefaults.standard.set(used.filter { $0 != plugin }, forKey: self.key)
            store.removeData(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(), modifiedSince: Date(timeIntervalSince1970: 0.0), completionHandler: {})
        }
    }

    private static func wait<Value>(_ timeout: Double, _ body: @escaping (@escaping (Value) -> Void) -> Void) -> Value? {
        guard !Thread.isMainThread else {
            return nil
        }
        let box = AyuGramPluginBox<Value>()
        let semaphore = DispatchSemaphore(value: 0)
        DispatchQueue.main.async {
            body({ value in
                box.put(value)
                semaphore.signal()
            })
        }
        let _ = semaphore.wait(timeout: .now() + timeout)
        return box.value
    }

    static func cookies(_ plugin: String) -> [[String: Any]] {
        let found: [HTTPCookie]? = self.wait(5.0, { completion in
            self.store(plugin).httpCookieStore.getAllCookies(completion)
        })
        return (found ?? []).map { cookie in
            var value: [String: Any] = ["name": cookie.name, "value": cookie.value, "domain": cookie.domain, "path": cookie.path, "secure": cookie.isSecure, "httpOnly": cookie.isHTTPOnly]
            if let date = cookie.expiresDate {
                value["expires"] = date.timeIntervalSince1970
            }
            return value
        }
    }

    static func setCookie(_ plugin: String, _ value: [String: Any]) -> Bool {
        var properties: [HTTPCookiePropertyKey: Any] = [
            .name: value["name"] as? String ?? "",
            .value: value["value"] as? String ?? "",
            .domain: value["domain"] as? String ?? "",
            .path: value["path"] as? String ?? "/"
        ]
        if (value["secure"] as? NSNumber)?.boolValue == true {
            properties[.secure] = "TRUE"
        }
        if let expires = (value["expires"] as? NSNumber)?.doubleValue {
            properties[.expires] = Date(timeIntervalSince1970: expires)
        }
        guard let cookie = HTTPCookie(properties: properties) else {
            return false
        }
        return self.wait(5.0, { completion in
            self.store(plugin).httpCookieStore.setCookie(cookie, completionHandler: {
                completion(true)
            })
        }) ?? false
    }

    static func clear(_ plugin: String, _ kinds: [String]) -> Bool {
        var types = Set<String>()
        if kinds.contains("cookies") {
            types.insert(WKWebsiteDataTypeCookies)
        }
        if kinds.contains("cache") {
            types.formUnion([WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache])
        }
        if kinds.contains("storage") {
            types.formUnion(WKWebsiteDataStore.allWebsiteDataTypes().subtracting([WKWebsiteDataTypeCookies, WKWebsiteDataTypeDiskCache, WKWebsiteDataTypeMemoryCache]))
        }
        guard !types.isEmpty else {
            return true
        }
        return self.wait(10.0, { completion in
            self.store(plugin).removeData(ofTypes: types, modifiedSince: Date(timeIntervalSince1970: 0.0), completionHandler: {
                completion(true)
            })
        }) ?? false
    }
}

private final class AyuGramPluginWebInbox: NSObject, WKScriptMessageHandler {
    weak var owner: AyuGramPluginWebElement?

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        self.owner?.received(message.body)
    }
}

final class AyuGramPluginWebElement: AyuGramPluginElement, WKNavigationDelegate, WKUIDelegate {
    private static let mark = "ayugram.plugin.bridge"

    private static let opening = """
    (function (all, options) {
        const post = function (value) { try { window.webkit.messageHandlers.ayugram.postMessage(value); } catch (error) {} };
        const plain = function (value) {
            if (value === undefined || value === null) { return null; }
            if (typeof value === "object") { try { return JSON.parse(JSON.stringify(value)); } catch (error) { return String(value); } }
            if (typeof value === "number") { return isFinite(value) ? value : null; }
            return typeof value === "string" || typeof value === "boolean" ? value : String(value);
        };
        const known = window.__ayugram || { ask: window.prompt.bind(window), told: {} };
        if (!window.__ayugram) { Object.defineProperty(window, "__ayugram", { value: known }); }
        for (const name of Object.keys(all)) {
            const target = window[name] || {};
            for (const method of all[name]) {
                target[method] = function () {
                    const answer = known.ask(options.mark, JSON.stringify({ name: name, method: method, args: Array.prototype.slice.call(arguments).map(plain) }));
                    const value = answer ? JSON.parse(answer)[0] : null;
                    return value === null ? undefined : value;
                };
            }
            window[name] = target;
        }
        if (options.console && !known.told.console) {
            known.told.console = true;
            const show = function (value) { if (typeof value === "string") { return value; } const text = plain(value); return typeof text === "object" ? JSON.stringify(text) : String(text); };
            for (const level of ["log", "info", "warn", "error", "debug"]) {
                const own = console[level];
                console[level] = function () {
                    post({ event: "console", level: level, text: Array.prototype.slice.call(arguments).map(show).join(" "), source: location.href, line: 0 });
                    return own.apply(console, arguments);
                };
            }
            window.addEventListener("error", function (event) {
                if (event.message) { post({ event: "console", level: "error", text: String(event.message), source: String(event.filename || ""), line: event.lineno || 0 }); }
            });
        }
        if (options.resources && !known.told.resources && window.PerformanceObserver) {
            known.told.resources = true;
            new PerformanceObserver(function (list) {
                list.getEntries().forEach(function (entry) { post({ event: "resource", url: entry.name, kind: entry.initiatorType || "" }); });
            }).observe({ type: "resource", buffered: true });
        }
    })
    """

    private static let ending = """
    (function (options) {
        const root = document.documentElement;
        if (!root) { return; }
        if (!options.wide && !document.querySelector("meta[name=viewport]")) {
            const meta = document.createElement("meta");
            meta.name = "viewport";
            meta.content = "width=device-width, initial-scale=1";
            (document.head || root).appendChild(meta);
        }
        if (options.scale) { root.style.webkitTextSizeAdjust = options.scale + "%"; }
    })
    """

    private static let sizing = """
    (function () {
        if (!document.body) { return 0; }
        const range = document.createRange();
        range.selectNodeContents(document.body);
        const style = getComputedStyle(document.body);
        const edge = (parseFloat(style.paddingBottom) || 0) + (parseFloat(style.marginBottom) || 0);
        return Math.ceil(range.getBoundingClientRect().bottom + window.scrollY + edge);
    })()
    """

    private let inbox = AyuGramPluginWebInbox()
    private let web: WKWebView
    private var observers: [NSKeyValueObservation] = []
    private var waiting: [Int: (Any?) -> Void] = [:]
    private var order = 0
    private var stamp: Int64 = 0
    private var done = Set<Int64>()
    private var bridges: [String: [String]] = [:]
    private var injected = ""
    private var isOwn = false
    private var isLocal = false
    private var isDetached = false
    private var isRestored = false
    private var isKnown = false
    private var progress = -1
    private var contentHeight: CGFloat = 0.0
    private var burst = (0.0, 0)

    required init(node: AyuGramPluginNode, canvas: AyuGramPluginCanvas) {
        let configuration = WKWebViewConfiguration()
        let options = node.props["options"] as? [String: Any] ?? [:]
        configuration.websiteDataStore = canvas.runtime.map { AyuGramPluginWebData.store($0.name) } ?? .nonPersistent()
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = options.flag("autoplay") ? [] : .all
        configuration.defaultWebpagePreferences.allowsContentJavaScript = options["scripts"] == nil || options.flag("scripts")
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = options.flag("windows")
        configuration.userContentController.add(self.inbox, name: "ayugram")
        self.web = WKWebView(frame: CGRect(), configuration: configuration)
        super.init(node: node, canvas: canvas)
        self.inbox.owner = self
        self.web.navigationDelegate = self
        self.web.uiDelegate = self
        self.web.isOpaque = false
        self.web.scrollView.contentInsetAdjustmentBehavior = .never
        self.addSubview(self.web)
        self.observers = [
            self.web.observe(\.estimatedProgress, options: [.new], changeHandler: { [weak self] web, _ in
                self?.moved(web.estimatedProgress)
            }),
            self.web.observe(\.title, options: [.new], changeHandler: { [weak self] web, _ in
                self?.titled(web.title)
            }),
            self.web.observe(\.canGoBack, options: [.new], changeHandler: { [weak self] _, _ in
                self?.send("history", self?.history ?? [:])
            }),
            self.web.observe(\.canGoForward, options: [.new], changeHandler: { [weak self] _, _ in
                self?.send("history", self?.history ?? [:])
            })
        ]
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.settle()
    }

    override var takesTouches: Bool {
        return true
    }

    private var options: [String: Any] {
        return self.node.props["options"] as? [String: Any] ?? [:]
    }

    private var history: [String: Any] {
        return ["back": self.web.canGoBack, "forward": self.web.canGoForward]
    }

    private func isAsked(_ name: String) -> Bool {
        return (self.node.props["asks"] as? [String])?.contains(name) ?? false
    }

    private func isTold(_ name: String) -> Bool {
        return (self.node.props["tells"] as? [String])?.contains(name) ?? false
    }

    private func settle() {
        let waiting = self.waiting
        self.waiting.removeAll()
        for completion in waiting.values {
            completion(nil)
        }
    }

    private func hold(_ completion: @escaping (Any?) -> Void) -> (Any?) -> Void {
        self.order += 1
        let order = self.order
        self.waiting[order] = completion
        return { [weak self] value in
            self?.waiting.removeValue(forKey: order)?(value)
        }
    }

    private func ask(_ event: String, _ name: String, _ data: [String: Any], timeout: Double, completion: @escaping (Any?) -> Void) {
        let finish = self.hold(completion)
        if let canvas = self.canvas, !self.isDetached {
            canvas.ask(self.node.id, event: event, name, data, timeout: timeout, completion: finish)
        } else {
            finish(nil)
        }
    }

    override func apply(_ changed: Set<String>?) {
        super.apply(changed)
        if changed == nil || changed?.contains("background") == true {
            let color: UIColor = self.node.props["background"] == nil ? .white : .clear
            self.web.backgroundColor = color
            self.web.scrollView.backgroundColor = color
        }
        let options = self.options
        let agent = options.text("agent")
        if self.web.customUserAgent != agent {
            self.web.customUserAgent = agent
        }
        self.inject(options)
        self.load()
        for act in self.node.props["acts"] as? [[String: Any]] ?? [] {
            if let id = act.number("id"), self.done.insert(id).inserted {
                self.act(act.text("name") ?? "", act["value"])
            }
        }
        for script in self.node.props["scripts"] as? [[String: Any]] ?? [] {
            guard let id = script.number("id"), let code = script["code"] as? String, self.done.insert(id).inserted else {
                continue
            }
            self.web.evaluateJavaScript(code, completionHandler: { [weak self] value, _ in
                self?.send("script", ["id": id, "value": AyuGramPluginWebElement.encoded(value)])
            })
        }
    }

    private func inject(_ options: [String: Any]) {
        self.bridges = self.node.props["bridges"] as? [String: [String]] ?? [:]
        let settings: [String: Any] = ["mark": AyuGramPluginWebElement.mark, "console": self.isTold("console"), "resources": self.isTold("resources"), "wide": options.flag("wide"), "scale": options["scale"] as? NSNumber ?? 0]
        let start = AyuGramPluginWebElement.opening + "(" + AyuGramPluginReply.fragment(self.bridges) + ", " + AyuGramPluginReply.fragment(settings) + ");"
        let end = AyuGramPluginWebElement.ending + "(" + AyuGramPluginReply.fragment(settings) + ");"
        let starts = self.node.props["starts"] as? [String] ?? []
        let whole = ([start, end] + starts).joined(separator: "\n")
        guard self.injected != whole else {
            return
        }
        let isFirst = self.injected.isEmpty
        self.injected = whole
        let controller = self.web.configuration.userContentController
        controller.removeAllUserScripts()
        controller.addUserScript(WKUserScript(source: start, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        controller.addUserScript(WKUserScript(source: end, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        for script in starts {
            controller.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        }
        if !isFirst {
            self.web.evaluateJavaScript(start, completionHandler: nil)
        }
    }

    private func load() {
        guard let load = self.node.props["load"] as? [String: Any], let stamp = load.number("stamp"), stamp != self.stamp else {
            return
        }
        self.stamp = stamp
        self.isLocal = false
        if let html = load["html"] as? String {
            let base = load.text("base").flatMap { URL(string: $0) }
            self.isOwn = true
            self.web.loadHTMLString(html, baseURL: base.flatMap { ["http", "https"].contains($0.scheme?.lowercased() ?? "") ? $0 : nil })
            return
        }
        if let path = load["file"] as? String {
            guard AyuGramPythonHost.Configuration.shares(path) else {
                self.canvas?.runtime?.log("warn", "This page is outside of the plugin folders: " + path)
                return
            }
            self.isOwn = true
            self.isLocal = true
            let url = URL(fileURLWithPath: path)
            self.web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
            return
        }
        guard let url = load.text("url").flatMap({ URL(string: $0) }) else {
            return
        }
        guard ["http", "https", "about", "data"].contains(url.scheme?.lowercased() ?? "") else {
            self.canvas?.runtime?.log("warn", "This page cannot be opened in a plugin: " + url.absoluteString)
            return
        }
        var request = URLRequest(url: url)
        for (name, value) in load["headers"] as? [String: String] ?? [:] {
            request.setValue(value, forHTTPHeaderField: name)
        }
        if let body = load.text("body") {
            request.httpMethod = "POST"
            request.httpBody = Data(base64Encoded: body)
            if request.value(forHTTPHeaderField: "Content-Type") == nil {
                request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
            }
        }
        self.isOwn = true
        self.web.load(request)
    }

    private func act(_ name: String, _ value: Any?) {
        switch name {
        case "back":
            self.web.goBack()
        case "forward":
            self.web.goForward()
        case "go":
            if let steps = (value as? NSNumber)?.intValue, let item = self.web.backForwardList.item(at: steps) {
                self.web.go(to: item)
            }
        case "reload":
            self.isOwn = true
            self.web.reload()
        case "stop":
            self.web.stopLoading()
        case "scroll":
            if let place = value as? [NSNumber], place.count == 2 {
                self.web.scrollView.setContentOffset(CGPoint(x: place[0].doubleValue, y: place[1].doubleValue), animated: false)
            }
        default:
            break
        }
    }

    private static func encoded(_ value: Any?) -> String {
        guard let value, !(value is NSNull) else {
            return "null"
        }
        if JSONSerialization.isValidJSONObject([value]) {
            return AyuGramPluginReply.fragment(value)
        }
        return AyuGramPluginReply.fragment(String(describing: value))
    }

    fileprivate func received(_ body: Any) {
        guard !self.isDetached, let value = body as? [String: Any], let event = value["event"] as? String else {
            return
        }
        let now = CACurrentMediaTime()
        if now - self.burst.0 > 1.0 {
            self.burst = (now, 0)
        }
        self.burst.1 += 1
        guard self.burst.1 <= 200 else {
            return
        }
        switch event {
        case "console" where self.isTold("console"):
            self.send("console", ["level": value.text("level") ?? "log", "text": String((value.text("text") ?? "").prefix(4000)), "source": value.text("source") ?? "", "line": value.number("line") ?? 0])
        case "resource" where self.isTold("resources"):
            self.send("resource", ["url": value.text("url") ?? "", "kind": value.text("kind") ?? ""])
        default:
            break
        }
    }

    private func moved(_ progress: Double) {
        let value = max(0, min(100, Int(progress * 100.0)))
        guard value != self.progress else {
            return
        }
        self.progress = value
        self.send("progress", ["value": value])
    }

    private func titled(_ title: String?) {
        if let title, !title.isEmpty {
            self.send("title", ["value": title])
        }
    }

    private func report(_ isDone: Bool) {
        var data = self.history
        data["url"] = self.web.url?.absoluteString ?? ""
        data["title"] = self.web.title ?? ""
        data["done"] = isDone
        self.send("page", data)
    }

    private func grow() {
        self.web.evaluateJavaScript(AyuGramPluginWebElement.sizing, completionHandler: { [weak self] value, _ in
            guard let self, let height = (value as? NSNumber).map({ CGFloat($0.doubleValue) }), height > 0.0, abs(height - self.contentHeight) > 0.5 else {
                return
            }
            self.contentHeight = height
            self.canvas?.needsLayout()
        })
    }

    private func failed(_ error: Error) {
        let error = error as NSError
        if error.domain == NSURLErrorDomain && error.code == NSURLErrorCancelled || error.domain == "WebKitErrorDomain" && error.code == 102 {
            return
        }
        let url = (error.userInfo[NSURLErrorFailingURLErrorKey] as? URL)?.absoluteString ?? self.web.url?.absoluteString ?? ""
        self.send("failed", ["url": url, "code": error.code, "text": error.localizedDescription])
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        self.report(false)
    }

    func webView(_ webView: WKWebView, didReceiveServerRedirectForProvisionalNavigation navigation: WKNavigation!) {
        self.report(false)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        self.send("commit", ["url": self.web.url?.absoluteString ?? ""])
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        self.isRestored = false
        if let zoom = self.options["zoom"] as? NSNumber {
            self.web.scrollView.pinchGestureRecognizer?.isEnabled = zoom.boolValue
        }
        self.report(true)
        self.grow()
        if !self.isKnown, self.options["agent"] == nil {
            self.isKnown = true
            self.web.evaluateJavaScript("navigator.userAgent", completionHandler: { [weak self] value, _ in
                if let value = value as? String {
                    self?.send("agent", ["value": value])
                }
            })
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.7, execute: { [weak self] in
            self?.grow()
        })
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        self.failed(error)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        self.failed(error)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        guard !self.isRestored else {
            return
        }
        self.isRestored = true
        self.isOwn = true
        self.web.reload()
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let request = navigationAction.request
        guard let url = request.url else {
            decisionHandler(.cancel)
            return
        }
        let isMain = navigationAction.targetFrame?.isMainFrame ?? true
        let isOwn = isMain && self.isOwn
        if isMain {
            self.isOwn = false
        }
        let scheme = url.scheme?.lowercased() ?? ""
        let isKnown = ["http", "https", "about", "data", "blob"].contains(scheme) || (scheme == "file" && self.isLocal)
        let kind = navigationAction.navigationType
        let finish: (Bool) -> Void = { [weak self] isTaken in
            if isTaken {
                decisionHandler(.cancel)
            } else if isKnown {
                decisionHandler(.allow)
            } else {
                decisionHandler(.cancel)
                if kind == .linkActivated, let link = AyuGramPluginRuntime.link(url.absoluteString) {
                    self?.canvas?.runtime?.manager?.openURL(link)
                }
            }
        }
        guard !isOwn, self.isAsked("navigate"), request.httpMethod != "POST", kind != .backForward, kind != .reload, isMain || !isKnown else {
            finish(false)
            return
        }
        self.ask("query", "navigate", ["url": url.absoluteString, "main": isMain, "method": request.httpMethod ?? "GET", "headers": request.allHTTPHeaderFields ?? [:], "touched": kind == .linkActivated], timeout: 3.0, completion: { value in
            finish((value as? NSNumber)?.boolValue ?? false)
        })
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let response = navigationResponse.response
        let answer = response as? HTTPURLResponse
        let disposition = answer?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        let url = response.url?.absoluteString ?? ""
        if let answer, answer.statusCode >= 400 {
            var headers: [String: String] = [:]
            for (name, value) in answer.allHeaderFields {
                headers[String(describing: name)] = String(describing: value)
            }
            self.send("refused", ["url": url, "main": navigationResponse.isForMainFrame, "code": answer.statusCode, "headers": headers, "mime": response.mimeType ?? ""])
        }
        guard navigationResponse.canShowMIMEType, !disposition.lowercased().hasPrefix("attachment") else {
            decisionHandler(.cancel)
            self.send("download", ["url": url, "disposition": disposition, "mime": response.mimeType ?? "", "length": response.expectedContentLength])
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge, completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        let space = challenge.protectionSpace
        guard [NSURLAuthenticationMethodHTTPBasic, NSURLAuthenticationMethodHTTPDigest].contains(space.authenticationMethod), challenge.previousFailureCount < 3, self.isAsked("sign") else {
            completionHandler(.performDefaultHandling, nil)
            return
        }
        self.ask("query", "sign", ["host": space.host, "realm": space.realm ?? ""], timeout: 300.0, completion: { value in
            if let pair = value as? [String], pair.count == 2 {
                completionHandler(.useCredential, URLCredential(user: pair[0], password: pair[1], persistence: .forSession))
            } else {
                completionHandler(.performDefaultHandling, nil)
            }
        })
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if navigationAction.targetFrame == nil {
            webView.load(navigationAction.request)
        }
        return nil
    }

    func webViewDidClose(_ webView: WKWebView) {
        self.send("closed")
    }

    private func dialog(_ kind: String, _ text: String, _ initial: String?, completion: @escaping (Any?) -> Void) {
        let finish = self.hold(completion)
        let show: () -> Void = { [weak self] in
            guard let self, !self.isDetached, let runtime = self.canvas?.runtime else {
                finish(nil)
                return
            }
            if kind == "prompt" {
                guard let manager = runtime.manager else {
                    finish(nil)
                    return
                }
                manager.prompt(title: runtime.info.name + " · " + String(text.prefix(300)), value: initial, placeholder: nil, completion: { value in
                    finish(value)
                })
                return
            }
            let strings = runtime.manager
            var buttons = [strings?.localized("OK") ?? "OK"]
            if kind == "confirm" {
                buttons.insert(strings?.localized("Cancel") ?? "Cancel", at: 0)
            }
            AyuGramPluginScreens.shared.choose(runtime, AyuGramPluginCard(dialog: ["title": self.web.url?.host ?? "", "text": text, "buttons": buttons]), completion: { index in
                finish(index == buttons.count - 1)
            })
        }
        guard self.isAsked(kind) else {
            show()
            return
        }
        self.ask("query", kind, ["url": self.web.url?.absoluteString ?? "", "text": text, "value": initial ?? ""], timeout: 900.0, completion: { value in
            guard let answer = value as? [String: Any] else {
                finish(nil)
                return
            }
            if answer.flag("taken") {
                finish(answer["value"])
            } else {
                show()
            }
        })
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        self.dialog("alert", message, nil, completion: { _ in
            completionHandler()
        })
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        self.dialog("confirm", message, nil, completion: { value in
            completionHandler((value as? NSNumber)?.boolValue ?? false)
        })
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        guard prompt == AyuGramPluginWebElement.mark else {
            self.dialog("prompt", prompt, defaultText, completion: { value in
                completionHandler(value as? String)
            })
            return
        }
        guard frame.isMainFrame, let value = AyuGramPluginReply.decode(defaultText) as? [String: Any], let name = value["name"] as? String, let method = value["method"] as? String, self.bridges[name]?.contains(method) == true else {
            completionHandler(nil)
            return
        }
        self.ask("bridge", "bridge", ["name": name, "method": method, "args": value["args"] as? [Any] ?? []], timeout: 30.0, completion: { value in
            completionHandler(value.map { AyuGramPluginReply.fragment([$0]) })
        })
    }

    @available(iOS 15.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        guard self.isAsked("capture") else {
            decisionHandler(.deny)
            return
        }
        self.ask("query", "capture", ["host": origin.host, "camera": type != .microphone, "microphone": type != .camera], timeout: 300.0, completion: { value in
            decisionHandler((value as? NSNumber)?.boolValue == true ? .prompt : .deny)
        })
    }

    override func measure(_ width: AyuGramPluginSpan, _ height: AyuGramPluginSpan) -> CGSize {
        let own = self.contentHeight > 0.0 ? self.contentHeight : 320.0
        return CGSize(width: width.limit ?? 320.0, height: height.isExact ? height.limit ?? own : min(height.limit ?? own, own))
    }

    override func arrange() {
        self.web.frame = self.bounds
    }

    override func detached() {
        self.isDetached = true
        self.observers.forEach { $0.invalidate() }
        self.observers.removeAll()
        self.settle()
        self.web.stopLoading()
        self.web.configuration.userContentController.removeScriptMessageHandler(forName: "ayugram")
        self.web.navigationDelegate = nil
        self.web.uiDelegate = nil
    }
}
