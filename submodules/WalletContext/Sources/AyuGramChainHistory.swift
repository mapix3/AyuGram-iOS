import Foundation

struct AyuGramChainAddress: Hashable {
    let workchain: Int8
    let hash: [UInt8]

    init(workchain: Int8, hash: [UInt8]) {
        self.workchain = workchain
        self.hash = hash
    }

    init?(_ value: String) {
        let value = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if let separator = value.firstIndex(of: ":") {
            let digits = Array(value[value.index(after: separator)...].utf8)
            guard let workchain = Int8(value[..<separator]), digits.count == 64 else {
                return nil
            }
            var hash: [UInt8] = []
            hash.reserveCapacity(32)
            for index in stride(from: 0, to: 64, by: 2) {
                guard let high = ayuGramHexDigit(digits[index]), let low = ayuGramHexDigit(digits[index + 1]) else {
                    return nil
                }
                hash.append(high << 4 | low)
            }
            self.init(workchain: workchain, hash: hash)
            return
        }
        let standard = value.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        guard standard.utf8.count == 48, let data = Data(base64Encoded: standard), data.count == 36 else {
            return nil
        }
        let bytes = Array(data)
        guard bytes[0] & 0x3f == 0x11, ayuGramChecksum(bytes[0 ..< 34]) == UInt16(bytes[34]) << 8 | UInt16(bytes[35]) else {
            return nil
        }
        self.init(workchain: Int8(bitPattern: bytes[1]), hash: Array(bytes[2 ..< 34]))
    }

    func friendly(bounceable: Bool = true) -> String {
        var bytes: [UInt8] = [bounceable ? 0x11 : 0x51, UInt8(bitPattern: self.workchain)]
        bytes.append(contentsOf: self.hash)
        let checksum = ayuGramChecksum(bytes[...])
        bytes.append(UInt8(checksum >> 8))
        bytes.append(UInt8(checksum & 0xff))
        return Data(bytes).base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
    }

    var raw: String {
        return "\(self.workchain):" + self.hash.map { String(format: "%02X", $0) }.joined()
    }
}

private func ayuGramHexDigit(_ byte: UInt8) -> UInt8? {
    switch byte {
    case 0x30 ... 0x39:
        return byte - 0x30
    case 0x41 ... 0x46:
        return byte - 0x41 + 10
    case 0x61 ... 0x66:
        return byte - 0x61 + 10
    default:
        return nil
    }
}

private func ayuGramChecksum(_ bytes: ArraySlice<UInt8>) -> UInt16 {
    var result: UInt16 = 0
    for byte in bytes {
        result ^= UInt16(byte) << 8
        for _ in 0 ..< 8 {
            result = result & 0x8000 != 0 ? (result << 1) ^ 0x1021 : result << 1
        }
    }
    return result
}

struct AyuGramCell {
    let bytes: [UInt8]
    let bitCount: Int
    let refs: [Int]
}

struct AyuGramCells {
    let cells: [AyuGramCell]
    let root: Int

    init?(base64: String) {
        guard base64.utf8.count <= 262144, let data = Data(base64Encoded: base64) else {
            return nil
        }
        let bytes = Array(data)
        var offset = 0
        func number(_ count: Int) -> Int? {
            guard (1 ... 6).contains(count), offset + count <= bytes.count else {
                return nil
            }
            var value = 0
            for _ in 0 ..< count {
                value = value << 8 | Int(bytes[offset])
                offset += 1
            }
            return value
        }
        guard number(4) == 0xb5ee9c72, let flags = number(1), let offsetSize = number(1) else {
            return nil
        }
        let size = flags & 7
        guard (1 ... 4).contains(size), let count = number(size), let roots = number(size), number(size) != nil, number(offsetSize) != nil, count > 0, count <= 4096, roots > 0, let root = number(size), root < count else {
            return nil
        }
        offset += (roots - 1) * size
        if flags & 0x80 != 0 {
            offset += count * offsetSize
        }
        var cells: [AyuGramCell] = []
        cells.reserveCapacity(count)
        for index in 0 ..< count {
            guard let descriptor = number(1), let length = number(1), descriptor & 0x18 == 0 else {
                return nil
            }
            let refCount = descriptor & 7
            let byteCount = (length + 1) / 2
            guard refCount <= 4, offset + byteCount <= bytes.count else {
                return nil
            }
            let content = Array(bytes[offset ..< offset + byteCount])
            offset += byteCount
            var bitCount = byteCount * 8
            if length & 1 != 0 {
                guard let last = content.last, last != 0 else {
                    return nil
                }
                bitCount -= last.trailingZeroBitCount + 1
            }
            var refs: [Int] = []
            for _ in 0 ..< refCount {
                guard let ref = number(size), ref > index, ref < count else {
                    return nil
                }
                refs.append(ref)
            }
            cells.append(AyuGramCell(bytes: content, bitCount: bitCount, refs: refs))
        }
        self.cells = cells
        self.root = root
    }
}

