import Foundation
import SwiftSignalKit
import Postbox
import TelegramCore
import AccountContext

final class AyuGramPluginOpener {
    weak var manager: AyuGramPluginManager?
    private var passed = AyuGramPluginPassedLink()

    private var runtimes: [AyuGramPythonRuntime] {
        return (self.manager?.active ?? []).compactMap { $0 as? AyuGramPythonRuntime }
    }

    func openLink(_ url: String, isExternal: Bool, completion: @escaping (Bool) -> Void) -> Bool {
        let now = ProcessInfo.processInfo.systemUptime
        guard !self.passed.contains(url, at: now), let address = AyuGramPluginLink.Address(url) else {
            return false
        }
        let interested = self.runtimes.filter { $0.links.contains(where: { $0.matches(address) }) }
        guard !interested.isEmpty else {
            return false
        }
        let asked = interested.filter { $0.links.contains(where: { $0.isBefore && $0.matches(address) }) }
        guard !asked.isEmpty else {
            self.pass(url, address, isExternal: isExternal)
            return false
        }
        self.ask(asked[...], url: url, isExternal: isExternal, completion: { isConsumed in
            if !isConsumed {
                self.pass(url, address, isExternal: isExternal)
            }
            completion(isConsumed)
        })
        return true
    }

    private func pass(_ url: String, _ address: AyuGramPluginLink.Address, isExternal: Bool) {
        self.passed.remember(url, at: ProcessInfo.processInfo.systemUptime)
        for runtime in self.runtimes where runtime.links.contains(where: { !$0.isBefore && $0.matches(address) }) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: {
                runtime.openLink(url, isExternal: isExternal, isBefore: false, completion: { _ in })
            })
        }
    }

    private func ask(_ runtimes: ArraySlice<AyuGramPythonRuntime>, url: String, isExternal: Bool, completion: @escaping (Bool) -> Void) {
        guard let runtime = runtimes.first else {
            completion(false)
            return
        }
        runtime.openLink(url, isExternal: isExternal, isBefore: true, completion: { isConsumed in
            DispatchQueue.main.async {
                if isConsumed {
                    completion(true)
                } else {
                    self.ask(runtimes.dropFirst(), url: url, isExternal: isExternal, completion: completion)
                }
            }
        })
    }

    func openFile(context: AccountContext, message: Message, file: TelegramMediaFile, place: String, otherwise: @escaping () -> Void) -> Bool {
        let name = file.fileName ?? ""
        let fileExtension = (name as NSString).pathExtension.lowercased()
        guard !fileExtension.isEmpty else {
            return false
        }
        var found: (runtime: AyuGramPythonRuntime, key: String)?
        for runtime in self.runtimes {
            if let entry = runtime.files.first(where: { $0.value == fileExtension }) {
                found = (runtime, entry.key)
                break
            }
        }
        guard let found, let download = AyuGramPluginDownload.media(file, reference: .message(message: MessageReference(message), media: file)) else {
            return false
        }
        let payload: [String: Any] = ["name": name, "place": place, "dialogId": String(ayuGramDialogId(message.id.peerId)), "messageId": Int(message.id.id), "text": message.text]
        let path: Signal<String?, NoError> = deferred {
            if let ready = download.ready(context: context) {
                return .single(ready)
            }
            return download.fetch(context: context)
        }
        |> runOn(Queue.concurrentDefaultQueue())
        let _ = path.startStandalone(next: { path in
            guard let path else {
                DispatchQueue.main.async(execute: otherwise)
                return
            }
            found.runtime.openFile(key: found.key, payload: payload.merging(["path": path], uniquingKeysWith: { $1 }), completion: { isOpened in
                if !isOpened {
                    DispatchQueue.main.async(execute: otherwise)
                }
            })
        })
        return true
    }
}

extension AyuGramPluginManager {
    public func openLink(_ url: String, isExternal: Bool, completion: @escaping (Bool) -> Void) -> Bool {
        return self.opener.openLink(url, isExternal: isExternal, completion: completion)
    }

    public func openFile(context: AccountContext, message: Message, file: TelegramMediaFile, place: String, otherwise: @escaping () -> Void) -> Bool {
        return self.opener.openFile(context: context, message: message, file: file, place: place, otherwise: otherwise)
    }
}
