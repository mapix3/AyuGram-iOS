import Foundation
import TelegramPresentationData
import SGSimpleSettings
import SwiftSignalKit
import TelegramCore

/// A bot that runs on the user's own AI provider key: one of `appConfig.agent_bot_ids`. Its profile manages the keys
/// and its chat uses the agent composer.
public func isAgentBotPeer(appConfiguration: AppConfiguration, peerId: EnginePeer.Id) -> Bool {
    guard peerId.namespace == Namespaces.Peer.CloudUser, let data = appConfiguration.data, let botIds = data["agent_bot_ids"] as? [Any] else {
        return false
    }
    let id = peerId.id._internalGetInt64Value()
    return botIds.contains(where: { value in
        if let value = value as? NSNumber {
            return value.int64Value == id
        } else if let value = value as? String {
            return Int64(value) == id
        } else {
            return false
        }
    })
}

public func chatIsAgentChat(appConfiguration: AppConfiguration, peerId: EnginePeer.Id?) -> Bool {
    guard let peerId else {
        return false
    }
    return chatForcesBubbleFreeMode(peerId: peerId) || isAgentBotPeer(appConfiguration: appConfiguration, peerId: peerId)
}

public func ayuConversationBackdropIsShown() -> Signal<Bool, NoError> {
    return Signal { subscriber in
        subscriber.putNext(AyuGramAppearance.shared.showsConversations)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramAppearance.didChange, object: nil, queue: .main) { _ in
            subscriber.putNext(AyuGramAppearance.shared.showsConversations)
        }
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
        }
    }
    |> distinctUntilChanged
}
