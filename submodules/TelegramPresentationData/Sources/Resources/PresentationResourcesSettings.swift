import Foundation
import UIKit
import Display
import AppBundle

private let gradientImage = UIImage(bundleImageName: "Item List/Icons/Gradient")
private let backdropImage = UIImage(bundleImageName: "Item List/Icons/Backdrop")
public func renderSettingsIcon(name: String, scaleFactor: CGFloat = 1.0, backgroundColors: [UIColor]? = nil) -> UIImage? {
    let legacy = AyuLegacyUI.isEnabled
    return generateImage(legacy ? CGSize(width: 29.0, height: 29.0) : CGSize(width: 30.0, height: 30.0), contextGenerator: { size, context in
        let bounds = CGRect(origin: CGPoint(), size: size)
        context.clear(bounds)
        
        if let backgroundColors = backgroundColors.map({ AyuGramAdaptiveIcons.resolve($0) }) {
            var locations: [CGFloat] = [0.0, 1.0]
            let colors: [CGColor] = backgroundColors.map(\.cgColor)
            
            let colorSpace = CGColorSpaceCreateDeviceRGB()
            let gradient = CGGradient(colorsSpace: colorSpace, colors: colors as CFArray, locations: &locations)!
            
            context.drawLinearGradient(gradient, start: CGPoint(x: size.width, y: size.height), end: CGPoint(x: 0.0, y: 0.0), options: CGGradientDrawingOptions())
            
            if !legacy, let gradientImage, let cgImage = gradientImage.cgImage {
                context.setBlendMode(.plusLighter)
                context.draw(cgImage, in: CGRect(origin: .zero, size: size))
            }
            
            if !legacy, let backdropImage, let cgImage = backdropImage.cgImage {
                context.setBlendMode(.overlay)
                context.draw(cgImage, in: CGRect(origin: CGPoint(x: 0.0, y: 0.0), size: size))
            }
                        
            context.setBlendMode(.normal)
            
            if let image = UIImage(bundleImageName: name), let maskImage = image.cgImage {
                let imageSize = CGSize(width: image.size.width * scaleFactor, height: image.size.height * scaleFactor)
                let imageRect = CGRect(origin: CGPoint(x: (bounds.width - imageSize.width) * 0.5, y: (bounds.height - imageSize.height) * 0.5), size: imageSize)
                
                context.saveGState()
                context.clip(to: imageRect, mask: maskImage)
                context.setFillColor(UIColor.white.cgColor)
                context.fill(imageRect)
                context.restoreGState()
            }
            
            let outerPath = UIBezierPath(rect: CGRect(origin: .zero, size: size))
            let innerPath = UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: legacy ? 7.0 : 8.0)
            outerPath.append(innerPath)

            context.saveGState()
            outerPath.usesEvenOddFillRule = true
            context.addPath(outerPath.cgPath)
            context.clip(using: .evenOdd)

            context.setBlendMode(.clear)
            context.fill(CGRect(origin: .zero, size: size))
            context.restoreGState()
        } else {
            if let image = UIImage(bundleImageName: name), let cgImage = image.cgImage {
                let imageSize: CGSize
                if scaleFactor == 1.0 {
                    imageSize = size
                } else {
                    imageSize = CGSize(width: image.size.width * scaleFactor, height: image.size.height * scaleFactor)
                }
                context.draw(cgImage, in: CGRect(origin: CGPoint(x: (bounds.width - imageSize.width) * 0.5, y: (bounds.height - imageSize.height) * 0.5), size: imageSize))
            }
        }
    })
}