struct AyuGramSlice {
    private let source: AyuGramCells
    private let cell: AyuGramCell
    private var bit = 0
    private var ref = 0

    init(_ source: AyuGramCells, at index: Int? = nil) {
        self.source = source
        self.cell = source.cells[index ?? source.root]
    }

    mutating func uint(_ count: Int) -> UInt64? {
        guard count >= 0, count <= 64, self.bit + count <= self.cell.bitCount else {
            return nil
        }
        var value: UInt64 = 0
        for _ in 0 ..< count {
            value = value << 1 | UInt64((self.cell.bytes[self.bit / 8] >> UInt8(7 - self.bit % 8)) & 1)
            self.bit += 1
        }
        return value
    }

    mutating func bytes(_ count: Int) -> [UInt8]? {
        guard count >= 0, self.bit + count * 8 <= self.cell.bitCount else {
            return nil
        }
        var result: [UInt8] = []
        result.reserveCapacity(count)
        for _ in 0 ..< count {
            guard let byte = self.uint(8) else {
                return nil
            }
            result.append(UInt8(byte))
        }
        return result
    }

    mutating func next() -> AyuGramSlice? {
        guard self.ref < self.cell.refs.count else {
            return nil
        }
        defer {
            self.ref += 1
        }
        return AyuGramSlice(self.source, at: self.cell.refs[self.ref])
    }

    mutating func coins() -> String? {
        guard let length = self.uint(4), let bytes = self.bytes(Int(length)) else {
            return nil
        }
        return ayuGramDecimal(bytes)
    }

    mutating func address() -> (valid: Bool, value: AyuGramChainAddress?) {
        guard let tag = self.uint(2) else {
            return (false, nil)
        }
        if tag == 0 {
            return (true, nil)
        }
        guard tag == 2, self.uint(1) == 0, let workchain = self.uint(8), let hash = self.bytes(32) else {
            return (false, nil)
        }
        return (true, AyuGramChainAddress(workchain: Int8(truncatingIfNeeded: workchain), hash: hash))
    }

    mutating func comment() -> AyuGramChainComment? {
        guard let code = self.uint(32) else {
            return nil
        }
        if code == AyuGramChainCode.encryptedComment {
            return .encrypted
        }
        guard code == 0 else {
            return nil
        }
        var content: [UInt8] = []
        var slice = self
        var depth = 0
        while true {
            guard let part = slice.bytes((slice.cell.bitCount - slice.bit) / 8) else {
                break
            }
            content.append(contentsOf: part)
            depth += 1
            guard depth < 32, content.count < 4096, let following = slice.next() else {
                break
            }
            slice = following
        }
        return ayuGramChainText(content).map { .text($0) }
    }

    mutating func payload() -> AyuGramChainComment? {
        guard let isReference = self.uint(1) else {
            return nil
        }
        if isReference == 1 {
            var body = self.next()
            return body?.comment()
        }
        return self.comment()
    }
}

private func ayuGramDecimal(_ bytes: [UInt8]) -> String {
    var digits: [UInt8] = [0]
    for byte in bytes {
        var carry = Int(byte)
        for index in digits.indices {
            let value = Int(digits[index]) * 256 + carry
            digits[index] = UInt8(value % 10)
            carry = value / 10
        }
        while carry > 0 {
            digits.append(UInt8(carry % 10))
            carry /= 10
        }
    }
    return String(decoding: digits.reversed().map { $0 + 0x30 }, as: UTF8.self)
}

