import Foundation

public enum AyuProfileMenuCommand: Equatable {
    case history
    case exportChat
    case floatChat
    case floatProfile
    case pipChat
    case peekOnline
    case plugin(index: Int, title: String)
}

public struct AyuProfileMenuFacts: Equatable {
    public var isSecretChat: Bool
    public var isUser: Bool
    public var isBot: Bool
    public var isSelf: Bool
    public var pluginTitles: [String]

    public init(isSecretChat: Bool, isUser: Bool, isBot: Bool, isSelf: Bool, pluginTitles: [String]) {
        self.isSecretChat = isSecretChat
        self.isUser = isUser
        self.isBot = isBot
        self.isSelf = isSelf
        self.pluginTitles = pluginTitles
    }
}

public func ayuProfileMenuEntries(_ facts: AyuProfileMenuFacts) -> [ProfileMenuEntry] {
    func item(_ command: AyuProfileMenuCommand) -> ProfileMenuEntry {
        return .item(ProfileMenuItem(kind: .ayuItem(command), action: .ayuMenu(command)))
    }
    var result: [ProfileMenuEntry] = [item(.history), item(.exportChat)]
    if !facts.isSecretChat {
        result.append(item(.floatChat))
        result.append(item(.floatProfile))
        result.append(item(.pipChat))
    }
    if facts.isUser && !facts.isBot && !facts.isSelf {
        result.append(item(.peekOnline))
    }
    for (index, title) in facts.pluginTitles.enumerated() {
        result.append(item(.plugin(index: index, title: title)))
    }
    return result
}

public func ayuProfileInsertMenuEntries(_ entries: [ProfileMenuEntry], facts: AyuProfileMenuFacts) -> [ProfileMenuEntry] {
    let extra = ayuProfileMenuEntries(facts)
    guard !extra.isEmpty else {
        return entries
    }
    if let separatorIndex = entries.firstIndex(of: .separator) {
        var result = entries
        result.insert(contentsOf: extra, at: separatorIndex)
        return result
    }
    if entries.isEmpty {
        return extra
    }
    return entries + [.separator] + extra
}
