import Foundation

private enum Fixture {
    static let addr1 = "EQABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAc3j"
    static let addr1u = "UQABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAZAm"
    static let addr2 = "EQACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAsoi"
    static let addr3 = "EQADAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA8id"
    static let addr4 = "EQAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBMWg"
    static let master = "Ef-rq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urqzps"
    static let comment = "te6cckEBAQEAEgAAIAAAAADQn9GA0LjQstC10YIjCOEy"
    static let longComment = "te6cckECBQEAAmkAAf4AAAAA0J7Rh9C10L3RjCDQtNC70LjQvdC90YvQuSDQutC+0LzQvNC10L3RgtCw0YDQuNC5LiDQntGH0LXQvdGMINC00LvQuNC90L3Ri9C5INC60L7QvNC80LXQvdGC0LDRgNC40LkuINCe0YfQtdC90Ywg0LTQu9C40L3QvdGLAQH+0Lkg0LrQvtC80LzQtdC90YLQsNGA0LjQuS4g0J7Rh9C10L3RjCDQtNC70LjQvdC90YvQuSDQutC+0LzQvNC10L3RgtCw0YDQuNC5LiDQntGH0LXQvdGMINC00LvQuNC90L3Ri9C5INC60L7QvNC80LXQvdGC0LDRgNC40LkuIAIB/tCe0YfQtdC90Ywg0LTQu9C40L3QvdGL0Lkg0LrQvtC80LzQtdC90YLQsNGA0LjQuS4g0J7Rh9C10L3RjCDQtNC70LjQvdC90YvQuSDQutC+0LzQvNC10L3RgtCw0YDQuNC5LiDQntGH0LXQvdGMINC00LvQuNC90L3Ri9C5INADAf660L7QvNC80LXQvdGC0LDRgNC40LkuINCe0YfQtdC90Ywg0LTQu9C40L3QvdGL0Lkg0LrQvtC80LzQtdC90YLQsNGA0LjQuS4g0J7Rh9C10L3RjCDQtNC70LjQvdC90YvQuSDQutC+0LzQvNC10L3RgtCw0YDQuNC5LiDQntGHBAC+0LXQvdGMINC00LvQuNC90L3Ri9C5INC60L7QvNC80LXQvdGC0LDRgNC40LkuINCe0YfQtdC90Ywg0LTQu9C40L3QvdGL0Lkg0LrQvtC80LzQtdC90YLQsNGA0LjQuS5Kn0ZE"
    static let jettonOut = "te6cckEBAgEAagABqA+KfqUAAAAAAAAABzvrwggABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAUAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBCAwEAIgAAAADQt9CwINC+0LHQtdC0DKFLHQ=="
    static let jettonOutInline = "te6cckEBAgEAOwABaw+KfqUAAAAAAAAABxA4AAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEQAAAAADe1wEAAOvVVB8="
    static let jettonIn = "te6cckEBAQEAPQAAdnNi0JwAAAAAAAAAANAY7pD/bDc+DuTj8K0oAAYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGJ7VP1Q=="
    static let jettonInEncrypted = "te6cckEBAgEAigABYnNi0JwAAAAAAAAAADTEtAgABgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgcBAKghZ9pLBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwct/7Aa"
    static let jettonInNoSender = "te6cckEBAQEAEgAAH3Ni0JwAAAAAAAAAADTEtAHTRTi+"
    static let nftOut = "te6cckEBAQEAUwAAoV/MPRQAAAAAAAAAAIAAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQFAABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQgKDfWGWA="
    static let nftIn = "te6cckEBAQEAMAAAWwUTjZEAAAAAAAAAAIAAYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGizSBWU"
    static let excess = "te6cckEBAQEADgAAGNUydtsAAAAAAAAAAPfBmNw="
    static let empty = "te6cckEBAQEAAgAAAEysuc0="
    static let indexed: [(String, String)] = [
        ("te6cckEBAQEAEgAAIAAAAADQn9GA0LjQstC10YIjCOEy", "te6ccoEBAQEAEgASACAAAAAA0J/RgNC40LLQtdGC"),
        ("te6cckEBAgEAagABqA+KfqUAAAAAAAAABzvrwggABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAUAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBCAwEAIgAAAADQt9CwINC+0LHQtdC0DKFLHQ==", "te6ccoEBAgEAagBXagGoD4p+pQAAAAAAAAAHO+vCCAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBQAAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEIDAQAiAAAAANC30LAg0L7QsdC10LQ="),
        ("te6cckEBAgEAOwABaw+KfqUAAAAAAAAABxA4AAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEQAAAAADe1wEAAOvVVB8=", "te6ccoEBAgEAOwA5OwFrD4p+pQAAAAAAAAAHEDgABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBARAAAAAAN7XAQAA"),
        ("te6cckEBAQEAPQAAdnNi0JwAAAAAAAAAANAY7pD/bDc+DuTj8K0oAAYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGJ7VP1Q==", "te6ccoEBAQEAPQA9AHZzYtCcAAAAAAAAAADQGO6Q/2w3Pg7k4/CtKAAGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBg=="),
        ("te6cckEBAgEAigABYnNi0JwAAAAAAAAAADTEtAgABgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgcBAKghZ9pLBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwct/7Aa", "te6ccoEBAgEAigA0igFic2LQnAAAAAAAAAAANMS0CAAGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBwEAqCFn2ksHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBw=="),
        ("te6cckEBAQEAEgAAH3Ni0JwAAAAAAAAAADTEtAHTRTi+", "te6ccoEBAQEAEgASAB9zYtCcAAAAAAAAAAA0xLQB"),
        ("te6cckEBAQEAUwAAoV/MPRQAAAAAAAAAAIAAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQFAABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQgKDfWGWA=", "te6ccoEBAQEAUwBTAKFfzD0UAAAAAAAAAACAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBQAAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEICg="),
        ("te6cckEBAQEAMAAAWwUTjZEAAAAAAAAAAIAAYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGizSBWU", "te6ccoEBAQEAMAAwAFsFE42RAAAAAAAAAACAAGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBo"),
        ("te6cckEBAQEADgAAGNUydtsAAAAAAAAAAPfBmNw=", "te6ccoEBAQEADgAOABjVMnbbAAAAAAAAAAA="),
        ("te6cckEBAQEAAgAAAEysuc0=", "te6ccoEBAQEAAgACAAA="),
    ]
}