private func ayuGramChainText(_ bytes: [UInt8]) -> String? {
    return ayuGramCleanChainText(String(decoding: bytes, as: UTF8.self), limit: 1000)
}

func ayuGramCleanChainText(_ value: String, limit: Int) -> String? {
    let scalars = value.unicodeScalars.filter { scalar in
        switch scalar.properties.generalCategory {
        case .control:
            return scalar == "\n"
        case .format:
            return scalar.value == 0x200d
        case .surrogate, .privateUse, .unassigned:
            return false
        default:
            return true
        }
    }
    let text = String(String.UnicodeScalarView(scalars)).trimmingCharacters(in: .whitespacesAndNewlines)
    return text.isEmpty ? nil : String(text.prefix(limit))
}

enum AyuGramChainComment: Equatable {
    case text(String)
    case encrypted
}

enum AyuGramChainCode {
    static let tokenTransfer: UInt64 = 0x0f8a7ea5
    static let tokenReceived: UInt64 = 0x7362d09c
    static let collectibleTransfer: UInt64 = 0x5fcc3d14
    static let collectibleReceived: UInt64 = 0x05138d91
    static let excess: UInt64 = 0xd53276db
    static let walletRequest: UInt64 = 0x73696e74
    static let bounced: UInt64 = 0xffffffff
    static let encryptedComment: UInt64 = 0x2167da4b
}

struct AyuGramChainTransfer: Equatable {
    enum Asset: Equatable {
        case ton
        case token(wallet: AyuGramChainAddress)
        case collectible(AyuGramChainAddress)
    }

    let id: String
    let hash: String
    let logicalTime: String
    let timestamp: Int32
    let outgoing: Bool
    let asset: Asset
    let amount: String
    let fee: Int64
    let peer: AyuGramChainAddress
    let comment: AyuGramChainComment?
}

struct AyuGramChainCursor: Equatable {
    let logicalTime: String
    let hash: String

    var hexHash: String? {
        guard let data = Data(base64Encoded: self.hash), data.count == 32 else {
            return nil
        }
        return data.map { String(format: "%02x", $0) }.joined()
    }
}

struct AyuGramChainPage: Equatable {
    let transfers: [AyuGramChainTransfer]
    let next: AyuGramChainCursor?

    init?(data: Data, limit: Int, after cursor: AyuGramChainCursor?) {
        guard let root = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], root["ok"] as? Bool == true, let items = root["result"] as? [[String: Any]] else {
            return nil
        }
        var transfers: [AyuGramChainTransfer] = []
        var last: AyuGramChainCursor?
        for item in items {
            guard let position = ayuGramChainCursor(item) else {
                return nil
            }
            if position.logicalTime == cursor?.logicalTime {
                continue
            }
            last = position
            transfers.append(contentsOf: ayuGramChainTransfers(item, position: position))
        }
        self.transfers = transfers
        self.next = items.count >= limit ? last : nil
    }
}

private func ayuGramChainNumber(_ value: Any?) -> String? {
    if let value = value as? String, !value.isEmpty, value.utf8.count <= 40, value.utf8.allSatisfy({ (0x30 ... 0x39).contains($0) }) {
        return value
    }
    if let value = value as? NSNumber, value.int64Value >= 0 {
        return String(value.int64Value)
    }
    return nil
}

private func ayuGramChainCursor(_ item: [String: Any]) -> AyuGramChainCursor? {
    guard let identifier = item["transaction_id"] as? [String: Any], let logicalTime = ayuGramChainNumber(identifier["lt"]), let hash = identifier["hash"] as? String else {
        return nil
    }
    return AyuGramChainCursor(logicalTime: logicalTime, hash: hash)
}

private struct AyuGramChainMessage {
    let body: AyuGramSlice?
    let value: String
    let comment: AyuGramChainComment?

    init(_ message: [String: Any]) {
        self.value = ayuGramChainNumber(message["value"]) ?? "0"
        let content = message["msg_data"] as? [String: Any]
        let body = (content?["body"] as? String).flatMap { AyuGramCells(base64: $0) }.map { AyuGramSlice($0) }
        var comment: AyuGramChainComment?
        switch content?["@type"] as? String {
        case "msg.dataText", "msg.dataDecryptedText":
            let encoded = content?["text"] as? String ?? ""
            comment = Data(base64Encoded: encoded).flatMap { ayuGramChainText(Array($0)) }.map { .text($0) }
        case "msg.dataEncryptedText":
            comment = .encrypted
        default:
            var slice = body
            comment = slice?.comment()
        }
        self.comment = comment
        self.body = body
    }
}

