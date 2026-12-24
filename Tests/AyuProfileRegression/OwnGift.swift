import Foundation

@main
enum AyuGramOwnGiftTests {
    static func main() {
        let me: Int64 = 100
        let friend: Int64 = 200
        precondition(ayuGramOpensAsOwnGift(ownerId: me, profileId: me, accountId: me))
        precondition(ayuGramOpensAsOwnGift(ownerId: me, profileId: nil, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: me, profileId: friend, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: friend, profileId: me, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: friend, profileId: friend, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: friend, profileId: nil, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: nil, profileId: me, accountId: me))
        precondition(!ayuGramOpensAsOwnGift(ownerId: nil, profileId: nil, accountId: me))
        print("own gift: 8 cases ok")
    }
}
