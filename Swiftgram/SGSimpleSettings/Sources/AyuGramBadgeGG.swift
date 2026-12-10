import Foundation
import ImageIO

public enum AyuBadgeGG {
    public static let fileExtension = "ggbadge"
    public static let canvasWidth: Double = 93.0
    public static let canvasHeight: Double = 22.0
    static let acceptedFormats: Set<String> = ["ggbadge", "badge", "gg-badge", "ghostgram-badge"]
    static let maxAssetBytes = 4 * 1024 * 1024
    static let weights = ["regular", "medium", "semibold", "bold", "heavy"]
    public static let serifFont = "design:serif"
    public static let monospacedFont = "design:monospaced"

    static func number(_ value: Any?) -> Double? {
        guard let number = value as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID() else {
            return nil
        }
        let result = number.doubleValue
        return result.isFinite ? result : nil
    }

    static func color(_ value: Any?) -> String? {
        if let object = value as? [String: Any] {
            return AyuBadgeGG.color(object["hex"] ?? object["_0"])
        }
        guard var hex = (value as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) else {
            return nil
        }
        if hex.hasPrefix("#") {
            hex.removeFirst()
        }
        if hex.count == 8 {
            hex = String(hex.prefix(6))
        }
        if hex.count == 3 {
            hex = hex.map { "\($0)\($0)" }.joined()
        }
        guard hex.count == 6, hex.allSatisfy({ $0.isHexDigit }) else {
            return nil
        }
        return hex.uppercased()
    }

    static func isSafeFileName(_ name: String) -> Bool {
        return !name.isEmpty && name.count <= 128 && !name.contains("/") && !name.contains("\\") && !name.contains("..")
    }

    static func pixelSize(_ data: Data) -> (width: Double, height: Double)? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any] else {
            return nil
        }
        guard let width = AyuBadgeGG.number(properties[kCGImagePropertyPixelWidth]), let height = AyuBadgeGG.number(properties[kCGImagePropertyPixelHeight]), width > 0.0, height > 0.0 else {
            return nil
        }
        let orientation = AyuBadgeGG.number(properties[kCGImagePropertyOrientation]) ?? 1.0
        if orientation >= 5.0 && orientation <= 8.0 {
            return (height, width)
        }
        return (width, height)
    }

    static func imageExtension(_ data: Data) -> String? {
        let bytes = [UInt8](data.prefix(4))
        if bytes.count >= 4 && bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47 {
            return "png"
        }
        if bytes.count >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF {
            return "jpg"
        }
        return nil
    }

    static func isPackage(_ root: [String: Any]) -> Bool {
        if let format = root["format"] as? String {
            return AyuBadgeGG.acceptedFormats.contains(format.lowercased())
        }
        let document = (root["document"] as? [String: Any]) ?? root
        guard let layers = document["layers"] as? [Any] else {
            return false
        }
        return layers.contains { item in
            guard let object = item as? [String: Any] else {
                return false
            }
            return object["content"] != nil || object["type"] != nil || object["offset"] != nil
        }
    }
}