@main
enum AyuGramChainHistoryTests {
    static var checks = 0

    static func check(_ condition: Bool, _ text: String) {
        self.checks += 1
        guard condition else {
            print("FAIL " + text)
            exit(1)
        }
    }

    static func hash(_ value: UInt8) -> String {
        return Data(repeating: value, count: 32).base64EncodedString()
    }

    static func raw(_ body: String) -> [String: Any] {
        return ["@type": "msg.dataRaw", "body": body, "init_state": ""]
    }

    static func text(_ value: String) -> [String: Any] {
        return ["@type": "msg.dataText", "text": Data(value.utf8).base64EncodedString()]
    }

    static func message(from: String, to: String, value: String, data: [String: Any]) -> [String: Any] {
        return ["source": from, "destination": to, "value": value, "fwd_fee": "0", "ihr_fee": "0", "created_lt": "1", "body_hash": "", "msg_data": data, "message": ""]
    }

    static func item(_ lt: Int, incoming: [String: Any]? = nil, outgoing: [[String: Any]] = []) -> [String: Any] {
        var result: [String: Any] = ["utime": 1_766_000_000 + lt, "data": "", "transaction_id": ["lt": "\(lt)", "hash": self.hash(UInt8(lt & 0xff))], "fee": "2500", "storage_fee": "0", "other_fee": "0", "out_msgs": outgoing]
        result["in_msg"] = incoming ?? self.message(from: "", to: Fixture.addr1, value: "0", data: self.raw(Fixture.empty))
        return result
    }

    static func page(_ items: [[String: Any]], limit: Int = 100, after: AyuGramChainCursor? = nil) -> AyuGramChainPage? {
        let data = try! JSONSerialization.data(withJSONObject: ["ok": true, "result": items])
        return AyuGramChainPage(data: data, limit: limit, after: after)
    }

    static func single(_ item: [String: Any]) -> AyuGramChainTransfer {
        let transfers = self.page([item])?.transfers ?? []
        self.check(transfers.count == 1, "one transfer expected, got \(transfers.count)")
        return transfers[0]
    }

