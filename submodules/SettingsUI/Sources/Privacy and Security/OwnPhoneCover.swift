import Foundation
import UIKit
import Display

public func coveredPhoneNumber(_ number: String) -> String {
    return String(number.map { $0.isNumber ? "•" : $0 })
}

public enum OwnPhoneCoverIcon {
    public static let show: UIImage? = generateEyeImage(isSlashed: false)
    public static let hide: UIImage? = generateEyeImage(isSlashed: true)
}

private func generateEyeImage(isSlashed: Bool) -> UIImage? {
    return generateImage(CGSize(width: 24.0, height: 17.0), rotatedContext: { size, context in
        context.clear(CGRect(origin: CGPoint(), size: size))
        context.setStrokeColor(UIColor.white.cgColor)
        context.setLineWidth(1.6)
        context.setLineCap(.round)
        context.setLineJoin(.round)
        
        context.move(to: CGPoint(x: 1.5, y: 8.5))
        context.addCurve(to: CGPoint(x: 12.0, y: 1.5), control1: CGPoint(x: 3.9, y: 4.0), control2: CGPoint(x: 7.6, y: 1.5))
        context.addCurve(to: CGPoint(x: 22.5, y: 8.5), control1: CGPoint(x: 16.4, y: 1.5), control2: CGPoint(x: 20.1, y: 4.0))
        context.addCurve(to: CGPoint(x: 12.0, y: 15.5), control1: CGPoint(x: 20.1, y: 13.0), control2: CGPoint(x: 16.4, y: 15.5))
        context.addCurve(to: CGPoint(x: 1.5, y: 8.5), control1: CGPoint(x: 7.6, y: 15.5), control2: CGPoint(x: 3.9, y: 13.0))
        context.closePath()
        context.strokePath()
        context.strokeEllipse(in: CGRect(x: 8.7, y: 5.2, width: 6.6, height: 6.6))
        
        if isSlashed {
            context.move(to: CGPoint(x: 4.8, y: 0.8))
            context.addLine(to: CGPoint(x: 19.2, y: 16.2))
            context.strokePath()
        }
    })
}
