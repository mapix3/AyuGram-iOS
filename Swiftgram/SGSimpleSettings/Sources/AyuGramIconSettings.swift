import Foundation

public enum AyuGramIconSettings {
    private static let key = "swiftgram.ayuGram.iconSelection.v1"
    public static var selectedName: String? { UserDefaults.standard.string(forKey: key) }
    public static func select(_ name: String?) {
        UserDefaults.standard.set(name ?? "AyuClassic", forKey: key)
    }

    public static let arrowColorBase = "AyuRed"
    public static let arrowColors: [String] = ["AyuArrowOrange", "AyuArrowAmber", "AyuArrowLime", "AyuArrowEmerald", "AyuArrowTeal", "AyuArrowSky", "AyuArrowBlue", "AyuArrowIndigo", "AyuArrowMagenta", "AyuArrowPink", "AyuArrowCrimson", "AyuArrowGraphite", "AyuArrowBlack"]

    public static func isArrowColorFamily(_ name: String?) -> Bool {
        guard let name else {
            return false
        }
        return name == arrowColorBase || arrowColors.contains(name)
    }

    private static let titles: [String: String] = [
        "AyuClassic": "AyuGram",
        "AyuPurple": "Purple",
        "AyuRed": "Red",
        "AyuWhite": "White",
        "AyuMono": "Mono",
        "AyuSunset": "Sunset",
        "AyuNeon": "Neon",
        "AyuGlass": "Glass",
        "AyuGold": "Gold",
        "AyuWinter": "Winter",
        "AyuOcean": "Ocean",
        "AyuSakura": "Sakura",
        "AyuTerminal": "Terminal",
        "AyuFire": "Fire",
        "AyuHolo": "Holo",
        "AyuCarbon": "Carbon",
        "AyuGhost": "Ghost",
        "AyuBlueprint": "Blueprint",
        "AyuPixel": "Pixel",
        "AyuArrowWhitePurple": "➤ Lilac",
        "AyuArrowWhiteRed": "➤ Light",
        "AyuArrowSunset": "➤ Sunset",
        "AyuArrowAurora": "➤ Aurora",
        "AyuArrowNeon": "➤ Neon",
        "AyuArrowChrome": "➤ Chrome",
        "AyuArrowGlass": "➤ Glass",
        "AyuArrowHolo": "➤ Holo",
        "AyuArrowWinter": "➤ Winter",
        "AyuArrowCarbon": "➤ Carbon",
        "AyuArrowTerminal": "➤ Terminal",
        "AyuArrowPixel": "➤ Pixel",
        "AyuArrowOrange": "Orange",
        "AyuArrowAmber": "Amber",
        "AyuArrowLime": "Lime",
        "AyuArrowEmerald": "Emerald",
        "AyuArrowTeal": "Teal",
        "AyuArrowSky": "Sky",
        "AyuArrowBlue": "Blue",
        "AyuArrowIndigo": "Indigo",
        "AyuArrowMagenta": "Magenta",
        "AyuArrowPink": "Pink",
        "AyuArrowCrimson": "Crimson",
        "AyuArrowGraphite": "Graphite",
        "AyuArrowBlack": "Black"
    ]

    public static func title(for name: String) -> String? {
        return titles[name]
    }
}
