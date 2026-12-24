import Foundation
import JavaScriptCore
import UserNotifications
import TelegramCore

private let ayuGramPluginPrelude = """
(function(){
  var native = globalThis.__ayu;
  var handlers = {};
  var intercepts = {};
  var hooks = {};
  var pending = {};
  var seq = 0;
  var hid = 0;
  function call(m, a) {
    var r = native.call(m, JSON.stringify(a === undefined ? [] : a));
    if (r === undefined || r === null || r === "") { return undefined; }
    var o = JSON.parse(r);
    if (o.error) { throw new Error(o.error); }
    return o.value;
  }
  function callAsync(m, a) {
    return new Promise(function(resolve, reject) {
      var id = String(++seq);
      pending[id] = { resolve: resolve, reject: reject };
      native.callAsync(m, JSON.stringify(a === undefined ? [] : a), id);
    });
  }
  globalThis.__ayuResolve = function(id, json, err) {
    var p = pending[id];
    if (!p) { return; }
    delete pending[id];
    if (err) { p.reject(new Error(err)); } else { p.resolve(json ? JSON.parse(json).value : undefined); }
  };
  function match(pattern, name) {
    if (pattern === "*" || pattern === name) { return true; }
    if (pattern.slice(-2) === ".*") { return name.indexOf(pattern.slice(0, -1)) === 0; }
    if (pattern.slice(0, 2) === "*.") { return name.slice(-(pattern.length - 1)) === pattern.slice(1); }
    return false;
  }
  function report(e) {
    native.log("error", String(e && e.stack ? e.stack : e));
  }
  var events = {
    on: function(p, f) { var id = ++hid; (handlers[p] = handlers[p] || {})[id] = f; call("events.subscribe", [p]); return id; },
    once: function(p, f) { var id = events.on(p, function(e) { events.off(p, id); f(e); }); return id; },
    off: function(p, id) { if (!handlers[p]) { return; } if (id === undefined) { delete handlers[p]; } else { delete handlers[p][id]; } },
    emit: function(name, data) { call("events.emit", [String(name), data === undefined ? null : data]); }
  };
  globalThis.__ayuEmit = function(name, json) {
    var data = json ? JSON.parse(json) : {};
    for (var p in handlers) {
      if (!match(p, name)) { continue; }
      for (var id in handlers[p]) {
        try { var r = handlers[p][id](data); if (r && typeof r.catch === "function") { r.catch(report); } } catch (e) { report(e); }
      }
    }
  };
  var HookResult = {
    continue: function() { return { kind: "continue" }; },
    cancel: function(reason) { return { kind: "cancel", reason: reason || "" }; },
    modify: function(patch) { return { kind: "modify", patch: patch || {} }; },
    modifyFinal: function(patch) { return { kind: "modify", patch: patch || {}, final: true }; },
    replace: function(value) { return { kind: "modify", patch: value || {}, final: true }; }
  };
  function intercept(name, f, opts) {
    var list = intercepts[name] = intercepts[name] || [];
    list.push({ f: f, priority: (opts && opts.priority) || 0 });
    list.sort(function(a, b) { return b.priority - a.priority; });
    call("intercept.register", [String(name)]);
  }
  globalThis.__ayuIntercept = function(name, json) {
    var data = JSON.parse(json);
    var list = intercepts[name] || [];
    for (var i = 0; i < list.length; i++) {
      var r;
      try { r = list[i].f(data); } catch (e) { report(e); continue; }
      if (!r || r.kind === "continue") { continue; }
      if (r.kind === "cancel") { return JSON.stringify({ cancel: true, reason: r.reason || "" }); }
      if (r.kind === "modify") {
        var next = {};
        for (var k in data) { next[k] = data[k]; }
        for (var k2 in r.patch) { next[k2] = r.patch[k2]; }
        data = next;
        if (r.final) { break; }
      }
    }
    return JSON.stringify({ cancel: false, data: data });
  };
  globalThis.__ayuHook = function(name, json) {
    var f = hooks[name];
    if (!f) { return; }
    try { var r = f(json ? JSON.parse(json) : {}); if (r && typeof r.catch === "function") { r.catch(report); } } catch (e) { report(e); }
  };
  function line(args) {
    var out = [];
    for (var i = 0; i < args.length; i++) {
      var v = args[i];
      if (typeof v === "string") { out.push(v); } else { try { out.push(JSON.stringify(v)); } catch (e) { out.push(String(v)); } }
    }
    return out.join(" ");
  }
  globalThis.console = {
    log: function() { native.log("info", line(arguments)); },
    info: function() { native.log("info", line(arguments)); },
    warn: function() { native.log("warn", line(arguments)); },
    error: function() { native.log("error", line(arguments)); },
    debug: function() { native.log("debug", line(arguments)); }
  };
  var kv = {
    get: function(k) { return call("kv.get", [String(k)]); },
    set: function(k, v) { return call("kv.set", [String(k), v === undefined ? null : v]); },
    delete: function(k) { return call("kv.delete", [String(k)]); },
    keys: function(prefix) { return call("kv.keys", [prefix ? String(prefix) : ""]); },
    clear: function(prefix) { return call("kv.clear", [prefix ? String(prefix) : ""]); }
  };
  globalThis.wg = {
    version: "1.0",
    sdk: { version: function() { return "1.0"; }, host: function() { return "AyuGram"; }, pluginManifest: function() { return call("sdk.manifest", []); } },
    capabilities: { has: function(name) { return call("sdk.has", [String(name)]); } },
    events: events,
    intercept: intercept,
    HookResult: HookResult,
    on: function(name, f) { hooks[String(name)] = f; },
    kv: kv,
    storage: kv,
    messages: {
      send: function(peerId, text, opts) { return callAsync("messages.send", [String(peerId), String(text), opts || {}]); },
      getList: function(peerId, opts) { return callAsync("messages.getList", [String(peerId), opts || {}]); },
      currentChat: function() { return call("messages.currentChat", []); },
      openChat: function(peerId) { return call("messages.openChat", [String(peerId)]); }
    },
    accounts: { getMe: function() { return callAsync("accounts.getMe", []); } },
    tg: { myId: function() { return call("accounts.myId", []); } },
    menu: {
      addItem: function(item) { return call("menu.addItem", [item || {}]); },
      removeItem: function(id) { return call("menu.removeItem", [String(id)]); }
    },
    ui: {
      toast: function(text) { return call("ui.toast", [String(text)]); },
      alert: function(title, text) { return callAsync("ui.alert", [String(title || ""), String(text || "")]); },
      confirm: function(text) { return callAsync("ui.confirm", [String(text || "")]); },
      prompt: function(title, opts) { return callAsync("ui.prompt", [String(title || ""), opts || {}]); }
    },
    net: { fetch: function(url, opts) { return callAsync("net.fetch", [String(url), opts || {}]); } },
    notifications: { show: function(opts) { return callAsync("notifications.show", [opts || {}]); } },
    system: {
      clipboardGet: function() { return call("system.clipboardGet", []); },
      clipboardSet: function(text) { return call("system.clipboardSet", [String(text)]); },
      openURL: function(url) { return call("system.openURL", [String(url)]); },
      haptic: function(kind) { return call("system.haptic", [String(kind || "light")]); }
    },
    log: { write: function(level, tag, text) { native.log(String(level || "info"), "[" + String(tag || "") + "] " + String(text || "")); } },
    translate: function(text, toLang) { return callAsync("ayu.translate", [String(text || ""), toLang ? String(toLang) : ""]); }
  };
  globalThis.ayu = {
    translate: function(text, toLang) { return callAsync("ayu.translate", [String(text || ""), toLang ? String(toLang) : ""]); }
  };
})();
"""

