import Foundation
import SwiftSignalKit
import TelegramCore

private enum AyuGramChainError: Error {
    case failed
    case busy
}

private enum AyuGramChainNode {
    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 20.0
        configuration.httpCookieStorage = nil
        configuration.urlCache = nil
        return URLSession(configuration: configuration)
    }()
    private static var nextSlot: Double = 0.0
    private static var refusedUntil: [String: Double] = [:]

    static func load<T>(engine: TelegramEngine, path: String, query: [URLQueryItem], parse: @escaping (Data) -> T?) -> Signal<(value: T, isPublic: Bool), AyuGramChainError> {
        assert(Queue.mainQueue().isCurrent())
        var components = URLComponents()
        components.scheme = "https"
        components.host = AyuGramWalletHistory.publicNodeName
        components.path = path
        components.queryItems = query
        components.percentEncodedQuery = components.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
        guard let url = components.url else {
            return .fail(.failed)
        }
        let direct = deferred { () -> Signal<T, AyuGramChainError> in
            return self.direct(url: url, parse: parse, attempts: 3)
        }
        |> map { value -> (value: T, isPublic: Bool) in
            return (value: value, isPublic: true)
        }
        |> runOn(Queue.mainQueue())
        guard self.refusedUntil[path, default: 0.0] < CFAbsoluteTimeGetCurrent() else {
            return direct
        }
        return engine.wallet.performGetRequest(endpoint: path, query: components.percentEncodedQuery)
        |> mapError { _ -> AyuGramChainError in
            return .failed
        }
        |> timeout(12.0, queue: Queue.mainQueue(), alternate: .fail(.busy))
        |> mapToSignal { response -> Signal<(value: T, isPublic: Bool), AyuGramChainError> in
            guard let value = parse(Data(response.utf8)) else {
                return .fail(.failed)
            }
            return .single((value: value, isPublic: false))
        }
        |> `catch` { error -> Signal<(value: T, isPublic: Bool), AyuGramChainError> in
            return direct
            |> beforeNext { _ in
                if case .failed = error {
                    Queue.mainQueue().async {
                        self.refusedUntil[path] = CFAbsoluteTimeGetCurrent() + 300.0
                    }
                }
            }
        }
    }

    private static func direct<T>(url: URL, parse: @escaping (Data) -> T?, attempts: Int) -> Signal<T, AyuGramChainError> {
        let now = CFAbsoluteTimeGetCurrent()
        let slot = max(now, self.nextSlot)
        self.nextSlot = slot + 1.2
        let request = Signal<T, AyuGramChainError> { subscriber in
            let task = self.session.dataTask(with: url) { data, response, _ in
                let status = (response as? HTTPURLResponse)?.statusCode
                if status == 429 {
                    subscriber.putError(.busy)
                } else if status == 200, let data, data.count <= 8 * 1024 * 1024, let value = parse(data) {
                    subscriber.putNext(value)
                    subscriber.putCompletion()
                } else {
                    subscriber.putError(.failed)
                }
            }
            task.resume()
            return ActionDisposable {
                task.cancel()
            }
        }
        return request
        |> delay(slot - now, queue: Queue.mainQueue())
        |> `catch` { error -> Signal<T, AyuGramChainError> in
            guard case .busy = error, attempts > 1 else {
                return .fail(error)
            }
            return deferred { () -> Signal<T, AyuGramChainError> in
                return self.direct(url: url, parse: parse, attempts: attempts - 1)
            }
            |> delay(1.5, queue: Queue.mainQueue())
        }
    }
}

public final class AyuGramWalletHistory {
    public enum Status: Equatable {
        case idle
        case loading
        case failed
        case finished
    }

    public struct Token: Equatable {
        public let symbol: String?
        public let amount: String?
        public let isLoading: Bool
        public let isFailed: Bool
    }

    public struct Item: Equatable {
        public let transaction: WalletContext.Transaction
        public let token: Token?
    }

    public static let publicNodeName = "toncenter.com"

    public private(set) var items: [Item] = []
    public private(set) var status: Status = .idle
    public private(set) var isPublicNode = false
    public private(set) var hasHidden = false
    public private(set) var isPaused = false
    public var updated: (() -> Void)?

    private static let pageSize = 30

    private let engine: TelegramEngine
    private let address: AyuGramChainAddress
    private let pageDisposable = MetaDisposable()
    private let nameDisposables = DisposableSet()

