import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

struct AyuGramPluginStage: Equatable {
    enum Kind: String {
        case chat
        case profile
        case dialogs
        case settings
    }

    static let panelHeight: CGFloat = 51.0

    let kind: Kind
    let size: CGSize
    var status: CGFloat = 0.0
    var bar: CGFloat = 0.0
    var panel: CGFloat?
    var covered: CGFloat = 0.0
    var keyboard: CGFloat = 0.0
    var rows: [[[String]]]?

    init(kind: Kind, size: CGSize) {
        self.kind = kind
        self.size = size
    }

    var frame: CGRect {
        let limit: CGFloat
        if let panel = self.panel {
            limit = panel + AyuGramPluginStage.panelHeight
        } else {
            limit = self.size.height - self.covered
        }
        return CGRect(x: 0.0, y: 0.0, width: self.size.width, height: max(0.0, min(self.size.height, limit)))
    }

    var payload: [String: Any] {
        let frame = self.frame
        var result: [String: Any] = [
            "size": [Double(self.size.width), Double(self.size.height)],
            "area": [Double(frame.width), Double(frame.height)],
            "status": Double(self.status),
            "bar": Double(self.bar),
            "covered": Double(self.covered),
            "keyboard": Double(self.keyboard)
        ]
        if let panel = self.panel {
            result["panel"] = Double(panel)
        }
        if let rows = self.rows {
            result["rows"] = rows
        }
        return result
    }
}
