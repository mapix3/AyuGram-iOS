import Foundation
import ZipArchive

enum AyuGramPluginArchive {
    enum Failure: Error, Equatable {
        case notArchive
        case password(isWrong: Bool)
        case corrupt
    }

    struct Item {
        let path: String
        let size: Int
        let isEncrypted: Bool
        let isLink: Bool
    }

    private final class Walk {
        let visit: (Item) -> String?
        var items: [Item] = []

        init(visit: @escaping (Item) -> String?) {
            self.visit = visit
        }
    }

    private static func name(_ pointer: UnsafePointer<CChar>) -> String {
        if let text = String(validatingUTF8: pointer) {
            return text
        }
        return String(bytes: UnsafeBufferPointer(start: UnsafeRawPointer(pointer).assumingMemoryBound(to: UInt8.self), count: strlen(pointer)), encoding: .isoLatin1) ?? ""
    }

    private static func walk(_ url: URL, password: String?, visit: @escaping (Item) -> String?) -> (code: Int32, items: [Item]) {
        let state = Walk(visit: visit)
        let code = withExtendedLifetime(state) { () -> Int32 in
            return ayu_unzip(url.path, password, Unmanaged.passUnretained(state).toOpaque(), { context, entry, target, capacity in
                guard let context else {
                    return -1
                }
                let state = Unmanaged<Walk>.fromOpaque(context).takeUnretainedValue()
                let item = Item(path: AyuGramPluginArchive.name(entry.pointee.name), size: Int(exactly: entry.pointee.size) ?? -1, isEncrypted: entry.pointee.encrypted, isLink: entry.pointee.link)
                state.items.append(item)
                guard let path = state.visit(item) else {
                    return 0
                }
                let bytes = Array(path.utf8CString)
                guard bytes.count <= Int(capacity) else {
                    return -1
                }
                memcpy(target, bytes, bytes.count)
                return 1
            })
        }
        return (code, state.items)
    }

    static func items(at url: URL) throws -> [Item] {
        let (code, items) = self.walk(url, password: nil, visit: { _ in nil })
        guard code == AYU_UNZIP_DONE else {
            throw code == AYU_UNZIP_NOT_ARCHIVE ? Failure.notArchive : Failure.corrupt
        }
        return items.filter { !$0.path.hasPrefix("__MACOSX/") && !$0.path.hasSuffix(".DS_Store") }
    }

    static func extract(_ targets: [String: URL], from url: URL, password: String?) throws {
        let code = self.walk(url, password: password, visit: { targets[$0.path]?.path }).code
        if code == AYU_UNZIP_PASSWORD {
            throw Failure.password(isWrong: !(password ?? "").isEmpty)
        }
        guard code == AYU_UNZIP_DONE else {
            throw Failure.corrupt
        }
    }
}