    private var transfers: [AyuGramChainTransfer] = []
    private var cursor: AyuGramChainCursor?
    private var tokens: [AyuGramChainAddress: AyuGramChainToken] = [:]
    private var collectibles: [AyuGramChainAddress: String] = [:]
    private var peers: [AyuGramChainAddress: EnginePeer] = [:]
    private var requested = Set<AyuGramChainAddress>()
    private var requestedPeers = Set<AyuGramChainAddress>()
    private var resolved = Set<AyuGramChainAddress>()
    private var failed = Set<AyuGramChainAddress>()

    public init?(engine: TelegramEngine, address: String) {
        guard let address = AyuGramChainAddress(address) else {
            return nil
        }
        self.engine = engine
        self.address = address
    }

    deinit {
        self.pageDisposable.dispose()
        self.nameDisposables.dispose()
    }

    public func loadMore() {
        assert(Queue.mainQueue().isCurrent())
        guard self.status == .idle || self.status == .failed else {
            return
        }
        self.status = .loading
        self.isPaused = false
        self.updated?()
        self.loadPage(remaining: 4)
    }

    private func loadPage(remaining: Int) {
        let cursor = self.cursor
        let limit = cursor == nil ? AyuGramWalletHistory.pageSize : AyuGramWalletHistory.pageSize + 1
        var query = [
            URLQueryItem(name: "address", value: self.address.friendly()),
            URLQueryItem(name: "limit", value: "\(limit)"),
            URLQueryItem(name: "archival", value: "true")
        ]
        if let cursor {
            query.append(URLQueryItem(name: "lt", value: cursor.logicalTime))
            query.append(URLQueryItem(name: "hash", value: cursor.hexHash ?? cursor.hash))
        }
        self.pageDisposable.set((AyuGramChainNode.load(engine: self.engine, path: "/api/v2/getTransactions", query: query, parse: { data in
            return AyuGramChainPage(data: data, limit: limit, after: cursor)
        })
        |> deliverOnMainQueue).start(next: { [weak self] page, isPublic in
            self?.received(page, isPublic: isPublic, remaining: remaining)
        }, error: { [weak self] _ in
            guard let self else {
                return
            }
            self.status = .failed
            self.updated?()
        }))
    }

    private func received(_ page: AyuGramChainPage, isPublic: Bool, remaining: Int) {
        self.isPublicNode = self.isPublicNode || isPublic
        self.cursor = page.next
        let known = Set(self.transfers.map { $0.id })
        let loaded = page.transfers.filter { !known.contains($0.id) }
        let transfers = loaded.filter { self.isVisible($0) }
        self.hasHidden = self.hasHidden || transfers.count != loaded.count
        self.transfers.append(contentsOf: transfers)
        self.rebuild()
        self.loadNames(transfers)
        if page.next == nil {
            self.status = .finished
        } else if transfers.isEmpty && remaining > 1 {
            self.loadPage(remaining: remaining - 1)
            return
        } else {
            self.status = .idle
            self.isPaused = transfers.isEmpty
        }
        self.updated?()
    }

    private func isVisible(_ transfer: AyuGramChainTransfer) -> Bool {
        return transfer.outgoing || transfer.asset != .ton || (Int64(transfer.amount) ?? .max) >= 10_000_000
    }

    private func rebuild() {
        self.items = self.transfers.map { self.item($0) }
    }

    private func item(_ transfer: AyuGramChainTransfer) -> Item {
        let address = transfer.peer.friendly()
        let peer: WalletContext.Transaction.Peer = self.peers[transfer.peer].map { .user($0, address: address, domain: nil) } ?? .address(address, domain: nil)
        var amount = Int64(transfer.amount) ?? .max
        var currency = WalletContext.Transaction.Currency.ton
        var collectible: WalletContext.Transaction.CollectibleTransfer?
        var token: Token?
        switch transfer.asset {
        case .ton:
            break
        case let .token(wallet):
            if let known = self.tokens[wallet], known.isUsdt {
                currency = .usdt
            } else {
                let known = self.tokens[wallet]
                amount = 0
                token = Token(symbol: known?.symbol, amount: known?.symbol == nil ? nil : known?.amount(transfer.amount), isLoading: !self.resolved.contains(wallet) && !self.failed.contains(wallet), isFailed: self.failed.contains(wallet))
            }
        case let .collectible(item):
            amount = 0
            collectible = WalletContext.Transaction.CollectibleTransfer(address: item.friendly(), name: self.collectibles[item] ?? "NFT", image: nil, kind: .other)
        }
        var comment: String?
        var isEncrypted = false
        switch transfer.comment {
        case let .text(text):
            comment = text
        case .encrypted:
            isEncrypted = true
        case nil:
            break
        }
        return Item(transaction: WalletContext.Transaction(
            id: transfer.id,
            transactionHash: transfer.hash,
            logicalTime: transfer.logicalTime,
            timestamp: transfer.timestamp,
            direction: transfer.outgoing ? .outgoing : .incoming,
            amount: transfer.outgoing ? -amount : amount,
            fee: transfer.fee,
            peer: peer,
            comment: comment,
            commentEncrypted: isEncrypted,
            currency: currency,
            collectible: collectible
        ), token: token)
    }

