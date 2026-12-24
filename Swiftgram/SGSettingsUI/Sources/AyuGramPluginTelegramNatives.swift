import Foundation
import UIKit
import Photos
import Display
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext
import ChatInterfaceState
import TelegramPresentationData
import SGSimpleSettings

extension AyuGramPythonRuntime {
    private func read<T>(_ body: @escaping (AyuGramPluginTL, Transaction) -> T?) -> T? {
        guard let context = self.manager?.context, context.account.peerId == self.accountPeerId else {
            return nil
        }
        let accountPeerId = self.accountPeerId
        let signal = context.account.postbox.transaction { transaction -> T? in
            return body(AyuGramPluginTL(accountPeerId: accountPeerId, transaction: transaction), transaction)
        }
        return ayuGramPluginAwait(signal).flatMap { $0 }
    }

    private func peer(_ dialogId: Int64) -> AyuGramPluginTL.Object? {
        return self.read { tl, transaction in
            return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction).flatMap { transaction.getPeer($0) }.flatMap { tl.entity($0) }
        }
    }

    private func full(_ dialogId: Int64) -> AyuGramPluginTL.Object? {
        let load: () -> (PeerId, AyuGramPluginTL.Object?)? = {
            return self.read { tl, transaction in
                return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction).map { ($0, tl.full($0)) }
            }
        }
        guard let (peerId, known) = load() else {
            return nil
        }
        if let known {
            return known
        }
        guard let context = self.manager?.context else {
            return nil
        }
        let _ = ayuGramPluginAwait(context.engine.peers.fetchAndUpdateCachedPeerData(peerId: peerId), timeout: 2.5)
        return load()?.1
    }

    func telegramCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        switch method {
        case "tg.connected":
            return .value(self.manager?.isConnected ?? false)
        case "tl.pts":
            guard let pts = arguments.int32(0), let count = arguments.int32(1) else {
                return .arguments
            }
            self.manager?.context?.engine.ayuPluginApply(pts: pts, count: count, channelId: arguments.int64(2))
            return .value(true)
        case "tg.peer":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            return .value(self.peer(dialogId))
        case "tg.full":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            return .value(self.full(dialogId))
        case "tg.search":
            let name = (arguments.string(0) ?? "").lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "@ "))
            guard !name.isEmpty else {
                return .value(nil)
            }
            return .value(self.read { tl, transaction -> AyuGramPluginTL.Object? in
                let found = transaction.searchPeers(query: name, predicate: nil).compactMap { $0.peer }.first(where: { peer in
                    return peer.addressName?.lowercased() == name || peer.usernames.contains(where: { $0.isActive && $0.username.lowercased() == name })
                })
                return found.flatMap { tl.entity($0) }
            })
        case "tg.dialog":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            return .value(self.read { tl, transaction in
                return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction).flatMap { tl.dialog($0) }
            })
        case "tg.dialogs":
            let options = arguments.object(0)
            let folder = Int32(clamping: options.number("folder") ?? 0)
            let limit = max(1, min(1000, Int(clamping: options.number("limit") ?? 200)))
            return .value(self.read { tl, _ in
                return tl.dialogs(folder: folder, limit: limit)
            } ?? [])
        case "tg.contacts":
            return .value(self.read { tl, _ in
                return tl.contacts()
            } ?? [])
        case "tg.unread":
            return .value(Int(self.read { tl, _ in
                return tl.unread()
            } ?? 0))
        case "tg.message":
            guard let dialogId = arguments.int64(0), let id = arguments.int64(1) else {
                return .arguments
            }
            return .value(self.read { tl, transaction in
                return AyuGramPluginDialogs.message(dialogId, id, transaction: transaction).map { tl.message($0) }
            })
        case "tg.history":
            guard let dialogId = arguments.int64(0) else {
                return .arguments
            }
            let limit = max(1, min(2000, Int(clamping: arguments.object(1).number("limit") ?? 50)))
            return .value(self.read { tl, transaction -> [AyuGramPluginTL.Object]? in
                guard let peerId = AyuGramPluginDialogs.peerId(dialogId, transaction: transaction) else {
                    return nil
                }
                var messages: [Message] = []
                for namespace in [Namespaces.Message.Cloud, Namespaces.Message.Local, Namespaces.Message.SecretIncoming] {
                    var count = 0
                    transaction.withAllMessages(peerId: peerId, namespace: namespace, reversed: true, { message in
                        messages.append(message)
                        count += 1
                        return count < limit
                    })
                }
                return messages.sorted(by: { $0.index > $1.index }).prefix(limit).map { tl.message($0) }
            } ?? [])
        case "chat.selected":
            let selected = ayuGramPluginOnMain { AyuGramPluginNavigation.chat(of: self.manager?.context)?.selectedMessageIds } ?? nil
            guard let ids = selected, !ids.isEmpty else {
                return .value([])
            }
            return .value(self.read { tl, transaction in
                return ids.sorted().compactMap { transaction.getMessage($0) }.map { tl.message($0) }
            } ?? [])
        case "chat.draft":
            guard let dialogId = arguments.int64(0), let context = self.manager?.context else {
                return .arguments
            }
            guard let peerId = self.read({ _, transaction in AyuGramPluginDialogs.peerId(dialogId, transaction: transaction) }) else {
                return .value(nil)
            }
            let state = ayuGramPluginAwait(context.engine.peers.getOpaqueChatInterfaceState(peerId: peerId, threadId: nil)).flatMap { $0 }
            return .value(state?.synchronizeableInputState?.text)
        case "chat.setDraft":
            guard let dialogId = arguments.int64(0), let context = self.manager?.context else {
                return .arguments
            }
            let text = arguments.string(1) ?? ""
            guard let peerId = self.read({ _, transaction in AyuGramPluginDialogs.peerId(dialogId, transaction: transaction) }) else {
                return .value(false)
            }
            let isOpen = ayuGramPluginOnMain { () -> Bool in
                guard let chat = AyuGramPluginNavigation.chat(of: context), chat.chatLocation.peerId == peerId, let input = chat as? AyuGramPluginChat else {
                    return false
                }
                input.ayuPluginSetInput(text)
                return true
            }
            if isOpen != true {
                let _ = ChatInterfaceState.update(engine: context.engine, peerId: peerId, threadId: nil, { state in
                    return state.withUpdatedComposeInputState(ChatTextInputState(inputText: NSAttributedString(string: text)))
                }).startStandalone()
            }
            return .value(true)
        case "media.path":
            let source = arguments.object(0)
            if let path = source.text("path") {
                return .value(path)
            }
            guard let context = self.manager?.context, let download = self.read({ _, transaction in AyuGramPluginDownload.find(context: context, transaction: transaction, source: source, isPreview: source.flag("preview")) }) else {
                return .value(nil)
            }
            return .value(download.ready(context: context))
        case "media.info":
            guard let path = arguments.string(0), AyuGramPythonHost.Configuration.shares(path) else {
                return .failure("the file is outside of the plugin folders")
            }
            return .value(AyuGramPluginMediaInfo.read(URL(fileURLWithPath: path)))
        case "media.cover":
            guard let path = arguments.string(0), AyuGramPythonHost.Configuration.shares(path) else {
                return .failure("the file is outside of the plugin folders")
            }
            return .value(AyuGramPluginMediaInfo.cover(URL(fileURLWithPath: path))?.base64EncodedString())
        default:
            return AyuGramPluginNavigation.call(self, method, arguments)
        }
    }

    func telegramPost(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) -> Bool {
        guard let manager = self.manager, let context = manager.context else {
            completion(.unloaded)
            return true
        }
        switch method {
        case "messages.sendDialog":
            manager.sendDialog(self, arguments, completion: completion)
        case "messages.sendFile":
            manager.sendFile(self, arguments, completion: completion)
        case "messages.editDialog":
            manager.editDialog(self, arguments, completion: completion)
        case "tg.forward":
            manager.forward(self, arguments, completion: completion)
        case "tl.invoke":
            self.invoke(context, arguments, completion: completion)
        case "tl.process":
            guard let data = arguments.string(0).flatMap({ Data(base64Encoded: $0) }) else {
                completion(.arguments)
                return true
            }
            let _ = context.engine.ayuPluginProcess(data: data).startStandalone(next: { result in
                switch result {
                case .applied:
                    completion(.value(true))
                case .unreadable:
                    completion(.failure("these updates cannot be read"))
                case let .forged(forgery):
                    self.manager?.forged(self, forgery)
                    completion(.failure("Telegram never sent " + forgery.name + ", the change is refused"))
                }
            })
        case "tg.delete", "tg.deleteLocal":
            guard let dialogId = arguments.int64(0) else {
                completion(.arguments)
                return true
            }
            let ids = arguments.ids(1)
            let isLocal = method == "tg.deleteLocal"
            let forEveryone = arguments.bool(2)
            let _ = (context.account.postbox.transaction { transaction -> [MessageId] in
                return AyuGramPluginDialogs.messageIds(dialogId, ids, transaction: transaction)
            }
            |> mapToSignal { ids -> Signal<Void, NoError> in
                if ids.isEmpty {
                    return .single(Void())
                }
                return isLocal ? context.engine.ayuPluginDeleteLocally(ids: ids) : context.engine.messages.deleteMessagesInteractively(messageIds: ids, type: forEveryone ? .forEveryone : .forLocalPeer)
            }
            |> take(1)).startStandalone(completed: {
                completion(.value(true))
            })
        case "tg.deleteDialog":
            guard let dialogId = arguments.int64(0) else {
                completion(.arguments)
                return true
            }
            let onlyHistory = arguments.bool(1)
            let forEveryone = arguments.bool(2)
            manager.consents.confirm(.deletion, method: onlyHistory ? "messages.deleteHistory" : "deleteDialog", isRepeated: false, for: self, completion: { allowed in
                guard allowed else {
                    completion(.failure("the user did not allow deleting the chat"))
                    return
                }
                let _ = (context.account.postbox.transaction { transaction -> PeerId? in
                    return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction)
                }
                |> mapToSignal { peerId -> Signal<Void, NoError> in
                    guard let peerId else {
                        return .single(Void())
                    }
                    if onlyHistory {
                        return context.engine.messages.clearHistoryInteractively(peerId: peerId, threadId: nil, type: forEveryone ? .forEveryone : .forLocalPeer)
                    }
                    return context.engine.peers.removePeerChat(peerId: peerId, reportChatSpam: false, deleteGloballyIfPossible: forEveryone)
                }
                |> take(1)).startStandalone(completed: {
                    completion(.value(true))
                })
            })
        case "tg.markRead":
            guard let dialogId = arguments.int64(0) else {
                completion(.arguments)
                return true
            }
            let _ = (context.account.postbox.transaction { transaction -> MessageIndex? in
                return AyuGramPluginDialogs.peerId(dialogId, transaction: transaction).flatMap { transaction.getTopPeerMessageIndex(peerId: $0) }
            }
            |> mapToSignal { index -> Signal<Void, NoError> in
                return index.map { context.engine.messages.applyMaxReadIndexInteractively(index: $0) } ?? .single(Void())
            }
            |> take(1)).startStandalone(completed: {
                completion(.value(true))
            })
        case "media.fetch":
            let source = arguments.object(0)
            if let path = source.text("path") {
                completion(.value(path))
                return true
            }
            let _ = (context.account.postbox.transaction { transaction -> AyuGramPluginDownload? in
                return AyuGramPluginDownload.find(context: context, transaction: transaction, source: source, isPreview: source.flag("preview"))
            }
            |> mapToSignal { download -> Signal<String?, NoError> in
                guard let download else {
                    return .single(nil)
                }
                return Signal { subscriber in
                    subscriber.putNext(download.ready(context: context))
                    subscriber.putCompletion()
                    return EmptyDisposable
                }
                |> runOn(Queue.concurrentDefaultQueue())
                |> mapToSignal { path -> Signal<String?, NoError> in
                    return path == nil ? download.fetch(context: context) : .single(path)
                }
            }
            |> take(1)).startStandalone(next: { path in
                completion(path.map { .value($0) } ?? .failure("the file cannot be loaded"))
            })
        case "media.save":
            guard let path = arguments.string(0), AyuGramPythonHost.Configuration.shares(path) else {
                completion(.failure("the file is outside of the plugin folders"))
                return true
            }
            self.save(context, URL(fileURLWithPath: path), arguments.object(1), completion: completion)
        default:
            return false
        }
        return true
    }

    private func invoke(_ context: AccountContext, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        guard let data = arguments.string(1).flatMap({ Data(base64Encoded: $0) }), let (name, level) = AyuGramPluginDispatcher.methods.describe(data) else {
            completion(.value(["code": 400, "text": "METHOD_INVALID"]))
            return
        }
        let options = arguments.object(2)
        let perform: () -> Void = {
            guard self.isCurrent else {
                completion(.unloaded)
                return
            }
            let deleted = (options["deleted"] as? [Any] ?? []).compactMap { AyuGramPluginArguments.int64($0).flatMap { Int32(exactly: $0) } }
            let effects = AyuGramPluginEffects(channelId: options.number("channelId"), deletedIds: deleted)
            let _ = context.engine.ayuPluginInvoke(method: name, data: data, effects: effects).startStandalone(next: { answer in
                switch answer {
                case let .data(data):
                    completion(.value(["data": data.base64EncodedString()]))
                case let .error(code, text):
                    completion(.value(["code": Int(code), "text": text]))
                }
            })
        }
        switch level {
        case .allowed:
            perform()
        case .blocked:
            self.log("warn", name + " is not available to plugins")
            completion(.value(["code": 403, "text": "METHOD_NOT_ALLOWED"]))
        case let .confirm(danger, repeated):
            self.manager?.consents.confirm(danger, method: name, isRepeated: repeated, for: self, completion: { allowed in
                if allowed {
                    perform()
                } else {
                    completion(.value(["code": 403, "text": "CANCELLED_BY_USER"]))
                }
            })
        }
    }

    private func save(_ context: AccountContext, _ url: URL, _ options: [String: Any], completion: @escaping AyuGramPluginCompletion) {
        let kind = options.text("kind") ?? ""
        guard kind == "photo" || kind == "video" else {
            DispatchQueue.main.async {
                AyuGramPluginNavigation.share(context, items: [url], completion: { done in
                    completion(.value(done))
                })
            }
            return
        }
        PHPhotoLibrary.shared().performChanges({
            let request = PHAssetCreationRequest.forAsset()
            request.addResource(with: kind == "photo" ? .photo : .video, fileURL: url, options: nil)
        }, completionHandler: { done, error in
            completion(done ? .value(true) : .failure(error?.localizedDescription ?? "the file was not saved"))
        })
    }
}
