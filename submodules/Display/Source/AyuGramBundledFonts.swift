import Foundation
import UIKit
import CoreText

public struct AyuGramBundledFont {
    public let id: String
    public let family: String
    public let title: String
    public let minWeight: CGFloat
    public let maxWeight: CGFloat
    fileprivate let data: () -> String
    fileprivate let size: Int

    public var isVariable: Bool {
        return self.maxWeight > self.minWeight
    }
}

public enum AyuGramBundledFonts {
    public static let prefix = "ayu:"

    public static let all: [AyuGramBundledFont] = [
        AyuGramBundledFont(id: "ayu:Unbounded", family: "Unbounded", title: "Unbounded", minWeight: 200.0, maxWeight: 900.0, data: { AyuGramBundledFontData.unbounded }, size: AyuGramBundledFontData.unboundedSize),
        AyuGramBundledFont(id: "ayu:PixelifySans", family: "Pixelify Sans", title: "Pixel (Minecraft style)", minWeight: 400.0, maxWeight: 700.0, data: { AyuGramBundledFontData.pixelifySans }, size: AyuGramBundledFontData.pixelifySansSize),
        AyuGramBundledFont(id: "ayu:PressStart2P", family: "Press Start 2P", title: "8-bit (Press Start 2P)", minWeight: 400.0, maxWeight: 400.0, data: { AyuGramBundledFontData.pressStart2P }, size: AyuGramBundledFontData.pressStart2PSize),
        AyuGramBundledFont(id: "ayu:Manrope", family: "Manrope", title: "Manrope", minWeight: 200.0, maxWeight: 800.0, data: { AyuGramBundledFontData.manrope }, size: AyuGramBundledFontData.manropeSize),
        AyuGramBundledFont(id: "ayu:Comfortaa", family: "Comfortaa", title: "Comfortaa", minWeight: 300.0, maxWeight: 700.0, data: { AyuGramBundledFontData.comfortaa }, size: AyuGramBundledFontData.comfortaaSize),
        AyuGramBundledFont(id: "ayu:JetBrainsMono", family: "JetBrains Mono", title: "JetBrains Mono", minWeight: 100.0, maxWeight: 800.0, data: { AyuGramBundledFontData.jetBrainsMono }, size: AyuGramBundledFontData.jetBrainsMonoSize),
        AyuGramBundledFont(id: "ayu:RussoOne", family: "Russo One", title: "Russo One", minWeight: 400.0, maxWeight: 400.0, data: { AyuGramBundledFontData.russoOne }, size: AyuGramBundledFontData.russoOneSize)
    ]

    private static let lock = NSLock()
    private static var registered: [String: Bool] = [:]

    public static func font(id: String) -> AyuGramBundledFont? {
        return self.all.first(where: { $0.id == id })
    }

    public static var licenseNotice: String {
        return "Unbounded, Pixelify Sans, Press Start 2P, Manrope, Comfortaa, JetBrains Mono, Russo One: SIL Open Font License 1.1"
    }

    public static var licenseText: String {
        guard let data = Data(base64Encoded: AyuGramBundledFontData.license), let text = String(data: data, encoding: .utf8) else {
            return self.licenseNotice
        }
        return text
    }

    @discardableResult
    public static func register(_ font: AyuGramBundledFont) -> Bool {
        self.lock.lock()
        defer { self.lock.unlock() }
        if let done = self.registered[font.id] {
            return done
        }
        var success = false
        if let url = self.fileURL(font) {
            var error: Unmanaged<CFError>?
            if CTFontManagerRegisterFontsForURL(url as CFURL, .process, &error) {
                success = true
            } else {
                success = !UIFont.fontNames(forFamilyName: font.family).isEmpty
            }
        }
        self.registered[font.id] = success
        return success
    }

    private static func fileURL(_ font: AyuGramBundledFont) -> URL? {
        guard let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first else {
            return nil
        }
        let directory = base.appendingPathComponent("AyuFonts", isDirectory: true).appendingPathComponent("Bundled", isDirectory: true)
        let name = String(font.id.dropFirst(self.prefix.count)) + "-\(font.size).ttf"
        let url = directory.appendingPathComponent(name)
        if let attributes = try? FileManager.default.attributesOfItem(atPath: url.path), let size = attributes[.size] as? Int, size == font.size {
            return url
        }
        guard let compressed = Data(base64Encoded: font.data()) else {
            return nil
        }
        guard let raw = try? (compressed as NSData).decompressed(using: .zlib) as Data, raw.count == font.size else {
            return nil
        }
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            if let stale = try? FileManager.default.contentsOfDirectory(atPath: directory.path) {
                let stem = String(font.id.dropFirst(self.prefix.count)) + "-"
                for file in stale where file.hasPrefix(stem) && file != name {
                    try? FileManager.default.removeItem(at: directory.appendingPathComponent(file))
                }
            }
            try raw.write(to: url, options: .atomic)
        } catch {
            return nil
        }
        return url
    }
}
