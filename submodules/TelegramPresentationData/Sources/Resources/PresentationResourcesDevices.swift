import Foundation
import UIKit
import Display
import AppBundle

public struct PresentationResourcesDevices {
    public static var generic: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.generic") {
            renderSettingsIcon(name: "Item List/Icons/Devices", backgroundColors: [colorGray])
        }
    }
    
    public static var iPhoneDuo: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneDuo") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneDuo", backgroundColors: [colorBlue])
        }
    }
    public static var iPhonePro: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhonePro") {
            renderSettingsIcon(name: "Settings/Devices/iPhonePro", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneAir: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneAir") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneAir", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneStandard: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneStandard") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneStandard", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneE: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneE") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneE", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneProClassic: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneProClassic") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneProClassic", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneClassic: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneClassic") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneClassic", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneDual: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneDual") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneDual", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneHome: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneHome") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneHome", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneGeneric: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneGeneric") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneGeneric", backgroundColors: [colorBlue])
        }
    }
    public static var iPhoneSimulator: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPhoneSimulator") {
            renderSettingsIcon(name: "Settings/Devices/iPhoneSimulator", backgroundColors: [colorGray])
        }
    }
    
    public static var iPadPro: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPadPro") {
            renderSettingsIcon(name: "Settings/Devices/iPadPro", backgroundColors: [colorBlue])
        }
    }
    public static var iPadAir: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPadAir") {
            renderSettingsIcon(name: "Settings/Devices/iPadAir", backgroundColors: [colorBlue])
        }
    }
    public static var iPadHome: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iPadHome") {
            renderSettingsIcon(name: "Settings/Devices/iPadHome", backgroundColors: [colorBlue])
        }
    }
    
    public static var macBookPro: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macBookPro") {
            renderSettingsIcon(name: "Settings/Devices/MacBookPro", backgroundColors: [colorBlue])
        }
    }
    public static var macBookProDI: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macBookProDI") {
            renderSettingsIcon(name: "Settings/Devices/MacBookProDI", backgroundColors: [colorBlue])
        }
    }
    public static var macBookAir: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macBookAir") {
            renderSettingsIcon(name: "Settings/Devices/MacBookAir", backgroundColors: [colorBlue])
        }
    }
    public static var iMac: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.iMac") {
            renderSettingsIcon(name: "Settings/Devices/iMac", backgroundColors: [colorBlue])
        }
    }
    public static var macMini: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macMini") {
            renderSettingsIcon(name: "Settings/Devices/MacMini", backgroundColors: [colorBlue])
        }
    }
    public static var macStudio: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macStudio") {
            renderSettingsIcon(name: "Settings/Devices/MacStudio", backgroundColors: [colorBlue])
        }
    }
    public static var macPro: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.macPro") {
            renderSettingsIcon(name: "Settings/Devices/MacPro", backgroundColors: [colorBlue])
        }
    }
    
    public static var watch: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.watch") {
            renderSettingsIcon(name: "Settings/Devices/Watch", backgroundColors: [colorBlue])
        }
    }
    public static var watchUltra: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.watchUltra") {
            renderSettingsIcon(name: "Settings/Devices/WatchUltra", backgroundColors: [colorBlue])
        }
    }
    public static var visionPro: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.visionPro") {
            renderSettingsIcon(name: "Settings/Devices/VisionPro", backgroundColors: [colorBlue])
        }
    }
    
    public static let iOS = renderAttachAppIcon(iconImage: UIImage(bundleImageName: "Settings/Devices/iOS"))
    
    public static var galaxyS: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.galaxyS") {
            renderSettingsIcon(name: "Settings/Devices/GalaxyS", backgroundColors: [colorGreen])
        }
    }
    public static var galaxyUltra: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.galaxyUltra") {
            renderSettingsIcon(name: "Settings/Devices/GalaxyUltra", backgroundColors: [colorGreen])
        }
    }
    public static var galaxyFold: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.galaxyFold") {
            renderSettingsIcon(name: "Settings/Devices/GalaxyFold", backgroundColors: [colorGreen])
        }
    }
    public static var galaxyFlip: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.galaxyFlip") {
            renderSettingsIcon(name: "Settings/Devices/GalaxyFlip", backgroundColors: [colorGreen])
        }
    }
    public static var galaxyTab: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.galaxyTab") {
            renderSettingsIcon(name: "Settings/Devices/GalaxyTab", backgroundColors: [colorGreen])
        }
    }
    public static var pixel: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.pixel") {
            renderSettingsIcon(name: "Settings/Devices/Pixel", backgroundColors: [colorGreen])
        }
    }
    public static var xiaomi: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.xiaomi") {
            renderSettingsIcon(name: "Settings/Devices/Xiaomi", backgroundColors: [colorGreen])
        }
    }
    public static var vivo: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.vivo") {
            renderSettingsIcon(name: "Settings/Devices/vivo", backgroundColors: [colorGreen])
        }
    }
    public static var oppo: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.oppo") {
            renderSettingsIcon(name: "Settings/Devices/OPPO", backgroundColors: [colorGreen])
        }
    }
    public static var nothing: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.nothing") {
            renderSettingsIcon(name: "Settings/Devices/Nothing", backgroundColors: [colorGreen])
        }
    }
    public static var androidGeneric: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.androidGeneric") {
            renderSettingsIcon(name: "Settings/Devices/AndroidGeneric", backgroundColors: [colorGreen])
        }
    }
    
    public static let safari = renderAttachAppIcon(iconImage: UIImage(bundleImageName: "Settings/Devices/Safari"))
    public static var chrome: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.chrome") {
            renderSettingsIcon(name: "Settings/Devices/Chrome", backgroundColors: [colorGreen])
        }
    }
    
    public static var windows: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.windows") {
            renderSettingsIcon(name: "Settings/Devices/Windows", backgroundColors: [colorBlue])
        }
    }
    public static var linux: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.linux") {
            renderSettingsIcon(name: "Settings/Devices/Linux", backgroundColors: [colorGray])
        }
    }
    public static var ubuntu: UIImage? {
        return AyuGramAdaptiveIcons.cached("devices.ubuntu") {
            renderSettingsIcon(name: "Settings/Devices/Ubuntu", backgroundColors: [colorOrange])
        }
    }
}