private let ayuGramPluginTimers = "(function(g){var n=g.__ayu,t={},s=0;g.setTimeout=function(f,ms){var id=++s;t[id]={f:f,a:Array.prototype.slice.call(arguments,2)};n.timer(Math.max(0,ms||0),String(id));return id;};g.clearTimeout=function(id){delete t[id];};g.__ayuTimer=function(id){var x=t[id];if(!x){return;}delete t[id];try{x.f.apply(null,x.a);}catch(e){n.log('error',String(e));}};})(globalThis);"

final class AyuGramPluginScript: AyuGramPluginRuntime {
    private let queue: DispatchQueue
    private let queueKey = DispatchSpecificKey<Bool>()
    private let source: String
    private let network: URLSession?
    private var context: JSContext?

    init(info: AyuGramPluginInfo, directory: URL, manager: AyuGramPluginManager, accountPeerId: EnginePeer.Id, source: String) {
        self.source = source
        self.queue = DispatchQueue(label: "ayugram.plugin." + info.id, qos: .userInitiated)
        self.network = info.permissions.contains("network.client") ? AyuGramPluginTransport.session(policy: AyuGramPluginPolicy(permissions: Set(info.permissions), domains: info.domains, allowHTTP: false)) : nil
        super.init(info: info, directory: directory, manager: manager, accountPeerId: accountPeerId)
        self.queue.setSpecific(key: self.queueKey, value: true)
    }