private func ayuGramChainTransfers(_ item: [String: Any], position: AyuGramChainCursor) -> [AyuGramChainTransfer] {
    let timestamp = Int32(truncatingIfNeeded: (item["utime"] as? NSNumber)?.int64Value ?? 0)
    var fee = ayuGramChainNumber(item["fee"]).flatMap { Int64($0) } ?? 0
    var result: [AyuGramChainTransfer] = []

    func append(_ suffix: String, outgoing: Bool, asset: AyuGramChainTransfer.Asset, amount: String, peer: AyuGramChainAddress, comment: AyuGramChainComment?) {
        result.append(AyuGramChainTransfer(
            id: "\(position.logicalTime):\(position.hash):\(suffix)",
            hash: position.hash,
            logicalTime: position.logicalTime,
            timestamp: timestamp,
            outgoing: outgoing,
            asset: asset,
            amount: amount,
            fee: outgoing ? fee : 0,
            peer: peer,
            comment: comment
        ))
        if outgoing {
            fee = 0
        }
    }

    for (index, value) in (item["out_msgs"] as? [[String: Any]] ?? []).enumerated() {
        guard let destination = (value["destination"] as? String).flatMap({ AyuGramChainAddress($0) }) else {
            continue
        }
        let message = AyuGramChainMessage(value)
        var body = message.body
        switch body?.uint(32) {
        case AyuGramChainCode.tokenTransfer:
            if body?.uint(64) != nil, let amount = body?.coins(), let peer = body?.address().value {
                var comment: AyuGramChainComment?
                if body?.address().valid == true, let custom = body?.uint(1), custom == 0 || body?.next() != nil, body?.coins() != nil {
                    comment = body?.payload()
                }
                append("out\(index)", outgoing: true, asset: .token(wallet: destination), amount: amount, peer: peer, comment: comment)
                continue
            }
        case AyuGramChainCode.collectibleTransfer:
            if body?.uint(64) != nil, let peer = body?.address().value {
                append("out\(index)", outgoing: true, asset: .collectible(destination), amount: "1", peer: peer, comment: nil)
                continue
            }
        default:
            break
        }
        append("out\(index)", outgoing: true, asset: .ton, amount: message.value, peer: destination, comment: message.comment)
    }

    if let value = item["in_msg"] as? [String: Any], let source = (value["source"] as? String).flatMap({ AyuGramChainAddress($0) }) {
        let message = AyuGramChainMessage(value)
        var body = message.body
        switch body?.uint(32) {
        case AyuGramChainCode.tokenReceived:
            if body?.uint(64) != nil, let amount = body?.coins(), let sender = body?.address(), sender.valid {
                append("in", outgoing: false, asset: .token(wallet: source), amount: amount, peer: sender.value ?? source, comment: body?.payload())
                return result
            }
        case AyuGramChainCode.collectibleReceived:
            if body?.uint(64) != nil, let sender = body?.address(), sender.valid {
                append("in", outgoing: false, asset: .collectible(source), amount: "1", peer: sender.value ?? source, comment: nil)
                return result
            }
        case AyuGramChainCode.excess, AyuGramChainCode.walletRequest:
            return result
        default:
            break
        }
        if message.value != "0" {
            append("in", outgoing: false, asset: .ton, amount: message.value, peer: source, comment: message.comment)
        }
    }
    return result
}

struct AyuGramChainToken: Equatable {
    static let usdt = AyuGramChainAddress("0:B113A994B5024A16719F69139328EB759596C38A25F59028B146FECDC3621DFE")

    let master: AyuGramChainAddress
    let symbol: String?
    let decimals: Int?

    var isUsdt: Bool {
        return self.master == AyuGramChainToken.usdt
    }

