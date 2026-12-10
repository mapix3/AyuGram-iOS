import Foundation
import TelegramCore
import AccountContext
import SGSimpleSettings

func ayuAutoReplyQuote(text: String, entities: [MessageTextEntity], context: AccountContext, chatLocation: ChatLocation) -> EngineMessageReplyQuote? {
    let settings = AyuGramSending.settings
    guard settings.autoQuote else {
        return nil
    }
    if settings.autoQuoteSkipComments, case let .replyThread(replyThreadMessage) = chatLocation, replyThreadMessage.isChannelPost {
        return nil
    }
    if text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
        return nil
    }
    var maximumLength = 1024
    if let data = context.currentAppConfiguration.with({ $0 }).data, let value = data["quote_length_max"] as? Double {
        maximumLength = max(1, Int(value))
    }
    let string = text as NSString
    var quoteText = text
    var quoteLength = string.length
    if quoteLength > maximumLength {
        let range = string.rangeOfComposedCharacterSequence(at: maximumLength - 1)
        quoteLength = range.location
        quoteText = string.substring(to: quoteLength)
    }
    if quoteText.isEmpty {
        return nil
    }
    let quoteEntities = messageTextEntitiesInRange(entities: entities, range: NSRange(location: 0, length: quoteLength), onlyQuoteable: true)
    return EngineMessageReplyQuote(text: quoteText, offset: nil, entities: quoteEntities, media: nil)
}