    static func main() {
        self.addresses()
        self.cells()
        self.transfers()
        self.paging()
        self.names()
        self.amounts()
        print("ok, \(self.checks) checks")
    }

    static func addresses() {
        let one = AyuGramChainAddress(Fixture.addr1)
        self.check(one?.hash == Array(repeating: 1, count: 32) && one?.workchain == 0, "friendly address")
        self.check(one == AyuGramChainAddress(Fixture.addr1u), "both forms are the same address")
        self.check(one?.friendly() == Fixture.addr1 && one?.friendly(bounceable: false) == Fixture.addr1u, "address is written back")
        self.check(one == AyuGramChainAddress("0:" + String(repeating: "01", count: 32)), "raw address")
        let master = AyuGramChainAddress(Fixture.master)
        self.check(master?.workchain == -1 && master?.friendly() == Fixture.master, "masterchain address")
        self.check(AyuGramChainAddress(master!.raw) == master && master!.raw == "-1:" + String(repeating: "AB", count: 32), "raw form")
        self.check(AyuGramChainAddress(Fixture.master.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")) == master, "standard base64 form")
        for wrong in ["", "EQ", "0:12", "0:" + String(repeating: "zz", count: 32), String(Fixture.addr1.dropLast()) + "k", "durov.ton", "999:" + String(repeating: "01", count: 32)] {
            self.check(AyuGramChainAddress(wrong) == nil, "wrong address \(wrong)")
        }
        self.check(AyuGramChainToken.usdt != nil, "token master")
        self.check(AyuGramChainToken.usdt == AyuGramChainAddress("EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs"), "token master has the known address")
    }

    static func cells() {
        for (plain, indexed) in Fixture.indexed {
            let first = AyuGramCells(base64: plain)
            let second = AyuGramCells(base64: indexed)
            self.check(first != nil && first?.cells.map { $0.bytes } == second?.cells.map { $0.bytes } && first?.cells.map { $0.bitCount } == second?.cells.map { $0.bitCount } && first?.cells.map { $0.refs } == second?.cells.map { $0.refs }, "indexed form")
        }
        let bytes = Array(Data(base64Encoded: Fixture.jettonOut)!)
        for count in 0 ..< bytes.count {
            _ = AyuGramCells(base64: Data(bytes.prefix(count)).base64EncodedString())
        }
        for index in bytes.indices {
            for value in [UInt8(0), 0x7f, 0xff, bytes[index] ^ 0x01, bytes[index] ^ 0x80] {
                var changed = bytes
                changed[index] = value
                let body = Data(changed).base64EncodedString()
                _ = self.page([self.item(5, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr4, value: "1", data: self.raw(body))])])
                _ = self.page([self.item(5, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "1", data: self.raw(body)))])
            }
        }
        self.check(true, "damaged messages do not crash")
    }

    static func transfers() {
        let two = AyuGramChainAddress(Fixture.addr2)!
        let three = AyuGramChainAddress(Fixture.addr3)!
        let four = AyuGramChainAddress(Fixture.addr4)!

        var value = self.single(self.item(1, incoming: self.message(from: Fixture.addr2, to: Fixture.addr1, value: "1500000000", data: self.text("Привет"))))
        self.check(!value.outgoing && value.asset == .ton && value.amount == "1500000000" && value.peer == two && value.comment == .text("Привет") && value.fee == 0, "incoming coins")
        self.check(value.timestamp == 1_766_000_001 && value.logicalTime == "1" && value.hash == self.hash(1), "time and hash")

        value = self.single(self.item(2, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr3, value: "20", data: self.raw(Fixture.comment))]))
        self.check(value.outgoing && value.peer == three && value.comment == .text("Привет") && value.fee == 2500, "outgoing coins with a raw comment")

        value = self.single(self.item(3, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr3, value: "20", data: self.raw(Fixture.longComment))]))
        self.check(value.comment == .text(String(repeating: "Очень длинный комментарий. ", count: 12).trimmingCharacters(in: .whitespaces)), "a comment split between cells")

        value = self.single(self.item(4, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr4, value: "50000000", data: self.raw(Fixture.jettonOut))]))
        self.check(value.asset == .token(wallet: four) && value.amount == "12500000" && value.peer == two && value.comment == .text("за обед"), "outgoing token")
        value = self.single(self.item(4, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr4, value: "50000000", data: self.raw(Fixture.jettonOutInline))]))
        self.check(value.asset == .token(wallet: four) && value.amount == "3" && value.peer == two && value.comment == .text("ok"), "outgoing token with an inline comment")

        value = self.single(self.item(5, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "1", data: self.raw(Fixture.jettonIn))))
        self.check(value.asset == .token(wallet: four) && value.amount == "123456789012345678901234567890" && value.peer == three && value.comment == nil, "incoming token with a long amount")
        value = self.single(self.item(5, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "1", data: self.raw(Fixture.jettonInEncrypted))))
        self.check(value.comment == .encrypted, "encrypted token comment")
        value = self.single(self.item(5, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "1", data: self.raw(Fixture.jettonInNoSender))))
        self.check(value.peer == four && value.asset == .token(wallet: four), "token without a sender")

        value = self.single(self.item(6, outgoing: [self.message(from: Fixture.addr1, to: Fixture.addr4, value: "50000000", data: self.raw(Fixture.nftOut))]))
        self.check(value.outgoing && value.asset == .collectible(four) && value.peer == two, "collectible sent")
        value = self.single(self.item(6, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "1", data: self.raw(Fixture.nftIn))))
        self.check(!value.outgoing && value.asset == .collectible(four) && value.peer == three, "collectible received")

        self.check(self.page([self.item(7, incoming: self.message(from: Fixture.addr4, to: Fixture.addr1, value: "30000000", data: self.raw(Fixture.excess)))])?.transfers.isEmpty == true, "change after a token transfer is not a deposit")
        self.check(self.page([self.item(8)])?.transfers.isEmpty == true, "a call without messages is not a transfer")
        self.check(self.page([self.item(8, outgoing: [self.message(from: Fixture.addr1, to: "", value: "0", data: self.raw(Fixture.empty))])])?.transfers.isEmpty == true, "a log message is not a transfer")
        value = self.single(self.item(9, incoming: self.message(from: Fixture.addr2, to: Fixture.addr1, value: "5", data: ["@type": "msg.dataEncryptedText", "text": "AAAA"])))
        self.check(value.comment == .encrypted, "encrypted comment")
        value = self.single(self.item(9, incoming: self.message(from: Fixture.addr2, to: Fixture.addr1, value: "5", data: self.text("\u{202e}abc\u{0}\u{200b}\n"))))
        self.check(value.comment == .text("abc"), "hidden characters are removed from a comment")

        let many = self.page([self.item(10, outgoing: [
            self.message(from: Fixture.addr1, to: Fixture.addr2, value: "1", data: self.text("a")),
            self.message(from: Fixture.addr1, to: Fixture.addr3, value: "2", data: self.text("b"))
        ])])?.transfers ?? []
        self.check(many.count == 2 && Set(many.map { $0.id }).count == 2 && many[0].fee == 2500 && many[1].fee == 0, "several messages in one transaction")
        self.check(AyuGramChainPage(data: Data("{\"ok\":false,\"error\":\"x\"}".utf8), limit: 1, after: nil) == nil && AyuGramChainPage(data: Data("<html>".utf8), limit: 1, after: nil) == nil, "an error is not a page")
    }

    static func paging() {
        func coins(_ lt: Int) -> [String: Any] {
            return self.item(lt, incoming: self.message(from: Fixture.addr2, to: Fixture.addr1, value: "\(lt)", data: self.text("")))
        }
        let first = self.page([coins(9), coins(8), coins(7)], limit: 3)!
        self.check(first.transfers.map { $0.amount } == ["9", "8", "7"] && first.next == AyuGramChainCursor(logicalTime: "7", hash: self.hash(7)), "first page")
        self.check(first.next?.hexHash == String(repeating: "07", count: 32), "hash is sent as hex")
        let second = self.page([coins(7), coins(6), coins(5), coins(4)], limit: 4, after: first.next)!
        self.check(second.transfers.map { $0.amount } == ["6", "5", "4"] && second.next?.logicalTime == "4", "the repeated transaction is dropped")
        let last = self.page([coins(4), coins(3)], limit: 4, after: second.next)!
        self.check(last.transfers.map { $0.amount } == ["3"] && last.next == nil, "last page")
        self.check(self.page([coins(4)], limit: 4, after: second.next)?.next == nil, "nothing left")
        self.check(self.page([], limit: 4)?.transfers.isEmpty == true, "empty wallet")
    }

    static func names() {
        let one = AyuGramChainAddress(Fixture.addr1)!
        let two = AyuGramChainAddress(Fixture.addr2)!
        let three = AyuGramChainAddress(Fixture.addr3)!
        let four = AyuGramChainAddress(Fixture.addr4)!
        let usdt = AyuGramChainToken.usdt!
        func info(_ symbol: String, _ decimals: Any, valid: Bool = true) -> [String: Any] {
            return ["is_indexed": true, "token_info": [["type": "jetton_masters", "valid": valid, "name": symbol, "symbol": symbol, "extra": ["decimals": decimals]] as [String: Any]]]
        }
        func wallet(_ address: AyuGramChainAddress, _ owner: AyuGramChainAddress, _ jetton: AyuGramChainAddress) -> [String: Any] {
            return ["address": address.raw, "owner": owner.raw, "jetton": jetton.raw, "balance": "0"]
        }
        let data = try! JSONSerialization.data(withJSONObject: [
            "jetton_wallets": [wallet(two, one, usdt), wallet(three, one, four), wallet(four, two, usdt)],
            "metadata": [usdt.raw: info("USD₮", "6"), four.raw: info("PUNK", 9)]
        ] as [String: Any])
        let tokens = AyuGramChainToken.wallets(data: data, owner: one)
        self.check(tokens?[two]?.isUsdt == true, "real token is known by its master")
        self.check(tokens?[three]?.symbol == "PUNK" && tokens?[three]?.decimals == 9 && tokens?[three]?.isUsdt == false, "other token")
        self.check(tokens?[three]?.amount("1234567890") == "1.2345", "token amount")
        self.check(tokens?[four] == nil, "a wallet of another owner is not trusted")
        self.check(AyuGramChainToken.wallets(data: Data("{\"ok\":true}".utf8), owner: one) == nil, "wrong answer")
        for symbol in ["USDT", "USD₮", "usdt", "U S D T", "UЅDТ", "USDT.e", "real USDT", "TON", "ТОN", "T0N", "GRAM", "Gram", "Stars", "🔥", "ＵＳＤＴ", "TΟN", "GRΑM", "TØN", "TΘN", "USꓓT", "USÐT", "1000 USD", "$TON", "5TON"] {
            self.check(AyuGramChainToken.imitates(symbol), "\(symbol) looks like a known coin")
        }
        for symbol in ["PUNK", "NOT", "DOGS", "STON", "HMSTR", "tsTON", "USDC", "БОНУС"] {
            self.check(!AyuGramChainToken.imitates(symbol), "\(symbol) is an ordinary token")
        }
        let items = try! JSONSerialization.data(withJSONObject: [
            "nft_items": [["address": two.raw, "content": ["uri": "https://example.invalid"]] as [String: Any], ["address": three.raw]],
            "metadata": [two.raw: ["is_indexed": true, "token_info": [["type": "nft_items", "valid": true, "name": "Plush Pepe #1\n"] as [String: Any]]] as [String: Any]]
        ] as [String: Any])
        self.check(ayuGramChainCollectibles(data: items) == [two: "Plush Pepe #1"], "collectible name")
    }

    static func amounts() {
        let values: [(String, Int, String)] = [
            ("0", 9, "0"), ("1", 9, "0.000000001"), ("1500000000", 9, "1.5"), ("1234567891", 9, "1.2345"), ("12", 0, "12"),
            ("5000000", 6, "5"), ("123456789012345678901234567890", 18, "123456789012.3456"), ("99", 2, "0.99"), ("100000", 6, "0.1")
        ]
        for (value, decimals, text) in values {
            self.check(ayuGramChainAmount(value, decimals: decimals) == text, "\(value) with \(decimals) digits is \(ayuGramChainAmount(value, decimals: decimals)), not \(text)")
        }
    }
}
