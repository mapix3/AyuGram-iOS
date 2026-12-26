defer { testDefaults.removePersistentDomain(forName: testDomain) }
typealias Guard = AyuGramLinkSafety
let entry = URL(string: "https://www.Example.invalid:443/index")!
let origin = Guard.scriptOrigin(for: entry)!
let next = URL(string: "https://other.example.invalid/")!
testDefaults.set(["example.invalid"], forKey: "ayugram.links.scriptAllowed")
precondition(Guard.shouldBlockScript(for: entry))
precondition(origin == "https://www.example.invalid")
precondition(!Guard.allowScript(for: next, confirmedOrigin: origin, pendingURL: nil))
precondition(!Guard.allowScript(for: entry, confirmedOrigin: origin, pendingURL: next))
precondition(Guard.shouldBlockScript(for: entry) && Guard.shouldBlockScript(for: next))
precondition(Guard.allowScript(for: entry, confirmedOrigin: origin, pendingURL: nil))
precondition(!Guard.shouldBlockScript(for: URL(string: "https://www.example.invalid/other")))
precondition(!Guard.shouldBlockScript(for: URL(string: "../help#part", relativeTo: entry)))
precondition(!Guard.shouldBlockScript(for: URL(string: "#item", relativeTo: entry)))
for address in ["https://example.invalid", "https://other.www.example.invalid", "http://www.example.invalid", "https://www.example.invalid:8443", "tonsite://www.example.invalid"] {
    precondition(Guard.shouldBlockScript(for: URL(string: address)))
}
precondition(!Guard.shouldBlockScript(for: URL(string: "about:blank")))
precondition(!Guard.shouldBlockScript(for: URL(string: "https://telegram.org/")))
Guard.clearAllowedScripts()
precondition(Guard.shouldBlockScript(for: entry))
Guard.scriptGuard = false
precondition(!Guard.shouldBlockScript(for: entry))
Guard.scriptGuard = true
Guard.isVulnerableSystem = false
precondition(!Guard.shouldBlockScript(for: entry))

typealias Config = AyuGramAssistantConfig
let context = AccountContext()
let providers = AyuGramAssistantProvider.all
let gemini = providers.firstIndex { $0.id == "gemini" }!
let initial = providers.firstIndex { $0.id == "groq" }!
Config.providerIndex = initial
var failures = 0
func editor(_ geminiLink: Bool) -> UIAlertController {
    ayuOpenKeyEditor(context: context, gemini: geminiLink, present: { _ in failures += 1 })
    let field = context.alert.textFields![0]
    precondition(field.isSecureTextEntry && (field.text ?? "").isEmpty)
    return context.alert
}
editor(true).tap("Cancel")
editor(true).tap("Ayu.DeepLink.GeminiGet")
editor(true).tap("Ayu.AIKeySaveSwitch", input: "  ")
precondition(Config.providerIndex == initial && stored.isEmpty)
failWrites = true
editor(true).tap("Ayu.AIKeySaveSwitch", input: "first")
precondition(Config.providerIndex == initial && stored.isEmpty && failures == 1)
failWrites = false
editor(true).tap("Ayu.AIKeySaveSwitch", input: "first")
precondition(Config.providerIndex == gemini && Config.current.key == "first")
editor(true).tap("Cancel")
editor(false).tap("Save", input: "  ")
precondition(Config.current.key == "first")
failWrites = true
editor(false).tap("Save", input: "replacement")
precondition(Config.current.key == "first" && failures == 2)
failWrites = false
Config.providerIndex = initial
editor(true).tap("Cancel")
precondition(Config.providerIndex == initial)
editor(true).tap("Ayu.AIKeySwitch")
precondition(Config.providerIndex == gemini && Config.current.key == "first")
let pending = editor(false)
Config.providerIndex = initial
pending.tap("Save", input: "replacement")
precondition(Config.current.key.isEmpty)
Config.providerIndex = gemini
precondition(Config.current.key == "replacement")
editor(false).tap("Ayu.AIKeyDelete")
precondition(Config.current.key.isEmpty && !Config.hasKey(for: providers[gemini]))

Config.providerIndex = 0
precondition(AyuGramServer.isEnabled && AyuGramServer.url("/check")?.absoluteString == AyuGramServer.address + "/check")
precondition(Config.current.refusal(locale: "en") == nil)
final class Silence: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool {
        return true
    }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest {
        return request
    }

    override func startLoading() {
    }

    override func stopLoading() {
    }
}

let silence = URLSessionConfiguration.ephemeral
silence.protocolClasses = [Silence.self]
let session = URLSession(configuration: silence)

func request(_ address: String) -> (task: URLSessionTask, finished: DispatchSemaphore) {
    let finished = DispatchSemaphore(value: 0)
    let task = session.dataTask(with: URL(string: address)!, completionHandler: { _, _, error in
        let code = (error as NSError?)?.code
        precondition(code == NSURLErrorCancelled, "unexpected answer: \(String(describing: error))")
        finished.signal()
    })
    AyuGramServer.start(task)
    return (task, finished)
}

let relayed = request(AyuGramServer.address + "/check")
let direct = request("https://api.openai.com/v1/models")
precondition(relayed.task.state == .running && direct.task.state == .running)
AyuGramServer.setEnabled(false)
precondition(relayed.finished.wait(timeout: .now() + 10.0) == .success)
precondition(request(AyuGramServer.address + "/check").finished.wait(timeout: .now() + 10.0) == .success)
precondition(direct.task.state == .running)
direct.task.cancel()
precondition(direct.finished.wait(timeout: .now() + 10.0) == .success)
precondition(!AyuGramServer.isEnabled && AyuGramServer.url("/check") == nil)
precondition(Config.current.refusal(locale: "en") == "Ayu.Server.AI")
Config.providerIndex = initial
precondition(Config.current.refusal(locale: "en") == "Ayu.AINeedKey")
AyuGramServer.setEnabled(true)
precondition(AyuGramServer.isEnabled)
print("Browser origin policy, server switch and assistant consent: passed")
