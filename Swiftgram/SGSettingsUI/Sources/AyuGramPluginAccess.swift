import Foundation

final class AyuGramPluginMethods {
    enum Danger: String {
        case session
        case security
        case login
        case payment
        case deletion
    }

    enum Level: Equatable {
        case allowed
        case confirm(Danger, repeated: Bool)
        case blocked
    }

    private struct Method {
        let name: String
        let paid: UInt32
        let everyone: UInt32
    }

    private static let sessions: Set<String> = ["auth.logOut", "auth.resetAuthorizations", "account.resetAuthorization", "account.resetWebAuthorization", "account.resetWebAuthorizations"]

    private static let security: Set<String> = [
        "account.updatePasswordSettings", "account.resetPassword", "account.declinePasswordReset", "account.confirmPasswordEmail", "account.cancelPasswordEmail",
        "account.changePhone", "account.sendChangePhoneCode", "account.confirmPhone", "account.sendConfirmPhoneCode", "account.verifyPhone", "account.sendVerifyPhoneCode",
        "account.verifyEmail", "account.sendVerifyEmailCode", "account.setAccountTTL", "account.setAuthorizationTTL", "account.getTmpPassword", "account.getPasswordSettings",
        "account.getSecureValue", "account.getAllSecureValues", "account.saveSecureValue", "account.deleteSecureValue", "account.initTakeoutSession",
        "account.initPasskeyRegistration", "account.registerPasskey", "account.deletePasskey", "messages.editChatCreator"
    ]

    private static let logins: Set<String> = [
        "auth.acceptLoginToken", "messages.acceptUrlAuth", "account.acceptAuthorization", "account.changeAuthorizationSettings", "account.confirmBotConnection", "account.updateConnectedBot",
        "account.registerDevice", "account.unregisterDevice", "bots.exportBotToken", "bots.createBot", "bots.editAccessSettings"
    ]

    private static let miniApps: Set<String> = ["messages.requestWebView", "messages.requestAppWebView", "messages.requestMainWebView", "messages.requestSimpleWebView", "messages.requestChatJoinWebView"]

    private static let deletions: Set<String> = ["channels.deleteChannel", "messages.deleteChat", "messages.deleteSavedHistory", "contacts.resetSaved"]

    private static let harmlessPayments: Set<String> = [
        "createStarGiftCollection", "updateStarGiftCollection", "deleteStarGiftCollection", "reorderStarGiftCollections", "saveStarGift", "displayStarGift", "toggleStarGiftsPinnedToTop",
        "toggleChatStarGiftNotifications", "exportInvoice", "connectStarRefBot", "editConnectedStarRefBot", "validateRequestedInfo", "canPurchaseStore"
    ]

    private static let guardedReads: Set<String> = ["getStarsRevenueWithdrawalUrl", "getStarGiftWithdrawalUrl", "getStarsRevenueAdsAccountUrl"]

    private let methods: [UInt32: Method]

    init(schema: String) {
        var methods: [UInt32: Method] = [:]
        var isFunction = false
        for line in schema.split(whereSeparator: { $0.isNewline }) {
            if line.hasPrefix("---") {
                isFunction = line.hasPrefix("---functions")
                continue
            }
            guard isFunction, let hash = line.firstIndex(of: "#"), let id = UInt32(line[line.index(after: hash)...].prefix(while: { $0.isHexDigit }), radix: 16) else {
                continue
            }
            var paid: UInt32 = 0
            var everyone: UInt32 = 0
            for (index, field) in line.split(separator: " ").enumerated() {
                if index == 1, field != "flags:#" {
                    break
                }
                let parts = field.split(separator: ":", maxSplits: 1)
                guard parts.count == 2, parts[1].hasPrefix("flags."), let bit = UInt32(parts[1].dropFirst(6).prefix(while: { $0.isNumber })), bit < 32 else {
                    continue
                }
                switch parts[0] {
                case "allow_paid_stars":
                    paid |= 1 << bit
                case "revoke", "for_everyone":
                    everyone |= 1 << bit
                default:
                    break
                }
            }
            methods[id] = Method(name: String(line[..<hash]), paid: paid, everyone: everyone)
        }
        self.methods = methods
    }

    private static func word(_ data: Data, _ index: Int) -> UInt32? {
        guard data.count >= index * 4 + 4 else {
            return nil
        }
        let start = data.startIndex + index * 4
        return UInt32(data[start]) | UInt32(data[start + 1]) << 8 | UInt32(data[start + 2]) << 16 | UInt32(data[start + 3]) << 24
    }

    static func isPrivate(_ name: String) -> Bool {
        return ["auth.", "wallet.", "toncenter.", "smsjobs."].contains(where: { name.hasPrefix($0) }) || AyuGramPluginMethods.security.contains(name) || AyuGramPluginMethods.logins.contains(name)
    }

    func permits(_ replacement: Data, insteadOf original: Data) -> Bool {
        guard let before = self.describe(original), let after = self.describe(replacement) else {
            return false
        }
        return before.name == after.name && before.level == .allowed && after.level == .allowed
    }

    func describe(_ data: Data) -> (name: String, level: Level)? {
        guard let id = AyuGramPluginMethods.word(data, 0), let method = self.methods[id] else {
            return nil
        }
        return (method.name, self.level(method, AyuGramPluginMethods.word(data, 1) ?? 0))
    }

    private func level(_ method: Method, _ flags: UInt32) -> Level {
        let name = method.name
        let parts = name.split(separator: ".", maxSplits: 1)
        guard parts.count == 2 else {
            return .blocked
        }
        if AyuGramPluginMethods.sessions.contains(name) {
            return .confirm(.session, repeated: false)
        }
        if AyuGramPluginMethods.security.contains(name) {
            return .confirm(.security, repeated: false)
        }
        if AyuGramPluginMethods.logins.contains(name) {
            return .confirm(.login, repeated: false)
        }
        if AyuGramPluginMethods.miniApps.contains(name) {
            return .confirm(.login, repeated: true)
        }
        if AyuGramPluginMethods.deletions.contains(name) || (name.hasSuffix(".deleteHistory") && flags & method.everyone != 0) {
            return .confirm(.deletion, repeated: false)
        }
        if flags & method.paid != 0 || name == "messages.sendPaidReaction" {
            return .confirm(.payment, repeated: false)
        }
        switch parts[0] {
        case "auth", "wallet", "toncenter", "smsjobs":
            return .blocked
        case "account":
            return name == "account.deleteAccount" ? .blocked : .allowed
        case "payments":
            let action = String(parts[1])
            if AyuGramPluginMethods.harmlessPayments.contains(action) || ((action.hasPrefix("get") || action.hasPrefix("check")) && !AyuGramPluginMethods.guardedReads.contains(action)) {
                return .allowed
            }
            return .confirm(.payment, repeated: false)
        default:
            return .allowed
        }
    }
}