    static func wallets(data: Data, owner: AyuGramChainAddress) -> [AyuGramChainAddress: AyuGramChainToken]? {
        guard let root = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], let items = root["jetton_wallets"] as? [[String: Any]] else {
            return nil
        }
        let metadata = root["metadata"] as? [String: Any] ?? [:]
        var result: [AyuGramChainAddress: AyuGramChainToken] = [:]
        for item in items {
            guard let wallet = (item["address"] as? String).flatMap({ AyuGramChainAddress($0) }),
                  let itemOwner = (item["owner"] as? String).flatMap({ AyuGramChainAddress($0) }), itemOwner == owner,
                  let jetton = item["jetton"] as? String, let master = AyuGramChainAddress(jetton) else {
                continue
            }
            let info = ayuGramChainInfo(metadata[jetton], type: "jetton_masters")
            let extra = info?["extra"] as? [String: Any]
            let decimals = (extra?["decimals"] as? String).flatMap { Int($0) } ?? (extra?["decimals"] as? NSNumber)?.intValue
            let symbol = (info?["symbol"] as? String).flatMap { ayuGramCleanChainText($0.replacingOccurrences(of: "\n", with: " "), limit: 16) }
            result[wallet] = AyuGramChainToken(master: master, symbol: symbol.flatMap { AyuGramChainToken.imitates($0) ? nil : $0 }, decimals: decimals.flatMap { (0 ... 30).contains($0) ? $0 : nil })
        }
        return result
    }

    static func imitates(_ symbol: String) -> Bool {
        let similar: [Character: Character] = ["₮": "T", "Т": "T", "Τ": "T", "О": "O", "Ο": "O", "0": "O", "Н": "N", "Ν": "N", "Ѕ": "S", "$": "S", "5": "S", "М": "M", "Μ": "M", "А": "A", "Α": "A", "Г": "G", "Р": "P"]
        let folded = symbol.precomposedStringWithCompatibilityMapping.folding(options: [.diacriticInsensitive, .widthInsensitive], locale: nil).uppercased()
        if folded.contains(where: { $0.isLetter && $0.isASCII }) && folded.contains(where: { $0.isLetter && !$0.isASCII }) {
            return true
        }
        let letters = String(folded.map { similar[$0] ?? $0 }.filter { $0.isASCII && $0.isLetter })
        let plain = String(folded.filter { $0.isLetter }.map { similar[$0] ?? $0 })
        return letters.isEmpty || letters.contains("USDT") || letters.contains("TETHER") || ["USD", "TON", "GRAM", "GRAMS", "TONCOIN", "STARS"].contains(where: { $0 == letters || $0 == plain })
    }

    func amount(_ value: String) -> String? {
        guard let decimals = self.decimals else {
            return nil
        }
        return ayuGramChainAmount(value, decimals: decimals)
    }
}

private func ayuGramChainInfo(_ value: Any?, type: String) -> [String: Any]? {
    let items = (value as? [String: Any])?["token_info"] as? [[String: Any]] ?? []
    return items.first(where: { $0["type"] as? String == type && $0["valid"] as? Bool != false })
}

func ayuGramChainCollectibles(data: Data) -> [AyuGramChainAddress: String]? {
    guard let root = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], let items = root["nft_items"] as? [[String: Any]] else {
        return nil
    }
    let metadata = root["metadata"] as? [String: Any] ?? [:]
    var result: [AyuGramChainAddress: String] = [:]
    for item in items {
        guard let key = item["address"] as? String, let address = AyuGramChainAddress(key), let name = ayuGramChainInfo(metadata[key], type: "nft_items")?["name"] as? String, let text = ayuGramCleanChainText(name.replacingOccurrences(of: "\n", with: " "), limit: 64) else {
            continue
        }
        result[address] = text
    }
    return result
}

func ayuGramChainAmount(_ value: String, decimals: Int, limit: Int = 4) -> String {
    let digits = String(repeating: "0", count: max(0, decimals + 1 - value.count)) + value
    let whole = String(digits.dropLast(decimals))
    var fraction = String(digits.suffix(decimals))
    if whole != "0" || fraction.prefix(limit).contains(where: { $0 != "0" }) {
        fraction = String(fraction.prefix(limit))
    }
    while fraction.hasSuffix("0") {
        fraction.removeLast()
    }
    return fraction.isEmpty ? whole : whole + "." + fraction
}
