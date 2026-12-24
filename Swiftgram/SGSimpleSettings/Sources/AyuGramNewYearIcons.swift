import Foundation
import UIKit

public enum AyuGramNewYearIcons {
    public static let iconSize = CGSize(width: 33.0, height: 30.0)
    public static let hatSize = CGSize(width: 27.0, height: 14.0)

    private static var icons: [String: UIImage] = [:]
    private static var hats: [Bool: UIImage] = [:]

    public static var isActive: Bool {
        return AyuGramTabBarLayout.settings.newYearIcons && AyuGramNewYearSeason.isActive()
    }

    public static func image(id: String) -> UIImage? {
        guard id == AyuGramTabBarLayout.news || id == AyuGramTabBarLayout.chats, isActive else {
            return nil
        }
        if let image = icons[id] {
            return image
        }
        let image = render(size: iconSize) { context in
            if id == AyuGramTabBarLayout.news {
                drawNews(context)
            } else {
                drawChats(context)
            }
        }?.withRenderingMode(.alwaysTemplate)
        icons[id] = image
        return image
    }

    public static func image(for item: UITabBarItem) -> UIImage? {
        return AyuGramTabBarLayout.id(of: item).flatMap { image(id: $0) }
    }

    public static func showsHat(id: String) -> Bool {
        return id == AyuGramTabBarLayout.settingsTab && isActive
    }

    public static func showsHat(for item: UITabBarItem) -> Bool {
        return AyuGramTabBarLayout.id(of: item).map { showsHat(id: $0) } ?? false
    }

    public static func hatImage(dark: Bool) -> UIImage? {
        if let image = hats[dark] {
            return image
        }
        let image = render(size: hatSize) { context in
            context.translateBy(x: -1.0, y: 4.0)
            drawHat(context, outlined: !dark)
        }?.withRenderingMode(.alwaysOriginal)
        hats[dark] = image
        return image
    }

    public static func hatFrame(iconCenter: CGPoint, scale: CGFloat = 1.0) -> CGRect {
        return CGRect(x: iconCenter.x - 14.5 * scale, y: iconCenter.y - 19.5 * scale, width: hatSize.width * scale, height: hatSize.height * scale)
    }

    private static func render(size: CGSize, _ draw: (CGContext) -> Void) -> UIImage? {
        UIGraphicsBeginImageContextWithOptions(size, false, 0.0)
        defer {
            UIGraphicsEndImageContext()
        }
        guard let context = UIGraphicsGetCurrentContext() else {
            return nil
        }
        draw(context)
        return UIGraphicsGetImageFromCurrentImageContext()
    }

    private static func pill(_ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat, radius: CGFloat? = nil) -> CGPath {
        return UIBezierPath(roundedRect: CGRect(x: x, y: y, width: width, height: height), cornerRadius: radius ?? height * 0.5).cgPath
    }

    private static func fill(_ context: CGContext, _ path: CGPath) {
        context.addPath(path)
        context.fillPath()
    }

    private static func rotate(_ context: CGContext, degrees: CGFloat, around center: CGPoint) {
        context.translateBy(x: center.x, y: center.y)
        context.rotate(by: degrees * .pi / 180.0)
        context.translateBy(x: -center.x, y: -center.y)
    }

    private static func drawNews(_ context: CGContext) {
        context.setFillColor(UIColor.black.cgColor)
        context.setStrokeColor(UIColor.black.cgColor)

        let fold = UIBezierPath()
        fold.move(to: CGPoint(x: 7.6, y: 12.6))
        fold.addLine(to: CGPoint(x: 7.6, y: 23.6))
        fold.addArc(withCenter: CGPoint(x: 6.45, y: 23.6), radius: 1.15, startAngle: 0.0, endAngle: .pi, clockwise: true)
        fold.addLine(to: CGPoint(x: 5.3, y: 14.6))
        fold.addArc(withCenter: CGPoint(x: 7.3, y: 14.6), radius: 2.0, startAngle: .pi, endAngle: .pi * 1.5, clockwise: true)
        fold.close()
        fill(context, fold.cgPath)

        let page = UIBezierPath()
        page.move(to: CGPoint(x: 9.6, y: 25.4))
        page.addLine(to: CGPoint(x: 9.6, y: 7.6))
        page.addArc(withCenter: CGPoint(x: 12.6, y: 7.6), radius: 3.0, startAngle: .pi, endAngle: .pi * 1.5, clockwise: true)
        page.addLine(to: CGPoint(x: 24.7, y: 4.6))
        page.addArc(withCenter: CGPoint(x: 24.7, y: 7.6), radius: 3.0, startAngle: .pi * 1.5, endAngle: .pi * 2.0, clockwise: true)
        page.addLine(to: CGPoint(x: 27.7, y: 22.4))
        page.addArc(withCenter: CGPoint(x: 24.7, y: 22.4), radius: 3.0, startAngle: 0.0, endAngle: .pi * 0.5, clockwise: true)
        page.close()
        fill(context, page.cgPath)

        context.setBlendMode(.clear)
        fill(context, pill(12.6, 7.6, 12.1, 1.7))
        fill(context, pill(21.6, 13.0, 3.1, 1.6))
        fill(context, pill(21.6, 16.6, 3.1, 1.6))

        let points: [(CGFloat, CGFloat)] = [
            (15.2, 10.6), (18.0, 14.2), (16.7, 14.2), (18.9, 17.3), (17.5, 17.3), (20.0, 20.6), (16.0, 20.6), (16.0, 22.4),
            (14.4, 22.4), (14.4, 20.6), (10.4, 20.6), (12.9, 17.3), (11.5, 17.3), (13.7, 14.2), (12.4, 14.2)
        ]
        let tree = UIBezierPath()
        for (index, point) in points.enumerated() {
            let position = CGPoint(x: point.0 + 0.2, y: point.1 + 1.0)
            if index == 0 {
                tree.move(to: position)
            } else {
                tree.addLine(to: position)
            }
        }
        tree.close()
        context.setLineWidth(0.5)
        context.setLineJoin(.round)
        context.addPath(tree.cgPath)
        context.drawPath(using: .fillStroke)
    }