    private func invoke(_ name: String, _ arguments: [Any]) -> JSValue? {
        guard self.isCurrent else {
            return nil
        }
        return self.context?.objectForKeyedSubscript(name)?.call(withArguments: arguments)
    }

    override func start() {
        self.queue.async {
            guard self.isCurrent else {
                return
            }
            let context: JSContext = JSContext()
            context.name = self.info.name
            var failure: String?
            context.exceptionHandler = { [weak self] _, exception in
                let text = exception?.toString() ?? "exception"
                failure = text
                self?.log("error", text)
            }
            let native = JSValue(newObjectIn: context)
            let callBlock: @convention(block) (String, String) -> String = { [weak self] method, arguments in
                return (self?.call(method, AyuGramPluginArguments(json: arguments)) ?? .unloaded).json
            }
            let postBlock: @convention(block) (String, String, String) -> Void = { [weak self] method, arguments, token in
                self?.post(method, AyuGramPluginArguments(json: arguments), completion: { reply in
                    self?.resolve(token, reply)
                })
            }
            let logBlock: @convention(block) (String, String) -> Void = { [weak self] level, text in
                self?.log(level, text)
            }
            let timerBlock: @convention(block) (Double, String) -> Void = { [weak self] delay, token in
                self?.queue.asyncAfter(deadline: .now() + max(0.0, delay) / 1000.0, execute: { [weak self] in
                    let _ = self?.invoke("__ayuTimer", [token])
                })
            }
            native?.setObject(callBlock, forKeyedSubscript: "call" as NSString)
            native?.setObject(postBlock, forKeyedSubscript: "callAsync" as NSString)
            native?.setObject(logBlock, forKeyedSubscript: "log" as NSString)
            native?.setObject(timerBlock, forKeyedSubscript: "timer" as NSString)
            context.setObject(native, forKeyedSubscript: "__ayu" as NSString)
            context.evaluateScript(ayuGramPluginPrelude)
            context.evaluateScript(ayuGramPluginTimers)
            self.context = context
            context.evaluateScript(self.source, withSourceURL: self.directory.appendingPathComponent("main.js"))
            self.manager?.launched(self, failure: failure.map { .plugin($0) })
        }
    }

    override func stop(_ completion: @escaping () -> Void) {
        self.network?.invalidateAndCancel()
        self.queue.async {
            self.context = nil
            self.store.close()
            completion()
        }
    }

    private func resolve(_ token: String, _ reply: AyuGramPluginReply) {
        self.queue.async {
            switch reply {
            case .value:
                let _ = self.invoke("__ayuResolve", [token, reply.json, ""])
            case let .failure(text):
                let _ = self.invoke("__ayuResolve", [token, "", text])
            }
        }
    }

