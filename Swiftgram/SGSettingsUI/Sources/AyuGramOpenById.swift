import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import PromptUI
import OverlayStatusController
import SGSimpleSettings
import SGStrings

public enum AyuGramOpenById {
    static let fallbackBots = ["tgdb_search_bot", "usinfobot"]
    static let askBot = "usinfobot"
    private static let relayBotKey = "ayuGram.openById.relayBot"
    private static let botName = try? NSRegularExpression(pattern: "^[A-Za-z][A-Za-z0-9_]{3,31}$")

    public static func parse(_ input: String) -> Int64? {
        var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        for prefix in ["tg://user?id=", "tg://openmessage?user_id=", "id:", "id", "ID:", "ID"] where text.hasPrefix(prefix) {
            text = String(text.dropFirst(prefix.count)).trimmingCharacters(in: .whitespacesAndNewlines)
            break
        }
        guard !text.isEmpty, text.count <= 19, text.allSatisfy({ $0.isASCII && $0.isNumber }), let value = Int64(text), value > 0 else {
            return nil
        }
        return value
    }

    private static func valid(_ name: String) -> Bool {
        let range = NSRange(name.startIndex..., in: name)
        return botName?.firstMatch(in: name, range: range) != nil
    }

    static func relayBot() -> Signal<String?, NoError> {
        let cached = UserDefaults.standard.string(forKey: relayBotKey).flatMap { valid($0) ? $0 : nil }
        let fetch = Signal<String?, NoError> { subscriber in
            guard let url = AyuGramServer.url("/lookup/bot") else {
                subscriber.putNext(nil)
                subscriber.putCompletion()
                return EmptyDisposable
            }
            var request = URLRequest(url: url)
            request.timeoutInterval = 4.0
            let task = URLSession.shared.dataTask(with: request, completionHandler: { data, response, _ in
                var name: String?
                if (response as? HTTPURLResponse)?.statusCode == 200, let data, let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], let value = json["username"] as? String, AyuGramOpenById.valid(value) {
                    name = value
                    UserDefaults.standard.set(value, forKey: AyuGramOpenById.relayBotKey)
                }
                subscriber.putNext(name)
                subscriber.putCompletion()
            })
            task.resume()
            return ActionDisposable {
                task.cancel()
            }
        }
        if let cached {
            let _ = fetch.startStandalone()
            return .single(cached)
        }
        return fetch
    }

    static func bots() -> Signal<[String], NoError> {
        return relayBot()
        |> map { relay -> [String] in
            var result = fallbackBots
            if let relay, !result.contains(where: { $0.lowercased() == relay.lowercased() }) {
                result.append(relay)
            }
            return result
        }
    }

    static func status(_ status: AyuOpenByIdBotStatus, locale: String) -> String {
        switch status {
        case .empty:
            return i18n("Ayu.OpenById.Status.Empty", locale)
        case .needsStart:
            return i18n("Ayu.OpenById.Status.NeedsStart", locale)
        case .noProfile:
            return i18n("Ayu.OpenById.Status.NoProfile", locale)
        case .unavailable:
            return i18n("Ayu.OpenById.Status.Unavailable", locale)
        }
    }

    static func details(_ reports: [AyuOpenByIdBotReport], id: Int64, locale: String) -> String {
        if reports.isEmpty {
            return i18n("Ayu.OpenById.NotFound", locale, "\(id)")
        }
        let lines = [i18n("Ayu.OpenById.Step.Direct", locale)] + reports.map { "@\($0.bot): \(status($0.status, locale: locale))" }
        return i18n("Ayu.OpenById.NotFoundDetails", locale, "\(id)", lines.map { "• " + $0 }.joined(separator: "\n"))
    }
}

private func ayuGramPushProfile(context: AccountContext, peer: EnginePeer, push: @escaping (ViewController) -> Void) {
    Task { @MainActor in
        context.sharedContext.pushPeerInfoController(context: context, peer: peer, push: { controller in
            push(controller)
        })
    }
}