    private func loadNames(_ transfers: [AyuGramChainTransfer]) {
        var wallets: [AyuGramChainAddress] = []
        var items: [AyuGramChainAddress] = []
        var people: [AyuGramChainAddress] = []
        for transfer in transfers {
            switch transfer.asset {
            case .ton:
                break
            case let .token(wallet):
                if self.requested.insert(wallet).inserted {
                    wallets.append(wallet)
                }
            case let .collectible(item):
                if self.requested.insert(item).inserted {
                    items.append(item)
                }
            }
            if transfer.peer != self.address && self.requestedPeers.insert(transfer.peer).inserted {
                people.append(transfer.peer)
            }
        }
        if !people.isEmpty {
            self.loadPeople(people)
        }
        if !wallets.isEmpty {
            let owner = self.address
            self.loadInfo(path: "/api/v3/jetton/wallets", addresses: wallets, parse: { data in
                return AyuGramChainToken.wallets(data: data, owner: owner)
            }, apply: { history, result in
                history.tokens.merge(result, uniquingKeysWith: { _, new in new })
            })
        }
        if !items.isEmpty {
            self.loadInfo(path: "/api/v3/nft/items", addresses: items, parse: { data in
                return ayuGramChainCollectibles(data: data)
            }, apply: { history, result in
                history.collectibles.merge(result, uniquingKeysWith: { _, new in new })
            })
        }
    }

    private func loadInfo<T>(path: String, addresses: [AyuGramChainAddress], attempts: Int = 3, parse: @escaping (Data) -> T?, apply: @escaping (AyuGramWalletHistory, T) -> Void) {
        let query = addresses.map { URLQueryItem(name: "address", value: $0.friendly()) } + [URLQueryItem(name: "limit", value: "\(max(10, addresses.count))")]
        self.nameDisposables.add((AyuGramChainNode.load(engine: self.engine, path: path, query: query, parse: parse)
        |> deliverOnMainQueue).start(next: { [weak self] value, isPublic in
            guard let self else {
                return
            }
            self.isPublicNode = self.isPublicNode || isPublic
            self.resolved.formUnion(addresses)
            self.failed.subtract(addresses)
            apply(self, value)
            self.rebuild()
            self.updated?()
        }, error: { [weak self] _ in
            guard let self else {
                return
            }
            guard attempts <= 1 else {
                Queue.mainQueue().after(5.0, { [weak self] in
                    self?.loadInfo(path: path, addresses: addresses, attempts: attempts - 1, parse: parse, apply: apply)
                })
                return
            }
            self.requested.subtract(addresses)
            self.failed.formUnion(addresses)
            self.rebuild()
            self.updated?()
        }))
    }

    private func loadPeople(_ addresses: [AyuGramChainAddress]) {
        let engine = self.engine
        self.nameDisposables.add((engine.wallet.getUserAddresses(addresses: addresses.map { $0.friendly() })
        |> `catch` { _ -> Signal<[WalletUserAddress], NoError> in
            return .single([])
        }
        |> mapToSignal { result -> Signal<[AyuGramChainAddress: EnginePeer], NoError> in
            var ids: [AyuGramChainAddress: EnginePeer.Id] = [:]
            for value in result {
                if let id = value.userId, let address = AyuGramChainAddress(value.address) {
                    ids[address] = id
                }
            }
            guard !ids.isEmpty else {
                return .single([:])
            }
            return engine.data.get(EngineDataMap(Set(ids.values).map(TelegramEngine.EngineData.Item.Peer.Peer.init(id:))))
            |> map { peers -> [AyuGramChainAddress: EnginePeer] in
                return ids.compactMapValues { id in
                    return peers[id].flatMap { $0 }
                }
            }
        }
        |> deliverOnMainQueue).start(next: { [weak self] peers in
            guard let self, !peers.isEmpty else {
                return
            }
            self.peers.merge(peers, uniquingKeysWith: { _, new in new })
            self.rebuild()
            self.updated?()
        }))
    }
}