    private static func drawChats(_ context: CGContext) {
        context.setFillColor(UIColor.black.cgColor)
        context.setStrokeColor(UIColor.black.cgColor)

        context.saveGState()
        rotate(context, degrees: 9.0, around: CGPoint(x: 18.5, y: 17.5))
        fill(context, pill(8.4, 10.0, 21.0, 14.6, radius: 3.0))
        context.restoreGState()

        context.saveGState()
        rotate(context, degrees: -13.0, around: CGPoint(x: 15.0, y: 13.0))
        context.setBlendMode(.clear)
        fill(context, pill(2.7, 4.3, 24.6, 17.4, radius: 4.4))
        context.setBlendMode(.normal)
        fill(context, pill(4.1, 5.7, 21.8, 14.6, radius: 3.0))
        context.setBlendMode(.clear)
        fill(context, pill(6.9, 13.4, 7.6, 1.6))
        fill(context, pill(6.9, 16.4, 5.0, 1.6))

        let center = CGPoint(x: 20.6, y: 11.2)
        let radius: CGFloat = 4.0
        for index in 0 ..< 6 {
            let angle = (30.0 + 60.0 * CGFloat(index)) * .pi / 180.0
            context.move(to: center)
            context.addLine(to: CGPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius))
            let joint = CGPoint(x: center.x + cos(angle) * radius * 0.55, y: center.y + sin(angle) * radius * 0.55)
            for side in [-1.0, 1.0] as [CGFloat] {
                let branch = angle + side * .pi * 0.25
                context.move(to: joint)
                context.addLine(to: CGPoint(x: joint.x + cos(branch) * radius * 0.34, y: joint.y + sin(branch) * radius * 0.34))
            }
        }
        context.setLineWidth(1.05)
        context.setLineCap(.round)
        context.strokePath()
        context.restoreGState()
    }

    private static func drawHat(_ context: CGContext, outlined: Bool) {
        let brim = UIBezierPath()
        brim.move(to: CGPoint(x: 7.0, y: 7.0))
        brim.addCurve(to: CGPoint(x: 24.0, y: 7.0), controlPoint1: CGPoint(x: 12.4, y: 3.9), controlPoint2: CGPoint(x: 18.6, y: 3.9))

        context.setLineCap(.round)
        if outlined {
            context.setAlpha(0.16)
            context.beginTransparencyLayer(auxiliaryInfo: nil)
            context.setStrokeColor(UIColor.black.cgColor)
            context.setFillColor(UIColor.black.cgColor)
            context.setLineWidth(4.6)
            context.addPath(brim.cgPath)
            context.strokePath()
            context.fillEllipse(in: CGRect(x: 1.8, y: 2.6, width: 5.2, height: 5.2))
            context.endTransparencyLayer()
            context.setAlpha(1.0)
        }

        let cap = UIBezierPath()
        cap.move(to: CGPoint(x: 7.0, y: 6.4))
        cap.addCurve(to: CGPoint(x: 4.4, y: 4.6), controlPoint1: CGPoint(x: 5.9, y: 5.2), controlPoint2: CGPoint(x: 5.3, y: 4.6))
        cap.addCurve(to: CGPoint(x: 11.6, y: -2.7), controlPoint1: CGPoint(x: 4.6, y: 0.9), controlPoint2: CGPoint(x: 7.2, y: -2.0))
        cap.addCurve(to: CGPoint(x: 24.0, y: 6.4), controlPoint1: CGPoint(x: 17.6, y: -3.6), controlPoint2: CGPoint(x: 22.8, y: -0.4))
        cap.addCurve(to: CGPoint(x: 7.0, y: 6.4), controlPoint1: CGPoint(x: 18.6, y: 3.6), controlPoint2: CGPoint(x: 12.4, y: 3.6))
        cap.close()
        context.setFillColor(UIColor(red: 0.867, green: 0.227, blue: 0.192, alpha: 1.0).cgColor)
        fill(context, cap.cgPath)

        context.setStrokeColor(UIColor(red: 0.663, green: 0.129, blue: 0.106, alpha: 1.0).cgColor)
        context.setLineWidth(0.9)
        context.move(to: CGPoint(x: 6.6, y: 4.4))
        context.addCurve(to: CGPoint(x: 11.4, y: 0.5), control1: CGPoint(x: 7.4, y: 2.2), control2: CGPoint(x: 9.0, y: 0.9))
        context.strokePath()

        context.setStrokeColor(UIColor.white.cgColor)
        context.setFillColor(UIColor.white.cgColor)
        context.setLineWidth(3.6)
        context.addPath(brim.cgPath)
        context.strokePath()
        context.fillEllipse(in: CGRect(x: 2.3, y: 3.1, width: 4.2, height: 4.2))
    }
}
