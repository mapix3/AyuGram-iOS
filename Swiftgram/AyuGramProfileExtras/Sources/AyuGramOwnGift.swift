import Foundation

public func ayuGramOpensAsOwnGift(ownerId: Int64?, profileId: Int64?, accountId: Int64) -> Bool {
    guard let ownerId, ownerId == accountId else {
        return false
    }
    guard let profileId else {
        return true
    }
    return profileId == accountId
}