public func renderAttachAppIcon(iconImage: UIImage?) -> UIImage? {
    return generateImage(CGSize(width: 30.0, height: 30.0), contextGenerator: { size, context in
        let bounds = CGRect(origin: CGPoint(), size: size)
        context.clear(bounds)
                
        if let iconImage, let cgImage = iconImage.cgImage {
            context.draw(cgImage, in: CGRect(origin: .zero, size: size))
        }

        if let gradientImage, let cgImage = gradientImage.cgImage {
            context.saveGState()
            context.setBlendMode(.plusLighter)
            context.draw(cgImage, in: CGRect(origin: .zero, size: size))
            context.restoreGState()
        }
        
        if let backdropImage, let cgImage = backdropImage.cgImage {
            context.saveGState()
            context.setBlendMode(.overlay)
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: 0.0, y: 0.0), size: size))
            context.restoreGState()
        }
        
        let outerPath = UIBezierPath(rect: CGRect(origin: .zero, size: size))
        let innerPath = UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: 8.0)
        outerPath.append(innerPath)

        context.saveGState()
        outerPath.usesEvenOddFillRule = true
        context.addPath(outerPath.cgPath)
        context.clip(using: .evenOdd)

        context.setBlendMode(.clear)
        context.fill(CGRect(origin: .zero, size: size))
        context.restoreGState()
    })
}

let colorRed = UIColor(rgb: 0xFF453A)
let colorGreen = UIColor(rgb: 0x34C759)
let colorBlue = UIColor(rgb: 0x0a84ff)
let colorLightBlue = UIColor(rgb: 0x32ADE6)
let colorTeal = UIColor(rgb: 0x00c7be)
let colorOrange = UIColor(rgb: 0xFF9F0A)
let colorPurple = UIColor(rgb: 0xAF52DE)
let colorGray = UIColor(rgb: 0x8E8E93)
let colorViolet = UIColor(rgb: 0x5E5CE6)