private func ayuGramAskBotById(context: AccountContext, id: Int64, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let bot = AyuGramOpenById.askBot
    let disposable = MetaDisposable()
    let progress = OverlayStatusController(theme: data.theme, type: .loading(cancelled: {
        disposable.dispose()
    }))
    present(progress)
    disposable.set((context.engine.peers.ayuAskBotById(id: id, bot: bot)
    |> timeout(40.0, queue: Queue.mainQueue(), alternate: .single(.notFound([])))
    |> deliverOnMainQueue).startStrict(next: { result in
        progress.dismiss()
        switch result {
        case let .full(peer), let .partial(peer):
            ayuGramPushProfile(context: context, peer: peer, push: push)
        case .notFound:
            present(textAlertController(context: context, title: i18n("Ayu.OpenById.Title", locale), text: i18n("Ayu.OpenById.Ask.NotFound", locale, "@\(bot)"), actions: [
                TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})
            ]))
        }
    }))
}

public func ayuGramOpenProfileById(context: AccountContext, id: Int64, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    ayuGramOpenProfileById(context: context, id: id, startedBots: [], push: push, present: present)
}

private func ayuGramOpenProfileById(context: AccountContext, id: Int64, startedBots: Set<String>, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let disposable = MetaDisposable()
    let progress = OverlayStatusController(theme: data.theme, type: .loading(cancelled: {
        disposable.dispose()
    }))
    present(progress)
    disposable.set((AyuGramOpenById.bots()
    |> mapToSignal { bots -> Signal<AyuOpenByIdResult, NoError> in
        return context.engine.peers.ayuOpenById(id: id, bots: bots)
    }
    |> timeout(75.0, queue: Queue.mainQueue(), alternate: .single(.notFound([])))
    |> deliverOnMainQueue).startStrict(next: { result in
        progress.dismiss()
        switch result {
        case let .full(peer), let .partial(peer):
            ayuGramPushProfile(context: context, peer: peer, push: push)
        case let .notFound(reports):
            let pending = reports.filter { $0.status == .needsStart && $0.botPeerId != nil && !startedBots.contains($0.bot.lowercased()) }
            if !pending.isEmpty {
                let names = pending.map { "@\($0.bot)" }.joined(separator: ", ")
                present(textAlertController(context: context, title: i18n("Ayu.OpenById.Title", locale), text: i18n("Ayu.OpenById.Start.Text", locale, names), actions: [
                    TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {}),
                    TextAlertAction(type: .defaultAction, title: i18n("Ayu.OpenById.Start.Action", locale), action: {
                        for report in pending {
                            guard let botPeerId = report.botPeerId else {
                                continue
                            }
                            let payload = report.startParam.flatMap { $0.isEmpty ? nil : $0 }
                            let _ = context.engine.messages.requestStartBot(botPeerId: botPeerId, payload: payload).startStandalone()
                        }
                        let started = startedBots.union(pending.map { $0.bot.lowercased() })
                        Queue.mainQueue().after(3.0, {
                            ayuGramOpenProfileById(context: context, id: id, startedBots: started, push: push, present: present)
                        })
                    })
                ]))
                return
            }
            present(textAlertController(context: context, title: i18n("Ayu.OpenById.Title", locale), text: AyuGramOpenById.details(reports, id: id, locale: locale), actions: [
                TextAlertAction(type: .genericAction, title: data.strings.Common_OK, action: {}),
                TextAlertAction(type: .defaultAction, title: i18n("Ayu.OpenById.Ask.Action", locale, "@\(AyuGramOpenById.askBot)"), action: {
                    ayuGramAskBotById(context: context, id: id, push: push, present: present)
                })
            ]))
        }
    }))
}

public func ayuGramOpenByIdPrompt(context: AccountContext, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    present(promptController(context: context, text: i18n("Ayu.OpenById.Prompt", locale), value: "", placeholder: "123456789", characterLimit: 40, apply: { value in
        guard let value else {
            return
        }
        guard let id = AyuGramOpenById.parse(value) else {
            present(textAlertController(context: context, title: nil, text: i18n("Ayu.OpenById.Invalid", locale), actions: [
                TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})
            ]))
            return
        }
        ayuGramOpenProfileById(context: context, id: id, push: push, present: present)
    }))
}