    override func emit(name: String, payload: [String: Any]) {
        guard self.subscribes(name) else {
            return
        }
        let json = AyuGramPluginReply.encode(payload) ?? "{}"
        self.queue.async {
            let _ = self.invoke("__ayuEmit", [name, json])
        }
    }

    override func tapped(_ item: AyuGramPluginMenuItem, payload: [String: Any], held: Bool) {
        let json = AyuGramPluginReply.encode(payload) ?? "{}"
        self.queue.async {
            let _ = self.invoke("__ayuHook", [item.hookName, json])
        }
    }

    override func beforeSend(_ payload: [String: Any], completion: @escaping ([String: Any]?) -> Void) {
        let name = "message.beforeSend"
        let json = AyuGramPluginReply.encode(payload) ?? "{}"
        let pending = AyuGramPluginBox(completion)
        self.queue.async {
            let result = self.invoke("__ayuIntercept", [name, json])?.toString()
            pending.take()?(AyuGramPluginReply.decode(result) as? [String: Any])
        }
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.8, execute: {
            guard let completion = pending.take() else {
                return
            }
            self.log("warn", name + " took too long and was skipped")
            completion(nil)
        })
    }

    override func call(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply {
        if let refusal = self.refusal(method) {
            return refusal
        }
        switch method {
        case "sdk.manifest":
            return .value(["id": self.info.id, "name": self.info.name, "version": self.info.version, "author": self.info.author, "permissions": self.info.permissions, "domains": self.info.domains])
        case "sdk.has":
            let name = arguments.string(0) ?? ""
            let known = ["events", "intercept", "kv", "messages.send", "messages.getList", "menu", "ui.toast", "ui.alert", "ui.confirm", "ui.prompt", "net.fetch", "notifications", "accounts.getMe"]
            return .value(known.contains(where: { name.hasPrefix($0) }))
        case "events.emit":
            if let name = arguments.string(0) {
                self.manager?.broadcast(name: "plugin." + self.info.id + "." + name, payload: ["data": arguments[1] ?? NSNull()])
            }
            return .value(true)
        case "messages.currentChat":
            return .value(self.manager?.currentPeer.map { String($0.toInt64()) })
        case "messages.openChat":
            guard let peerId = arguments.int64(0).map(EnginePeer.Id.init) else {
                return .failure("bad peer id")
            }
            DispatchQueue.main.async {
                guard self.isCurrent else {
                    return
                }
                self.manager?.openChat(peerId: peerId)
            }
            return .value(true)
        case "accounts.myId":
            return .value(String(self.accountPeerId.toInt64()))
        case "kv.get", "kv.set", "kv.delete", "kv.keys", "kv.clear", "events.subscribe", "intercept.register", "menu.addItem", "menu.removeItem", "ui.toast", "system.clipboardGet", "system.clipboardSet", "system.openURL", "system.haptic":
            return super.call(method, arguments)
        default:
            return .failure("unknown method " + method)
        }
    }

    override func post(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        if let refusal = self.refusal(method) {
            completion(refusal)
            return
        }
        guard let manager = self.manager else {
            completion(.unloaded)
            return
        }
        switch method {
        case "messages.send":
            guard let peerId = arguments.int64(0).map(EnginePeer.Id.init), let text = arguments.string(1), !text.isEmpty else {
                completion(.arguments)
                return
            }
            let options = arguments.object(2)
            manager.send(peerId: peerId, text: String(text.prefix(4096)), silent: options.flag("silent"), completion: { id in
                completion(id.map { .value(["peerId": String(peerId.toInt64()), "id": $0]) } ?? .failure("not sent"))
            })
        case "messages.getList":
            guard let peerId = arguments.int64(0).map(EnginePeer.Id.init) else {
                completion(.failure("bad peer id"))
                return
            }
            let limit = max(1, min(200, Int(arguments.object(1).number("limit") ?? 50)))
            manager.messages(peerId: peerId, limit: limit, completion: { list in
                completion(.value(list))
            })
        case "accounts.getMe":
            manager.me(completion: { me in
                completion(me.map { .value($0) } ?? .failure("no account"))
            })
        case "ui.alert", "ui.confirm":
            let confirm = method == "ui.confirm"
            let title = confirm ? "" : arguments.string(0) ?? ""
            let text = arguments.string(confirm ? 0 : 1) ?? ""
            DispatchQueue.main.async {
                guard self.isCurrent else {
                    return
                }
                manager.alert(title: self.info.name + (title.isEmpty ? "" : " · " + title), text: text, confirm: confirm, completion: { value in
                    completion(.value(confirm ? value : true))
                })
            }
        case "ui.prompt":
            let title = String((arguments.string(0) ?? "").prefix(160))
            let options = arguments.object(1)
            DispatchQueue.main.async {
                guard self.isCurrent else {
                    return
                }
                manager.prompt(title: self.info.name + (title.isEmpty ? "" : " · " + title), value: options.text("value"), placeholder: options.text("placeholder"), completion: { value in
                    completion(.value(value))
                })
            }
        case "ayu.translate":
            guard let text = arguments.string(0), !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                completion(.value(""))
                return
            }
            let requested = (arguments.string(1) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            AyuGramPluginTranslator.shared.translateText(String(text.prefix(4000)), to: requested.isEmpty ? manager.languageCode : requested, rateLimitKey: self.info.id, completion: { translated, failure in
                completion(translated.map { .value($0) } ?? .failure(failure ?? "translation failed"))
            })
        case "net.fetch":
            self.fetch(arguments, completion: completion)
        case "notifications.show":
            let options = arguments.object(0)
            let content = UNMutableNotificationContent()
            content.title = String((options.text("title") ?? self.info.name).prefix(120))
            content.body = String((options.text("body") ?? "").prefix(600))
            if options["sound"] as? Bool ?? true {
                content.sound = .default
            }
            let identifier = "ayugram.plugin." + self.info.id + "." + UUID().uuidString
            let request = UNNotificationRequest(identifier: identifier, content: content, trigger: UNTimeIntervalNotificationTrigger(timeInterval: max(1.0, options.real("delay") ?? 1.0), repeats: false))
            UNUserNotificationCenter.current().add(request, withCompletionHandler: { error in
                completion(error.map { .failure($0.localizedDescription) } ?? .value(identifier))
            })
        default:
            completion(.failure("unknown method " + method))
        }
    }

    private func fetch(_ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard let network = self.network, let url = arguments.string(0).flatMap(URL.init(string:)), url.scheme?.lowercased() == "https", self.policy.permits(url) else {
            completion(.failure("this address is not in the plugin domains"))
            return
        }
        let options = arguments.object(1)
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: min(60.0, options.real("timeout") ?? 30.0))
        request.httpMethod = options.text("method")?.uppercased() ?? "GET"
        for (key, value) in options["headers"] as? [String: Any] ?? [:] where AyuGramPluginPolicy.permitsHeader(key, value: String(describing: value)) {
            request.setValue(String(describing: value), forHTTPHeaderField: key)
        }
        if let body = options["body"] {
            if let string = body as? String {
                request.httpBody = string.data(using: .utf8)
            } else if JSONSerialization.isValidJSONObject(body), let data = try? JSONSerialization.data(withJSONObject: body) {
                request.httpBody = data
                if request.value(forHTTPHeaderField: "Content-Type") == nil {
                    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                }
            }
        }
        network.dataTask(with: request, completionHandler: { data, response, error in
            if let error {
                completion(.failure(error.localizedDescription))
                return
            }
            let http = response as? HTTPURLResponse
            var headers: [String: String] = [:]
            for (key, value) in http?.allHeaderFields ?? [:] {
                headers[String(describing: key).lowercased()] = String(describing: value)
            }
            let body = data.flatMap { String(data: $0.prefix(4 * 1024 * 1024), encoding: .utf8) } ?? ""
            completion(.value(["status": http?.statusCode ?? 0, "headers": headers, "body": body]))
        }).resume()
    }
}
