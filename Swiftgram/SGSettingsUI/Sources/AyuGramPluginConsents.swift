import Foundation
import UIKit
import Display
import TelegramCore
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import SGStrings

final class AyuGramPluginConsents {
    private struct Prompt {
        let key: String
        let owner: UUID
        let title: String
        let text: String
        let allow: String
        let isDangerous: Bool
        var completions: [(Bool) -> Void]
    }

    weak var manager: AyuGramPluginManager?
    private var queue: [Prompt] = []
    private var shown: Prompt?
    private var refusals: [String: Double] = [:]
    private var approvals = Set<String>()

    func access(_ permission: String, for runtime: AyuGramPluginRuntime, completion: @escaping (Bool) -> Void) {
        DispatchQueue.main.async {
            guard let manager = self.manager, manager.isActive(runtime) else {
                completion(false)
                return
            }
            if runtime.has(permission) {
                completion(true)
                return
            }
            let id = runtime.info.id
            if manager.plugins.first(where: { $0.id == id })?.denied?.contains(permission) == true {
                completion(false)
                return
            }
            let locale = manager.languageCode
            self.ask(key: id + " " + permission, runtime: runtime, text: i18n("Ayu.Plugins.Ask." + permission, locale), allow: i18n("Ayu.Plugins.Allow", locale), isDangerous: false, completion: { allowed in
                if allowed {
                    runtime.grant(permission)
                }
                manager.decide(permission, for: id, allowed: allowed)
                completion(allowed)
            })
        }
    }

    func confirm(_ danger: AyuGramPluginMethods.Danger, method: String, isRepeated: Bool, for runtime: AyuGramPluginRuntime, completion: @escaping (Bool) -> Void) {
        DispatchQueue.main.async {
            guard let manager = self.manager, manager.isActive(runtime) else {
                completion(false)
                return
            }
            let key = runtime.menuToken.uuidString + " " + danger.rawValue + (isRepeated ? " " + method : "")
            if isRepeated, self.approvals.contains(key) {
                completion(true)
                return
            }
            if let refused = self.refusals[key], CFAbsoluteTimeGetCurrent() - refused < 60.0 {
                completion(false)
                return
            }
            let locale = manager.languageCode
            self.ask(key: isRepeated ? key : key + " " + UUID().uuidString, runtime: runtime, text: i18n("Ayu.Plugins.Confirm." + danger.rawValue, locale) + "\n\n" + method, allow: i18n("Ayu.Plugins.AllowOnce", locale), isDangerous: true, completion: { allowed in
                if !allowed {
                    self.refusals[key] = CFAbsoluteTimeGetCurrent()
                } else if isRepeated {
                    self.approvals.insert(key)
                }
                completion(allowed)
            })
        }
    }

    func ask(key: String, runtime: AyuGramPluginRuntime, text: String, allow: String, isDangerous: Bool, completion: @escaping (Bool) -> Void) {
        if self.shown?.key == key {
            self.shown?.completions.append(completion)
            return
        }
        if let index = self.queue.firstIndex(where: { $0.key == key }) {
            self.queue[index].completions.append(completion)
            return
        }
        guard self.queue.count < 20 else {
            completion(false)
            return
        }
        self.queue.append(Prompt(key: key, owner: runtime.menuToken, title: runtime.info.name, text: text, allow: allow, isDangerous: isDangerous, completions: [completion]))
        self.resume()
    }

    func resume() {
        guard self.shown == nil, !self.queue.isEmpty, UIApplication.shared.applicationState == .active, let context = self.manager?.context, let window = context.sharedContext.mainWindow else {
            return
        }
        let prompt = self.queue.removeFirst()
        self.shown = prompt
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let finish: (Bool) -> Void = { [weak self] allowed in
            guard let self, let shown = self.shown, shown.key == prompt.key else {
                return
            }
            self.shown = nil
            for completion in shown.completions {
                completion(allowed)
            }
            self.resume()
        }
        let controller = textAlertController(context: context, title: prompt.title, text: prompt.text, actions: [
            TextAlertAction(type: prompt.isDangerous ? .destructiveAction : .defaultAction, title: prompt.allow, action: {
                finish(true)
            }),
            TextAlertAction(type: .genericAction, title: i18n("Ayu.Plugins.Deny", presentationData.strings.baseLanguageCode), action: {
                finish(false)
            })
        ], actionLayout: .vertical, dismissOnOutsideTap: false)
        window.present(controller, on: .root)
    }

    func forget(_ runtime: AyuGramPluginRuntime) {
        let dropped = self.queue.filter { $0.owner == runtime.menuToken }
        self.queue.removeAll(where: { $0.owner == runtime.menuToken })
        for prompt in dropped {
            for completion in prompt.completions {
                completion(false)
            }
        }
    }

    func reset() {
        let dropped = self.queue
        self.queue.removeAll()
        self.refusals.removeAll()
        self.approvals.removeAll()
        for prompt in dropped {
            for completion in prompt.completions {
                completion(false)
            }
        }
    }
}
