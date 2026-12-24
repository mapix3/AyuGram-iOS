import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

let testDomain = "Ayu.Consent.Test." + UUID().uuidString
let testDefaults = UserDefaults(suiteName: testDomain)!
enum AyuGramSettings { static let didChange = Notification.Name("AyuGram.Test") }
enum AyuGramPushRelay { static let baseURL = "https://example.invalid" }

typealias CFDictionary = [String: Any]
typealias CFTypeRef = Any
let kSecClass = "class", kSecClassGenericPassword = "generic", kSecAttrService = "service", kSecAttrAccount = "account"
let kSecAttrAccessible = "access", kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly = "local", kSecValueData = "data"
let kSecReturnData = "return", kSecMatchLimit = "limit", kSecMatchLimitOne = "one"
let errSecSuccess = 0, errSecItemNotFound = 1
var stored = [String: Data]()
var failWrites = false
func SecItemCopyMatching(_ query: CFDictionary, _ result: UnsafeMutablePointer<CFTypeRef?>?) -> Int {
    guard let value = stored[query[kSecAttrAccount] as! String] else { return errSecItemNotFound }
    result?.pointee = value
    return errSecSuccess
}
func SecItemUpdate(_ query: CFDictionary, _ attributes: CFDictionary) -> Int {
    let account = query[kSecAttrAccount] as! String
    guard stored[account] != nil else { return errSecItemNotFound }
    guard !failWrites else { return -1 }
    stored[account] = attributes[kSecValueData] as? Data
    return errSecSuccess
}
func SecItemAdd(_ query: CFDictionary, _ result: UnsafeMutablePointer<CFTypeRef?>?) -> Int {
    guard !failWrites else { return -1 }
    stored[query[kSecAttrAccount] as! String] = query[kSecValueData] as? Data
    return errSecSuccess
}
func SecItemDelete(_ query: CFDictionary) -> Int {
    guard !failWrites else { return -1 }
    stored[query[kSecAttrAccount] as! String] = nil
    return errSecSuccess
}

struct ViewController {}
enum Style { case alert, no, none, defaultAction, `default`, destructive, cancel }
struct TextAlertAction { let type: Style; let title: String; let action: () -> Void }
struct UIAlertAction { let title: String; let style: Style; var handler: ((UIAlertAction) -> Void)? = nil }
final class Field {
    var text: String?, placeholder: String?, isSecureTextEntry = false
    var autocorrectionType = Style.no, autocapitalizationType = Style.none, spellCheckingType = Style.no
    var smartDashesType = Style.no, smartQuotesType = Style.no
}
final class UIAlertController {
    var textFields: [Field]? = [Field()]
    var actions = [UIAlertAction]()
    init(title: String, message: String?, preferredStyle: Style) {}
    func addTextField(_ setup: (Field) -> Void) { setup(textFields![0]) }
    func addAction(_ action: UIAlertAction) { actions.append(action) }
    func tap(_ title: String, input: String = "") {
        textFields![0].text = input
        let action = actions.first { $0.title == title }!
        action.handler?(action)
    }
}
final class AccountContext {
    var sharedContext: AccountContext { self }
    var currentPresentationData: AccountContext { self }
    var mainWindow: AccountContext? { self }
    var strings: AccountContext { self }
    let baseLanguageCode = "en", Common_Cancel = "Cancel", Common_Save = "Save", Common_OK = "OK"
    var alert: UIAlertController!
    func with(_ body: (AccountContext) -> AccountContext) -> AccountContext { body(self) }
    func presentNative(_ controller: UIAlertController) { alert = controller }
}
func i18n(_ key: String, _ locale: String) -> String { key }
func textAlertController(context: AccountContext, title: String?, text: String, actions: [TextAlertAction]) -> ViewController { ViewController() }
func ayuGramOpenLink(context: AccountContext, url: String) {}