public struct PresentationResourcesSettings {
    private static let swiftgramOriginal = renderSettingsIcon(name: "SwiftgramSettings", scaleFactor: 30.0 / 512.0)
    private static let swiftgramProOriginal = renderSettingsIcon(name: "SwiftgramPro", scaleFactor: 30.0 / 256.0)
    public static var swiftgram: UIImage? {
        return AyuGramAdaptiveIcons.recolored(swiftgramOriginal, key: "swiftgram")
    }
    public static var swiftgramPro: UIImage? {
        return AyuGramAdaptiveIcons.recolored(swiftgramProOriginal, key: "swiftgramPro")
    }
    public static var proxy: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.proxy") {
            renderSettingsIcon(name: "Item List/Icons/Proxy", backgroundColors: [colorGreen])
        }
    }
    public static var savedMessages: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.savedMessages") {
            renderSettingsIcon(name: "Item List/Icons/SavedMessages", backgroundColors: [colorBlue])
        }
    }
    public static var recentCalls: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.recentCalls") {
            renderSettingsIcon(name: "Item List/Icons/Phone", backgroundColors: [colorGreen])
        }
    }
    public static var contacts: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.contacts") {
            renderSettingsIcon(name: "Item List/Icons/Members", backgroundColors: [colorViolet])
        }
    }
    public static var devices: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.devices") {
            renderSettingsIcon(name: "Item List/Icons/Devices", backgroundColors: [colorOrange])
        }
    }
    public static var chatFolders: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.chatFolders") {
            renderSettingsIcon(name: "Item List/Icons/Folder", backgroundColors: [colorLightBlue])
        }
    }
    public static var stickers: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.stickers") {
            renderSettingsIcon(name: "Item List/Icons/Sticker", backgroundColors: [colorOrange])
        }
    }
    public static var notifications: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.notifications") {
            renderSettingsIcon(name: "Item List/Icons/Notifications", backgroundColors: [colorRed])
        }
    }
    public static var security: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.security") {
            renderSettingsIcon(name: "Item List/Icons/Privacy", backgroundColors: [colorGray])
        }
    }
    public static var dataAndStorage: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.dataAndStorage") {
            renderSettingsIcon(name: "Item List/Icons/Data", backgroundColors: [colorGreen])
        }
    }
    public static var appearance: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.appearance") {
            renderSettingsIcon(name: "Item List/Icons/Appearance", backgroundColors: [colorLightBlue])
        }
    }
    public static var language: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.language") {
            renderSettingsIcon(name: "Item List/Icons/Language", backgroundColors: [colorPurple])
        }
    }
    public static var powerSaving: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.powerSaving") {
            renderSettingsIcon(name: "Item List/Icons/PowerSaving", backgroundColors: [colorOrange])
        }
    }
    public static var business: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.business") {
            renderSettingsIcon(name: "Item List/Icons/Business", backgroundColors: [UIColor(rgb: 0xA95CE3), UIColor(rgb: 0xF16B80)])
        }
    }
    public static var myProfile: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.myProfile") {
            renderSettingsIcon(name: "Item List/Icons/Profile", backgroundColors: [colorRed])
        }
    }
    
    public static var birthday: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.birthday") {
            renderSettingsIcon(name: "Item List/Icons/Cake", backgroundColors: [colorBlue])
        }
    }
    public static var aiTools: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.aiTools") {
            renderSettingsIcon(name: "Item List/Icons/AITools", backgroundColors: [colorPurple])
        }
    }
    public static var yourColor: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.yourColor") {
            renderSettingsIcon(name: "Item List/Icons/Brush", backgroundColors: [colorLightBlue])
        }
    }
    
    public static var storageUsage: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.storageUsage") {
            renderSettingsIcon(name: "Item List/Icons/Pie", backgroundColors: [colorOrange])
        }
    }
    public static var dataUsage: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.dataUsage") {
            renderSettingsIcon(name: "Item List/Icons/Stats", backgroundColors: [colorPurple])
        }
    }
    
    public static var cellular: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.cellular") {
            renderSettingsIcon(name: "Item List/Icons/Cellular", backgroundColors: [colorGreen])
        }
    }
    public static var wifi: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.wifi") {
            renderSettingsIcon(name: "Item List/Icons/Wifi", backgroundColors: [colorBlue])
        }
    }
    
    public static var privateChats: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.privateChats") {
            renderSettingsIcon(name: "Item List/Icons/Member", backgroundColors: [colorBlue])
        }
    }
    public static var groups: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.groups") {
            renderSettingsIcon(name: "Item List/Icons/Group", backgroundColors: [colorGreen])
        }
    }
    public static var channels: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.channels") {
            renderSettingsIcon(name: "Item List/Icons/Channel", backgroundColors: [colorOrange])
        }
    }
    public static var stories: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.stories") {
            renderSettingsIcon(name: "Item List/Icons/Stories", backgroundColors: [colorViolet])
        }
    }
    public static var reactions: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.reactions") {
            renderSettingsIcon(name: "Item List/Icons/Reactions", backgroundColors: [UIColor(rgb: 0xFF2D55)])
        }
    }
    
    public static var photos: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.photos") {
            renderSettingsIcon(name: "Item List/Icons/Photo", backgroundColors: [colorOrange])
        }
    }
    public static var videos: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.videos") {
            renderSettingsIcon(name: "Item List/Icons/Video", backgroundColors: [colorRed])
        }
    }
    public static var files: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.files") {
            renderSettingsIcon(name: "Item List/Icons/File", backgroundColors: [colorBlue])
        }
    }
    public static var gifs: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.gifs") {
            renderSettingsIcon(name: "Item List/Icons/Gif", backgroundColors: [colorOrange])
        }
    }
    public static var stickersGreen: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.stickersGreen") {
            renderSettingsIcon(name: "Item List/Icons/Sticker", backgroundColors: [colorGreen])
        }
    }
    public static var emoji: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.emoji") {
            renderSettingsIcon(name: "Item List/Icons/Emoji", backgroundColors: [colorLightBlue])
        }
    }
    public static var emojiTeal: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.emojiTeal") {
            renderSettingsIcon(name: "Item List/Icons/Emoji", backgroundColors: [colorTeal])
        }
    }
    public static var archivedSticker: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.archivedSticker") {
            renderSettingsIcon(name: "Item List/Icons/ArchivedSticker", backgroundColors: [colorGreen])
        }
    }
    public static var trendingSticker: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.trendingSticker") {
            renderSettingsIcon(name: "Item List/Icons/TrendingSticker", backgroundColors: [colorOrange])
        }
    }
    public static var effects: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.effects") {
            renderSettingsIcon(name: "Item List/Icons/Effect", backgroundColors: [colorLightBlue])
        }
    }
    public static var photosBlue: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.photosBlue") {
            renderSettingsIcon(name: "Item List/Icons/Photo", backgroundColors: [colorBlue])
        }
    }
    public static var clock: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.clock") {
            renderSettingsIcon(name: "Item List/Icons/Clock", backgroundColors: [colorPurple])
        }
    }
    public static var photosLightBlue: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.photosLightBlue") {
            renderSettingsIcon(name: "Item List/Icons/Photo", backgroundColors: [colorLightBlue])
        }
    }
    public static var videosBlue: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.videosBlue") {
            renderSettingsIcon(name: "Item List/Icons/Video", backgroundColors: [colorBlue])
        }
    }
    
    public static var block: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.block") {
            renderSettingsIcon(name: "Item List/Icons/Block", backgroundColors: [colorRed])
        }
    }
    public static var activeSessions: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.activeSessions") {
            renderSettingsIcon(name: "Item List/Icons/Language", backgroundColors: [colorBlue])
        }
    }
    public static var faceId: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.faceId") {
            renderSettingsIcon(name: "Item List/Icons/FaceId", backgroundColors: [colorGreen])
        }
    }
    public static var lockOrange: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.lockOrange") {
            renderSettingsIcon(name: "Item List/Icons/Privacy", backgroundColors: [colorOrange])
        }
    }
    public static var passkeys: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.passkeys") {
            renderSettingsIcon(name: "Item List/Icons/Key", backgroundColors: [colorViolet])
        }
    }
    public static var timer: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.timer") {
            renderSettingsIcon(name: "Item List/Icons/Timer", backgroundColors: [colorPurple])
        }
    }
    public static var email: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.email") {
            renderSettingsIcon(name: "Item List/Icons/Email", backgroundColors: [colorViolet])
        }
    }
        
    public static var premium: UIImage? {
        if AyuGramAdaptiveIcons.isEnabled {
            return AyuGramAdaptiveIcons.cached("settings.premium.adaptive") {
                renderSettingsIcon(name: "Item List/Icons/Premium", backgroundColors: [UIColor(rgb: 0x8d77ff)])
            }
        }
        return premiumOriginal
    }

    private static let premiumOriginal = generateImage(CGSize(width: 30.0, height: 30.0), contextGenerator: { size, context in
        let bounds = CGRect(origin: CGPoint(), size: size)
        context.clear(bounds)
                
        let colorsArray: [CGColor] = [
            UIColor(rgb: 0x6b93ff).cgColor,
            UIColor(rgb: 0x6b93ff).cgColor,
            UIColor(rgb: 0x8d77ff).cgColor,
            UIColor(rgb: 0xb56eec).cgColor,
            UIColor(rgb: 0xb56eec).cgColor
        ]
        var locations: [CGFloat] = [0.0, 0.15, 0.5, 0.85, 1.0]
        let gradient = CGGradient(colorsSpace: deviceColorSpace, colors: colorsArray as CFArray, locations: &locations)!
        context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: size.width, y: size.height), options: CGGradientDrawingOptions())
        
        if let gradientImage, let cgImage = gradientImage.cgImage {
            context.setBlendMode(.plusLighter)
            context.draw(cgImage, in: CGRect(origin: .zero, size: size))
        }
        
        if let backdropImage, let cgImage = backdropImage.cgImage {
            context.setBlendMode(.overlay)
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: 0.0, y: 0.0), size: size))
        }
        
        context.setBlendMode(.normal)
        
        if let image = generateTintedImage(image: UIImage(bundleImageName: "Item List/Icons/Premium"), color: UIColor(rgb: 0xffffff)), let cgImage = image.cgImage {
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: floorToScreenPixels((bounds.width - image.size.width) / 2.0), y: floorToScreenPixels((bounds.height - image.size.height) / 2.0)), size: image.size))
        }
        
        let outerPath = UIBezierPath(rect: CGRect(origin: .zero, size: size))
        let innerPath = UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: 8.0)
        outerPath.append(innerPath)

        context.saveGState()
        outerPath.usesEvenOddFillRule = true
        context.addPath(outerPath.cgPath)
        context.clip(using: .evenOdd)

        context.setBlendMode(.clear)
        context.fill(CGRect(origin: .zero, size: size))
        context.restoreGState()
    })
    
    public static var ton: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.ton") {
            renderSettingsIcon(name: "Item List/Icons/Gram", backgroundColors: [colorBlue])
        }
    }
    public static var gramEarnings: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.gramEarnings") {
            renderSettingsIcon(name: "Item List/Icons/Earnings", backgroundColors: [colorBlue])
        }
    }
    
    public static var money: UIImage? {
        if AyuGramAdaptiveIcons.isEnabled {
            return AyuGramAdaptiveIcons.cached("settings.money.adaptive") {
                renderSettingsIcon(name: "Item List/Icons/Gram", backgroundColors: [colorBlue])
            }
        }
        return moneyOriginal
    }

    private static let moneyOriginal = UIImage(bundleImageName: "Settings/Gram")

    public static var stars: UIImage? {
        if AyuGramAdaptiveIcons.isEnabled {
            return AyuGramAdaptiveIcons.cached("settings.stars.adaptive") {
                renderSettingsIcon(name: "Item List/Icons/Stars", backgroundColors: [UIColor(rgb: 0xdd6f12)])
            }
        }
        return starsOriginal
    }

    private static let starsOriginal = generateImage(CGSize(width: 30.0, height: 30.0), contextGenerator: { size, context in
        let bounds = CGRect(origin: CGPoint(), size: size)
        context.clear(bounds)
        
        let colorsArray: [CGColor] = [
            UIColor(rgb: 0xfec80f).cgColor,
            UIColor(rgb: 0xdd6f12).cgColor
        ]
        var locations: [CGFloat] = [0.0, 1.0]
        let gradient = CGGradient(colorsSpace: deviceColorSpace, colors: colorsArray as CFArray, locations: &locations)!

        context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: size.width, y: size.height), options: CGGradientDrawingOptions())
        
        if let gradientImage, let cgImage = gradientImage.cgImage {
            context.setBlendMode(.plusLighter)
            context.draw(cgImage, in: CGRect(origin: .zero, size: size))
        }
        
        if let backdropImage, let cgImage = backdropImage.cgImage {
            context.setBlendMode(.overlay)
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: 0.0, y: 0.0), size: size))
        }
        
        context.setBlendMode(.normal)
        
        if let image = generateTintedImage(image: UIImage(bundleImageName: "Item List/Icons/Stars"), color: UIColor(rgb: 0xffffff)), let cgImage = image.cgImage {
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: floorToScreenPixels((bounds.width - image.size.width) / 2.0), y: floorToScreenPixels((bounds.height - image.size.height) / 2.0)), size: image.size))
        }
        
        let outerPath = UIBezierPath(rect: CGRect(origin: .zero, size: size))
        let innerPath = UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: 8.0)
        outerPath.append(innerPath)

        context.saveGState()
        outerPath.usesEvenOddFillRule = true
        context.addPath(outerPath.cgPath)
        context.clip(using: .evenOdd)

        context.setBlendMode(.clear)
        context.fill(CGRect(origin: .zero, size: size))
        context.restoreGState()
    })
    
    public static let premiumGift = generateImage(CGSize(width: 30.0, height: 30.0), contextGenerator: { size, context in
        let bounds = CGRect(origin: CGPoint(), size: size)
        context.clear(bounds)
        
        let colorsArray: [CGColor] = [
            UIColor(rgb: 0x3ba1f2).cgColor,
            UIColor(rgb: 0x3ba1f2).cgColor,
            UIColor(rgb: 0x39b3b4).cgColor,
            UIColor(rgb: 0x34c27d).cgColor,
            UIColor(rgb: 0x34c27d).cgColor
        ]
        var locations: [CGFloat] = [0.0, 0.15, 0.5, 0.85, 1.0]
        let gradient = CGGradient(colorsSpace: deviceColorSpace, colors: colorsArray as CFArray, locations: &locations)!
        context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: size.width, y: size.height), options: CGGradientDrawingOptions())
        
        if let gradientImage, let cgImage = gradientImage.cgImage {
            context.setBlendMode(.plusLighter)
            context.draw(cgImage, in: CGRect(origin: .zero, size: size))
        }
        
        if let backdropImage, let cgImage = backdropImage.cgImage {
            context.setBlendMode(.overlay)
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: 0.0, y: 0.0), size: size))
        }
        
        context.setBlendMode(.normal)
        
        if let image = generateTintedImage(image: UIImage(bundleImageName: "Item List/Icons/Gift"), color: UIColor(rgb: 0xffffff)), let cgImage = image.cgImage {
            context.draw(cgImage, in: CGRect(origin: CGPoint(x: floorToScreenPixels((bounds.width - image.size.width) / 2.0), y: floorToScreenPixels((bounds.height - image.size.height) / 2.0)), size: image.size))
        }
        
        let outerPath = UIBezierPath(rect: CGRect(origin: .zero, size: size))
        let innerPath = UIBezierPath(roundedRect: CGRect(origin: .zero, size: size), cornerRadius: 8.0)
        outerPath.append(innerPath)

        context.saveGState()
        outerPath.usesEvenOddFillRule = true
        context.addPath(outerPath.cgPath)
        context.clip(using: .evenOdd)

        context.setBlendMode(.clear)
        context.fill(CGRect(origin: .zero, size: size))
        context.restoreGState()
    })
    
    public static var bot: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.bot") {
            renderSettingsIcon(name: "Item List/Icons/Bot", backgroundColors: [colorBlue])
        }
    }

    public static let passport = renderAttachAppIcon(iconImage: UIImage(bundleImageName: "Settings/Menu/Passport"))
    public static let watch = renderAttachAppIcon(iconImage: UIImage(bundleImageName: "Settings/Menu/Watch"))
    
    public static var support: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.support") {
            renderSettingsIcon(name: "Item List/Icons/Support", backgroundColors: [colorOrange])
        }
    }
    public static var faq: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.faq") {
            renderSettingsIcon(name: "Item List/Icons/Faq", backgroundColors: [colorLightBlue])
        }
    }
    public static var tips: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.tips") {
            renderSettingsIcon(name: "Item List/Icons/Tips", backgroundColors: [UIColor(rgb: 0xffcc02)])
        }
    }
        
    public static var changePhoneNumber: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.changePhoneNumber") {
            renderSettingsIcon(name: "Item List/Icons/ChangePhone", backgroundColors: [colorPurple])
        }
    }
    public static var deleteAddAccount: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.deleteAddAccount") {
            renderSettingsIcon(name: "Item List/Icons/Member", backgroundColors: [colorBlue])
        }
    }
    public static var deleteSetTwoStepAuth: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.deleteSetTwoStepAuth") {
            renderSettingsIcon(name: "Item List/Icons/Key", backgroundColors: [colorViolet])
        }
    }
    public static var deleteChats: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.deleteChats") {
            renderSettingsIcon(name: "Item List/Icons/Delete", backgroundColors: [colorRed])
        }
    }
    public static var clearSynced: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.clearSynced") {
            renderSettingsIcon(name: "Item List/Icons/Group", backgroundColors: [colorOrange])
        }
    }
    
    public static var groupType: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.groupType") {
            renderSettingsIcon(name: "Item List/Icons/Members", backgroundColors: [colorBlue])
        }
    }
    public static var channelType: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.channelType") {
            renderSettingsIcon(name: "Item List/Icons/Channel", backgroundColors: [colorBlue])
        }
    }
    public static var chatHistory: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.chatHistory") {
            renderSettingsIcon(name: "Item List/Icons/Chat", backgroundColors: [colorGreen])
        }
    }
    public static var topics: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.topics") {
            renderSettingsIcon(name: "Item List/Icons/Topics", backgroundColors: [colorLightBlue])
        }
    }
    public static var links: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.links") {
            renderSettingsIcon(name: "Item List/Icons/Link", backgroundColors: [colorOrange])
        }
    }
    public static var chatAppearance: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.chatAppearance") {
            renderSettingsIcon(name: "Item List/Icons/Brush", backgroundColors: [colorOrange])
        }
    }
    public static var admins: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.admins") {
            renderSettingsIcon(name: "Item List/Icons/Admin", backgroundColors: [colorGreen])
        }
    }
    public static var subscribers: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.subscribers") {
            renderSettingsIcon(name: "Item List/Icons/Group", backgroundColors: [colorBlue])
        }
    }
    public static var stats: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.stats") {
            renderSettingsIcon(name: "Item List/Icons/Stats", backgroundColors: [colorViolet])
        }
    }
    public static var balance: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.balance") {
            renderSettingsIcon(name: "Item List/Icons/Balance", backgroundColors: [colorGreen])
        }
    }
    public static var affiliateProgram: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.affiliateProgram") {
            renderSettingsIcon(name: "Item List/Icons/Affiliate", backgroundColors: [colorViolet])
        }
    }
    public static var earnStars: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.earnStars") {
            renderSettingsIcon(name: "Item List/Icons/Earn", backgroundColors: [colorGreen])
        }
    }
    public static var channelMessages: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.channelMessages") {
            renderSettingsIcon(name: "Item List/Icons/Messages", backgroundColors: [colorViolet])
        }
    }
    public static var settings: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.settings") {
            renderSettingsIcon(name: "Item List/Icons/Settings", backgroundColors: [colorOrange])
        }
    }
    public static var antiSpam: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.antiSpam") {
            renderSettingsIcon(name: "Item List/Icons/AntiSpam", backgroundColors: [colorGreen])
        }
    }
    public static var recentActions: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.recentActions") {
            renderSettingsIcon(name: "Item List/Icons/View", backgroundColors: [colorOrange])
        }
    }
    public static var permissions: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.permissions") {
            renderSettingsIcon(name: "Item List/Icons/Key", backgroundColors: [colorGray])
        }
    }
    public static var autoTranslate: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.autoTranslate") {
            renderSettingsIcon(name: "Item List/Icons/Translation", backgroundColors: [colorPurple])
        }
    }
    public static var emojiStatus: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.emojiStatus") {
            renderSettingsIcon(name: "Item List/Icons/Status", backgroundColors: [colorBlue])
        }
    }
    public static var location: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.location") {
            renderSettingsIcon(name: "Item List/Icons/Location", backgroundColors: [colorLightBlue])
        }
    }
    public static var camera: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.camera") {
            renderSettingsIcon(name: "Item List/Icons/Video", backgroundColors: [colorGreen])
        }
    }
    public static var microphone: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.microphone") {
            renderSettingsIcon(name: "Item List/Icons/Microphone", backgroundColors: [colorOrange])
        }
    }
    public static let groupRequests = renderAttachAppIcon(iconImage: UIImage(bundleImageName: "Chat/Info/GroupRequestsIcon"))
    
    public static var calls: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.calls") {
            renderSettingsIcon(name: "Item List/Icons/Phone", backgroundColors: [colorOrange])
        }
    }
    public static var messages: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.messages") {
            renderSettingsIcon(name: "Item List/Icons/Chat", backgroundColors: [colorViolet])
        }
    }
    public static var filesGreen: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.filesGreen") {
            renderSettingsIcon(name: "Item List/Icons/File", backgroundColors: [colorGreen])
        }
    }
    public static var stickersYellow: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.stickersYellow") {
            renderSettingsIcon(name: "Item List/Icons/Sticker", backgroundColors: [colorOrange])
        }
    }
    public static var music: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.music") {
            renderSettingsIcon(name: "Item List/Icons/Play", backgroundColors: [colorRed])
        }
    }
    public static var voices: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.voices") {
            renderSettingsIcon(name: "Item List/Icons/Microphone", backgroundColors: [colorPurple])
        }
    }
    public static var upload: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.upload") {
            renderSettingsIcon(name: "Item List/Icons/Upload", backgroundColors: [colorBlue])
        }
    }
    public static var download: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.download") {
            renderSettingsIcon(name: "Item List/Icons/Download", backgroundColors: [colorGreen])
        }
    }
    
    public static var welcome: UIImage? {
        return AyuGramAdaptiveIcons.cached("settings.welcome") {
            renderSettingsIcon(name: "Item List/Icons/Hand", backgroundColors: [colorViolet])
        }
    }
}