extension AyuBadgeStore {
    func importGhostgram(_ root: [String: Any]) -> AyuBadgeDocument? {
        guard AyuBadgeGG.isPackage(root) else {
            return nil
        }
        let source = (root["document"] as? [String: Any]) ?? root
        guard let layerObjects = source["layers"] as? [Any] else {
            return nil
        }
        let canvasWidth = AyuBadgeGG.canvasWidth
        let canvasHeight = AyuBadgeGG.canvasHeight
        var document = AyuBadgeDocument(name: "")
        document.width = canvasWidth
        document.height = canvasHeight
        let name = ((source["name"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        document.name = String((name.isEmpty ? "Ghostgram" : name).prefix(40))
        let cornerRadius = AyuBadgeGG.number(source["cornerRadius"]) ?? canvasHeight / 2.0
        document.corner = min(1.0, max(0.0, cornerRadius / (canvasHeight / 2.0)))
        document.background = 0
        document.angle = 0.0
        if let background = source["background"] as? [String: Any] {
            if let solid = background["solid"], let hex = AyuBadgeGG.color(solid) {
                document.background = 1
                document.colors = [hex]
            } else if let gradient = background["gradient"] as? [String: Any], let from = AyuBadgeGG.color(gradient["from"] ?? gradient["_0"]), let to = AyuBadgeGG.color(gradient["to"] ?? gradient["_1"]) {
                document.background = 2
                document.colors = [from, to]
                document.angle = AyuBadgeGG.number(gradient["angle"] ?? gradient["_2"]) ?? 0.0
            }
        } else if let kind = source["background"] as? String {
            switch kind {
            case "solid":
                if let hex = AyuBadgeGG.color(source["solidColor"]) {
                    document.background = 1
                    document.colors = [hex]
                }
            case "gradient":
                if let from = AyuBadgeGG.color(source["gradientFrom"]), let to = AyuBadgeGG.color(source["gradientTo"]) {
                    document.background = 2
                    document.colors = [from, to]
                    document.angle = AyuBadgeGG.number(source["gradientAngle"]) ?? 0.0
                }
            default:
                break
            }
        }
        let encodedAssets = (root["assets"] as? [String: Any]) ?? [:]
        var storedAssets: [String: (file: String, width: Double, height: Double)] = [:]
        var layers: [AyuBadgeLayer] = []
        var pictures = 0
        for item in layerObjects {
            if layers.count >= AyuBadgeDocument.maxLayers {
                break
            }
            guard let object = item as? [String: Any] else {
                continue
            }
            var kind: String?
            var content: [String: Any] = object
            if let contentObject = object["content"] as? [String: Any] {
                if let text = contentObject["text"] as? [String: Any] {
                    kind = "text"
                    content = (text["_0"] as? [String: Any]) ?? text
                } else if let image = contentObject["image"] as? [String: Any] {
                    kind = "image"
                    content = (image["_0"] as? [String: Any]) ?? image
                }
            }
            if kind == nil {
                switch ((object["type"] as? String) ?? (object["kind"] as? String) ?? "").lowercased() {
                case "text", "label", "caption":
                    kind = "text"
                case "image", "photo", "picture":
                    kind = "image"
                default:
                    if object["fileName"] is String {
                        kind = "image"
                    } else if object["string"] is String || object["text"] is String {
                        kind = "text"
                    }
                }
            }
            var layer: AyuBadgeLayer
            switch kind {
            case "text":
                guard let string = (content["string"] as? String) ?? (content["text"] as? String) else {
                    continue
                }
                layer = AyuBadgeLayer(kind: .text)
                layer.text = String(string.prefix(64))
                layer.size = min(40.0, max(4.0, AyuBadgeGG.number(content["fontSize"]) ?? 12.0))
                let weight = ((content["weight"] as? String) ?? "bold").lowercased()
                layer.weight = AyuBadgeGG.weights.firstIndex(of: weight) ?? 3
                layer.color = AyuBadgeGG.color(content["color"]) ?? "FFFFFF"
                layer.tracking = AyuBadgeGG.number(content["tracking"]) ?? 0.0
                let strokePercent = AyuBadgeGG.number(content["strokeWidth"]) ?? 0.0
                layer.stroke = min(6.0, max(0.0, strokePercent * layer.size / 200.0))
                layer.strokeColor = AyuBadgeGG.color(content["strokeColor"]) ?? "000000"
                let isRounded = (content["isRounded"] as? Bool) ?? true
                let fontName = ((content["fontName"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                switch fontName {
                case "":
                    layer.font = isRounded ? "rounded" : ""
                case AyuBadgeGG.serifFont:
                    layer.font = "serif"
                case AyuBadgeGG.monospacedFont:
                    layer.font = "mono"
                default:
                    layer.font = String(fontName.prefix(64))
                }
            case "image":
                guard pictures < AyuBadgeDocument.maxPictures, let fileName = content["fileName"] as? String, AyuBadgeGG.isSafeFileName(fileName) else {
                    continue
                }
                var stored = storedAssets[fileName]
                if stored == nil {
                    guard let encoded = encodedAssets[fileName] as? String, let bytes = Data(base64Encoded: encoded, options: .ignoreUnknownCharacters), bytes.count <= AyuBadgeGG.maxAssetBytes, let ext = AyuBadgeGG.imageExtension(bytes), let size = AyuBadgeGG.pixelSize(bytes), let file = self.storeAsset(badge: document.id, data: bytes, ext: ext) else {
                        continue
                    }
                    stored = (file, size.width, size.height)
                    storedAssets[fileName] = stored
                }
                guard let asset = stored else {
                    continue
                }
                layer = AyuBadgeLayer(kind: .image)
                layer.file = asset.file
                let fitMode = ((content["fitMode"] as? String) ?? "fit").lowercased()
                let padding = max(0.0, AyuBadgeGG.number(content["padding"]) ?? 2.0)
                let side = max(8.0, canvasHeight - 5.0)
                let ours = min(side / asset.width, side / asset.height)
                let oursHeight = asset.height * ours
                let theirsHeight: Double
                switch fitMode {
                case "fill":
                    let cover = max(canvasWidth / asset.width, canvasHeight / asset.height)
                    theirsHeight = asset.height * cover
                case "manual":
                    theirsHeight = canvasHeight
                default:
                    let availableWidth = max(1.0, canvasWidth - padding * 2.0)
                    let availableHeight = max(1.0, canvasHeight - padding * 2.0)
                    theirsHeight = asset.height * min(availableWidth / asset.width, availableHeight / asset.height)
                }
                layer.fill = false
                layer.size = 12.0
                layer.scale = max(0.01, theirsHeight / max(1.0, oursHeight))
                let imageCorner = max(0.0, AyuBadgeGG.number(content["cornerRadius"]) ?? 0.0)
                layer.corner = min(0.5, imageCorner / max(1.0, min(asset.width * ours, oursHeight) * layer.scale))
                layer.tint = AyuBadgeGG.color(content["tint"]) ?? ""
                pictures += 1
            default:
                continue
            }
            if let offset = object["offset"] as? [Any], offset.count == 2 {
                layer.x = AyuBadgeGG.number(offset[0]) ?? 0.0
                layer.y = AyuBadgeGG.number(offset[1]) ?? 0.0
            } else if let offset = object["offset"] as? [String: Any] {
                layer.x = AyuBadgeGG.number(offset["x"]) ?? 0.0
                layer.y = AyuBadgeGG.number(offset["y"]) ?? 0.0
            } else {
                layer.x = AyuBadgeGG.number(object["offsetX"]) ?? 0.0
                layer.y = AyuBadgeGG.number(object["offsetY"]) ?? 0.0
            }
            layer.scale = min(8.0, max(0.05, layer.scale * min(20.0, max(0.01, AyuBadgeGG.number(object["scale"]) ?? 1.0))))
            layer.rotation = AyuBadgeGG.number(object["rotation"]) ?? 0.0
            layer.opacity = min(1.0, max(0.0, AyuBadgeGG.number(object["opacity"]) ?? 1.0))
            layer.hidden = (object["isHidden"] as? Bool) ?? false
            layers.append(layer)
        }
        guard !layers.isEmpty else {
            self.discardDraft(document, saved: nil)
            return nil
        }
        document.layers = layers
        return self.save(document)
    }

    public func ghostgramPackage(_ document: AyuBadgeDocument, renderedLayers: [String: (png: Data, height: Double)]) -> Data? {
        func colorObject(_ hex: String) -> [String: Any] {
            return ["hex": "#" + (AyuBadgeGG.color(hex) ?? "FFFFFF")]
        }
        var layers: [[String: Any]] = []
        var assets: [String: String] = [:]
        for layer in document.layers {
            var object: [String: Any] = [
                "id": layer.id.uppercased(),
                "offset": [layer.x, layer.y],
                "rotation": layer.rotation,
                "opacity": layer.opacity,
                "isHidden": layer.hidden
            ]
            if layer.kind == .text {
                var text: [String: Any] = [
                    "string": layer.text,
                    "fontSize": layer.size,
                    "weight": AyuBadgeGG.weights[max(0, min(AyuBadgeGG.weights.count - 1, layer.weight))],
                    "color": colorObject(layer.color),
                    "tracking": layer.tracking,
                    "strokeWidth": layer.size > 0.0 ? layer.stroke * 200.0 / layer.size : 0.0,
                    "strokeColor": colorObject(layer.strokeColor),
                    "isRounded": layer.font == "rounded"
                ]
                switch layer.font {
                case "", "rounded":
                    break
                case "serif":
                    text["fontName"] = AyuBadgeGG.serifFont
                case "mono":
                    text["fontName"] = AyuBadgeGG.monospacedFont
                case "custom":
                    let family = AyuGramPersonalization.shared.settings.customFontFamily
                    if !family.isEmpty {
                        text["fontName"] = family
                    }
                default:
                    text["fontName"] = layer.font
                }
                object["scale"] = layer.scale
                object["content"] = ["text": ["_0": text]]
            } else {
                guard let rendered = renderedLayers[layer.id], rendered.height > 0.0 else {
                    continue
                }
                let fileName = "layer-" + String(layers.count) + ".png"
                assets[fileName] = rendered.png.base64EncodedString()
                let image: [String: Any] = [
                    "fileName": fileName,
                    "fitMode": "manual",
                    "padding": 0.0,
                    "cornerRadius": 0.0
                ]
                object["scale"] = layer.scale * rendered.height / AyuBadgeGG.canvasHeight
                object["content"] = ["image": ["_0": image]]
            }
            layers.append(object)
        }
        guard !layers.isEmpty else {
            return nil
        }
        let background: [String: Any]
        switch document.background {
        case 1:
            background = ["solid": ["_0": colorObject(document.colors.first ?? "000000")]]
        case 2, 3:
            let from = document.colors.first ?? "000000"
            let to = document.colors.count > 1 ? document.colors[1] : from
            background = ["gradient": ["from": colorObject(from), "to": colorObject(to), "angle": document.background == 2 ? document.angle : 0.0]]
        default:
            background = ["transparent": [String: Any]()]
        }
        let now = ISO8601DateFormatter().string(from: Date())
        let documentObject: [String: Any] = [
            "id": "custom." + UUID().uuidString.lowercased(),
            "name": document.name,
            "background": background,
            "cornerRadius": max(0.0, min(1.0, document.corner)) * AyuBadgeGG.canvasHeight / 2.0,
            "layers": layers,
            "createdAt": now,
            "updatedAt": now
        ]
        let root: [String: Any] = [
            "format": AyuBadgeGG.fileExtension,
            "version": 1,
            "document": documentObject,
            "assets": assets
        ]
        guard JSONSerialization.isValidJSONObject(root) else {
            return nil
        }
        return try? JSONSerialization.data(withJSONObject: root, options: [.sortedKeys])
    }
}
