import Foundation
import UIKit
import PhotosUI
import Network
import AsyncDisplayKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import UndoUI
import SGSimpleSettings
import SGStrings

private enum AyuCustomIconFill: Int, CaseIterable {
    case blur = 0
    case ayu = 1
    case black = 2
    case white = 3
}

private struct AyuCustomIconState: Codable, Equatable {
    var zoom: CGFloat = 1.0
    var offsetX: CGFloat = 0.0
    var offsetY: CGFloat = 0.0
    var fill: Int = 0
    var mark: Bool = false
    var label: String = "AyuGram"
}

private enum AyuCustomIconStorage {
    static var directory: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let url = base.appendingPathComponent("AyuCustomIcon", isDirectory: true)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    static var photoURL: URL {
        return self.directory.appendingPathComponent("photo.jpg")
    }

    static var stateURL: URL {
        return self.directory.appendingPathComponent("state.json")
    }

    static func load() -> (UIImage?, AyuCustomIconState) {
        let image = (try? Data(contentsOf: self.photoURL)).flatMap { UIImage(data: $0) }
        let state = (try? Data(contentsOf: self.stateURL)).flatMap { try? JSONDecoder().decode(AyuCustomIconState.self, from: $0) } ?? AyuCustomIconState()
        return (image, state)
    }

    static func save(image: UIImage?, state: AyuCustomIconState) {
        if let image, let data = image.jpegData(compressionQuality: 0.9) {
            try? data.write(to: self.photoURL, options: .atomic)
        }
        if let data = try? JSONEncoder().encode(state) {
            try? data.write(to: self.stateURL, options: .atomic)
        }
    }
}

private func ayuCustomIconNormalized(_ image: UIImage, maxSide: CGFloat) -> UIImage {
    let scale = min(1.0, maxSide / max(image.size.width, image.size.height))
    let size = CGSize(width: max(1.0, floor(image.size.width * scale)), height: max(1.0, floor(image.size.height * scale)))
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1.0
    format.opaque = true
    return UIGraphicsImageRenderer(size: size, format: format).image { _ in
        image.draw(in: CGRect(origin: .zero, size: size))
    }
}

private func ayuCustomIconBlurred(_ image: UIImage) -> UIImage? {
    guard let input = CIImage(image: ayuCustomIconNormalized(image, maxSide: 160.0)) else {
        return nil
    }
    let clamped = input.clampedToExtent()
    guard let filter = CIFilter(name: "CIGaussianBlur") else {
        return nil
    }
    filter.setValue(clamped, forKey: kCIInputImageKey)
    filter.setValue(14.0, forKey: kCIInputRadiusKey)
    guard let output = filter.outputImage?.cropped(to: input.extent) else {
        return nil
    }
    let context = CIContext(options: nil)
    guard let cgImage = context.createCGImage(output, from: input.extent) else {
        return nil
    }
    return UIImage(cgImage: cgImage)
}

private func ayuCustomIconRender(photo: UIImage?, blurred: UIImage?, state: AyuCustomIconState, side: CGFloat) -> UIImage {
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1.0
    format.opaque = true
    let rect = CGRect(x: 0.0, y: 0.0, width: side, height: side)
    return UIGraphicsImageRenderer(size: rect.size, format: format).image { _ in
        switch AyuCustomIconFill(rawValue: state.fill) ?? .blur {
        case .blur:
            UIColor(red: 0.17, green: 0.13, blue: 0.25, alpha: 1.0).setFill()
            UIRectFill(rect)
            if let blurred {
                let aspect = max(side / blurred.size.width, side / blurred.size.height)
                let size = CGSize(width: blurred.size.width * aspect, height: blurred.size.height * aspect)
                blurred.draw(in: CGRect(x: (side - size.width) / 2.0, y: (side - size.height) / 2.0, width: size.width, height: size.height))
                UIColor(white: 0.0, alpha: 0.12).setFill()
                UIRectFillUsingBlendMode(rect, .normal)
            }
        case .ayu:
            ayuDrawAppIcon(rect, cornerRadius: 0.0)
        case .black:
            UIColor.black.setFill()
            UIRectFill(rect)
        case .white:
            UIColor.white.setFill()
            UIRectFill(rect)
        }
        if let photo {
            let base = max(side / photo.size.width, side / photo.size.height)
            let factor = base * state.zoom
            let size = CGSize(width: photo.size.width * factor, height: photo.size.height * factor)
            let origin = CGPoint(x: (side - size.width) / 2.0 + state.offsetX * side, y: (side - size.height) / 2.0 + state.offsetY * side)
            photo.draw(in: CGRect(origin: origin, size: size))
        }
        if state.mark {
            let markSide = side * 0.34
            let markRect = CGRect(x: side - markSide - side * 0.07, y: side - markSide - side * 0.07, width: markSide, height: markSide)
            if let context = UIGraphicsGetCurrentContext() {
                context.saveGState()
                context.setShadow(offset: .zero, blur: side * 0.03, color: UIColor(white: 0.0, alpha: 0.45).cgColor)
                ayuDrawAppIcon(markRect, cornerRadius: markSide * 0.24)
                context.restoreGState()
            }
        }
    }
}

private func ayuCustomIconProfile(icon: UIImage, label: String) -> Data? {
    guard let png = icon.pngData() else {
        return nil
    }
    let clip: [String: Any] = [
        "PayloadType": "com.apple.webClip.managed",
        "PayloadVersion": 1,
        "PayloadIdentifier": "app.ayugram.customicon.clip",
        "PayloadUUID": UUID().uuidString,
        "PayloadDisplayName": label,
        "Label": label,
        "URL": "ayugram://open",
        "Icon": png,
        "IsRemovable": true,
        "FullScreen": false,
        "Precomposed": true,
        "IgnoreManifestScope": true
    ]
    let profile: [String: Any] = [
        "PayloadType": "Configuration",
        "PayloadVersion": 1,
        "PayloadIdentifier": "app.ayugram.customicon",
        "PayloadUUID": UUID().uuidString,
        "PayloadDisplayName": label,
        "PayloadDescription": "AyuGram",
        "PayloadOrganization": "AyuGram",
        "PayloadRemovalDisallowed": false,
        "PayloadContent": [clip]
    ]
    return try? PropertyListSerialization.data(fromPropertyList: profile, format: .xml, options: 0)
}

private final class AyuCustomIconServer {
    private let payload: Data
    private let queue = DispatchQueue(label: "ayugram.customicon.server")
    private var listener: NWListener?
    private var connections: [NWConnection] = []
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid
    private var stopWork: DispatchWorkItem?

    init(payload: Data) {
        self.payload = payload
    }

    func start(ready: @escaping (UInt16?) -> Void) {
        let parameters = NWParameters.tcp
        parameters.requiredInterfaceType = .loopback
        parameters.allowLocalEndpointReuse = true
        guard let listener = try? NWListener(using: parameters, on: .any) else {
            ready(nil)
            return
        }
        self.listener = listener
        var reported = false
        listener.stateUpdateHandler = { [weak self, weak listener] state in
            switch state {
            case .ready:
                if !reported {
                    reported = true
                    let port = listener?.port?.rawValue
                    DispatchQueue.main.async {
                        ready(port)
                    }
                }
            case .failed, .cancelled:
                if !reported {
                    reported = true
                    DispatchQueue.main.async {
                        ready(nil)
                    }
                }
                self?.queue.async {
                    self?.connections.removeAll()
                }
            default:
                break
            }
        }
        listener.newConnectionHandler = { [weak self] connection in
            self?.accept(connection)
        }
        listener.start(queue: self.queue)
        DispatchQueue.main.async {
            self.backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "AyuCustomIcon") { [weak self] in
                self?.stop()
            }
        }
        self.scheduleStop(after: 180.0)
    }

    private func scheduleStop(after delay: Double) {
        self.stopWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            self?.stop()
        }
        self.stopWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    private func accept(_ connection: NWConnection) {
        self.connections.append(connection)
        connection.start(queue: self.queue)
        self.receive(connection, buffer: Data())
    }

    private func receive(_ connection: NWConnection, buffer: Data) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 16384) { [weak self] data, _, isComplete, error in
            guard let self else {
                connection.cancel()
                return
            }
            var current = buffer
            if let data {
                current.append(data)
            }
            if current.range(of: Data("\r\n\r\n".utf8)) != nil {
                self.respond(connection, request: current)
            } else if isComplete || error != nil || current.count > 65536 {
                connection.cancel()
            } else {
                self.receive(connection, buffer: current)
            }
        }
    }

    private func respond(_ connection: NWConnection, request: Data) {
        let line = String(data: request.prefix(256), encoding: .utf8)?.components(separatedBy: "\r\n").first ?? ""
        let isHead = line.hasPrefix("HEAD ")
        var header = "HTTP/1.1 200 OK\r\n"
        header += "Content-Type: application/x-apple-aspen-config\r\n"
        header += "Content-Disposition: attachment; filename=\"AyuGram.mobileconfig\"\r\n"
        header += "Cache-Control: no-store\r\n"
        header += "Content-Length: \(self.payload.count)\r\n"
        header += "Connection: close\r\n\r\n"
        var response = Data(header.utf8)
        if !isHead {
            response.append(self.payload)
        }
        connection.send(content: response, completion: .contentProcessed { _ in
            connection.cancel()
        })
        if !isHead {
            DispatchQueue.main.async {
                self.scheduleStop(after: 30.0)
            }
        }
    }

    func stop() {
        self.stopWork?.cancel()
        self.stopWork = nil
        self.listener?.cancel()
        self.listener = nil
        self.queue.async {
            for connection in self.connections {
                connection.cancel()
            }
            self.connections.removeAll()
        }
        if self.backgroundTask != .invalid {
            let task = self.backgroundTask
            self.backgroundTask = .invalid
            UIApplication.shared.endBackgroundTask(task)
        }
    }
}

private final class AyuCustomIconView: UIView, UIGestureRecognizerDelegate, UITextFieldDelegate {
    private var ayuLastTouchX: CGFloat = 0.0

    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {
        self.ayuLastTouchX = self.convert(point, to: nil).x
        return super.hitTest(point, with: event)
    }

    private func ayuInstallEdgeSwipe() {
        self.disablesInteractiveTransitionGestureRecognizerNow = { [weak self] in
            guard let self else {
                return false
            }
            return self.ayuLastTouchX > 28.0
        }
    }

    private let theme: PresentationTheme
    private let locale: String
    private let scroll = UIScrollView()
    private let stack = UIStackView()
    private let previewContainer = UIView()
    private let previewImageView = UIImageView()
    private let homeLabel = UILabel()
    private let placeholder = UILabel()
    private let fillControl: UISegmentedControl
    private let markSwitch = UISwitch()
    private let labelField = UITextField()
    private let zoomSlider = UISlider()

    var photo: UIImage?
    private var blurred: UIImage?
    var state: AyuCustomIconState
    private var savedState: AyuCustomIconState
    private var photoChanged = false
    private var panStart: CGPoint = .zero
    private var pinchStart: CGFloat = 1.0

    var present: ((UIViewController) -> Void)?
    var toast: ((String) -> Void)?
    var install: (() -> Void)?
    var share: (() -> Void)?

    var isDirty: Bool {
        return self.photoChanged || self.state != self.savedState
    }

    init(theme: PresentationTheme, locale: String) {
        self.theme = theme
        self.locale = locale
        let loaded = AyuCustomIconStorage.load()
        self.photo = loaded.0
        self.state = loaded.1
        self.savedState = loaded.1
        self.fillControl = UISegmentedControl(items: [
            i18n("Ayu.CustomIcon.FillBlur", locale),
            i18n("Ayu.CustomIcon.FillAyu", locale),
            i18n("Ayu.CustomIcon.FillBlack", locale),
            i18n("Ayu.CustomIcon.FillWhite", locale)
        ])
        super.init(frame: .zero)
        self.ayuInstallEdgeSwipe()
        if let photo = self.photo {
            self.blurred = ayuCustomIconBlurred(photo)
        }
        self.build()
        self.refresh()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func L(_ key: String) -> String {
        return i18n("Ayu.CustomIcon." + key, self.locale)
    }

    private func build() {
        let list = self.theme.list
        self.scroll.alwaysBounceVertical = true
        self.scroll.keyboardDismissMode = .interactive
        self.scroll.translatesAutoresizingMaskIntoConstraints = false
        self.addSubview(self.scroll)
        self.stack.axis = .vertical
        self.stack.spacing = 14.0
        self.stack.translatesAutoresizingMaskIntoConstraints = false
        self.scroll.addSubview(self.stack)
        NSLayoutConstraint.activate([
            self.scroll.leadingAnchor.constraint(equalTo: self.leadingAnchor),
            self.scroll.trailingAnchor.constraint(equalTo: self.trailingAnchor),
            self.scroll.topAnchor.constraint(equalTo: self.topAnchor),
            self.scroll.bottomAnchor.constraint(equalTo: self.bottomAnchor),
            self.stack.leadingAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.leadingAnchor, constant: 16.0),
            self.stack.trailingAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.trailingAnchor, constant: -16.0),
            self.stack.topAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.topAnchor, constant: 20.0),
            self.stack.bottomAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.bottomAnchor, constant: -32.0),
            self.stack.widthAnchor.constraint(equalTo: self.scroll.frameLayoutGuide.widthAnchor, constant: -32.0)
        ])

        let previewWrap = UIView()
        previewWrap.translatesAutoresizingMaskIntoConstraints = false
        self.previewContainer.translatesAutoresizingMaskIntoConstraints = false
        self.previewContainer.layer.cornerRadius = 40.0
        self.previewContainer.layer.cornerCurve = .continuous
        self.previewContainer.clipsToBounds = true
        self.previewContainer.backgroundColor = list.itemBlocksBackgroundColor
        self.previewImageView.translatesAutoresizingMaskIntoConstraints = false
        self.previewImageView.contentMode = .scaleAspectFill
        self.previewContainer.addSubview(self.previewImageView)
        self.placeholder.translatesAutoresizingMaskIntoConstraints = false
        self.placeholder.text = self.L("Placeholder")
        self.placeholder.numberOfLines = 0
        self.placeholder.textAlignment = .center
        self.placeholder.font = ayuUIFont(13.0, .medium)
        self.placeholder.textColor = UIColor(white: 1.0, alpha: 0.9)
        self.previewContainer.addSubview(self.placeholder)
        previewWrap.addSubview(self.previewContainer)
        self.homeLabel.translatesAutoresizingMaskIntoConstraints = false
        self.homeLabel.font = ayuUIFont(13.0, .regular)
        self.homeLabel.textColor = list.itemPrimaryTextColor
        self.homeLabel.textAlignment = .center
        previewWrap.addSubview(self.homeLabel)
        NSLayoutConstraint.activate([
            self.previewContainer.widthAnchor.constraint(equalToConstant: 180.0),
            self.previewContainer.heightAnchor.constraint(equalToConstant: 180.0),
            self.previewContainer.centerXAnchor.constraint(equalTo: previewWrap.centerXAnchor),
            self.previewContainer.topAnchor.constraint(equalTo: previewWrap.topAnchor),
            self.previewImageView.leadingAnchor.constraint(equalTo: self.previewContainer.leadingAnchor),
            self.previewImageView.trailingAnchor.constraint(equalTo: self.previewContainer.trailingAnchor),
            self.previewImageView.topAnchor.constraint(equalTo: self.previewContainer.topAnchor),
            self.previewImageView.bottomAnchor.constraint(equalTo: self.previewContainer.bottomAnchor),
            self.placeholder.leadingAnchor.constraint(equalTo: self.previewContainer.leadingAnchor, constant: 16.0),
            self.placeholder.trailingAnchor.constraint(equalTo: self.previewContainer.trailingAnchor, constant: -16.0),
            self.placeholder.bottomAnchor.constraint(equalTo: self.previewContainer.bottomAnchor, constant: -14.0),
            self.homeLabel.topAnchor.constraint(equalTo: self.previewContainer.bottomAnchor, constant: 8.0),
            self.homeLabel.centerXAnchor.constraint(equalTo: previewWrap.centerXAnchor),
            self.homeLabel.widthAnchor.constraint(lessThanOrEqualTo: previewWrap.widthAnchor),
            self.homeLabel.bottomAnchor.constraint(equalTo: previewWrap.bottomAnchor)
        ])
        let pan = UIPanGestureRecognizer(target: self, action: #selector(self.handlePan(_:)))
        pan.delegate = self
        let pinch = UIPinchGestureRecognizer(target: self, action: #selector(self.handlePinch(_:)))
        pinch.delegate = self
        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(self.handleDoubleTap))
        doubleTap.numberOfTapsRequired = 2
        self.previewContainer.addGestureRecognizer(pan)
        self.previewContainer.addGestureRecognizer(pinch)
        self.previewContainer.addGestureRecognizer(doubleTap)
        self.stack.addArrangedSubview(previewWrap)

        let hint = self.caption(self.L("Gestures"))
        hint.textAlignment = .center
        self.stack.addArrangedSubview(hint)

        self.stack.addArrangedSubview(self.button(self.L("ChoosePhoto"), symbol: "photo.on.rectangle", prominent: false, action: #selector(self.choosePhoto)))

        let card = self.card()
        let cardStack = UIStackView()
        cardStack.axis = .vertical
        cardStack.spacing = 12.0
        cardStack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(cardStack)
        NSLayoutConstraint.activate([
            cardStack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 14.0),
            cardStack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -14.0),
            cardStack.topAnchor.constraint(equalTo: card.topAnchor, constant: 12.0),
            cardStack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -12.0)
        ])
        cardStack.addArrangedSubview(self.rowTitle(self.L("Background")))
        ayuStyleSegmented(self.fillControl)
        self.fillControl.addTarget(self, action: #selector(self.fillChanged), for: .valueChanged)
        cardStack.addArrangedSubview(self.fillControl)
        cardStack.addArrangedSubview(self.rowTitle(self.L("Zoom")))
        self.zoomSlider.minimumValue = 0.4
        self.zoomSlider.maximumValue = 4.0
        self.zoomSlider.minimumTrackTintColor = list.itemAccentColor
        self.zoomSlider.addTarget(self, action: #selector(self.zoomChanged), for: .valueChanged)
        cardStack.addArrangedSubview(self.zoomSlider)
        let markRow = UIStackView()
        markRow.axis = .horizontal
        markRow.alignment = .center
        let markTitle = self.rowTitle(self.L("Mark"))
        markRow.addArrangedSubview(markTitle)
        self.markSwitch.onTintColor = list.itemSwitchColors.positiveColor
        self.markSwitch.addTarget(self, action: #selector(self.markChanged), for: .valueChanged)
        markRow.addArrangedSubview(self.markSwitch)
        cardStack.addArrangedSubview(markRow)
        cardStack.addArrangedSubview(self.rowTitle(self.L("Name")))
        self.labelField.borderStyle = .none
        self.labelField.backgroundColor = list.blocksBackgroundColor
        self.labelField.layer.cornerRadius = 10.0
        self.labelField.layer.cornerCurve = .continuous
        self.labelField.textColor = list.itemPrimaryTextColor
        self.labelField.font = ayuUIFont(16.0)
        self.labelField.returnKeyType = .done
        self.labelField.clearButtonMode = .whileEditing
        self.labelField.delegate = self
        self.labelField.leftView = UIView(frame: CGRect(x: 0.0, y: 0.0, width: 10.0, height: 10.0))
        self.labelField.leftViewMode = .always
        self.labelField.attributedPlaceholder = NSAttributedString(string: "AyuGram", attributes: [.foregroundColor: list.itemPlaceholderTextColor])
        self.labelField.heightAnchor.constraint(equalToConstant: 40.0).isActive = true
        self.labelField.addTarget(self, action: #selector(self.labelChanged), for: .editingChanged)
        cardStack.addArrangedSubview(self.labelField)
        self.stack.addArrangedSubview(card)

        self.stack.addArrangedSubview(self.button(self.L("Install"), symbol: "plus.app.fill", prominent: true, action: #selector(self.installPressed)))
        self.stack.addArrangedSubview(self.button(self.L("Share"), symbol: "square.and.arrow.up", prominent: false, action: #selector(self.sharePressed)))
        self.stack.addArrangedSubview(self.caption(self.L("Info")))
    }

    private func card() -> UIView {
        let view = UIView()
        view.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        view.layer.cornerRadius = 14.0
        view.layer.cornerCurve = .continuous
        return view
    }

    private func rowTitle(_ text: String) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = ayuUIFont(15.0, .semibold)
        label.textColor = self.theme.list.itemPrimaryTextColor
        return label
    }

    private func caption(_ text: String) -> UILabel {
        let label = UILabel()
        label.text = text
        label.numberOfLines = 0
        label.font = ayuUIFont(13.0)
        label.textColor = self.theme.list.freeTextColor
        return label
    }

    private func button(_ title: String, symbol: String, prominent: Bool, action: Selector) -> UIButton {
        var configuration = prominent ? UIButton.Configuration.filled() : UIButton.Configuration.tinted()
        configuration.title = title
        configuration.image = UIImage(systemName: symbol)
        configuration.imagePadding = 8.0
        configuration.cornerStyle = .large
        configuration.baseBackgroundColor = self.theme.list.itemAccentColor
        configuration.baseForegroundColor = prominent ? .white : self.theme.list.itemAccentColor
        configuration.contentInsets = NSDirectionalEdgeInsets(top: 13.0, leading: 16.0, bottom: 13.0, trailing: 16.0)
        ayuButtonFont(&configuration, size: 17.0)
        let button = UIButton(configuration: configuration)
        button.addTarget(self, action: action, for: .touchUpInside)
        return button
    }

    func renderIcon(side: CGFloat) -> UIImage {
        return ayuCustomIconRender(photo: self.photo, blurred: self.blurred, state: self.state, side: side)
    }

    var labelText: String {
        let trimmed = self.state.label.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? "AyuGram" : trimmed
    }

    private func refresh() {
        self.previewImageView.image = self.renderIcon(side: 360.0)
        self.placeholder.isHidden = self.photo != nil
        self.homeLabel.text = self.labelText
        self.fillControl.selectedSegmentIndex = self.state.fill
        self.markSwitch.isOn = self.state.mark
        self.zoomSlider.value = Float(self.state.zoom)
        if self.labelField.text != self.state.label {
            self.labelField.text = self.state.label
        }
    }

    func save() {
        AyuCustomIconStorage.save(image: self.photoChanged ? self.photo : nil, state: self.state)
        self.savedState = self.state
        self.photoChanged = false
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        return true
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        textField.resignFirstResponder()
        return true
    }

    func textField(_ textField: UITextField, shouldChangeCharactersIn range: NSRange, replacementString string: String) -> Bool {
        let current = (textField.text ?? "") as NSString
        return current.replacingCharacters(in: range, with: string).count <= 32
    }

    @objc private func handlePan(_ gesture: UIPanGestureRecognizer) {
        guard self.photo != nil else {
            return
        }
        switch gesture.state {
        case .began:
            self.panStart = CGPoint(x: self.state.offsetX, y: self.state.offsetY)
        case .changed:
            let translation = gesture.translation(in: self.previewContainer)
            let side = max(1.0, self.previewContainer.bounds.width)
            self.state.offsetX = max(-1.5, min(1.5, self.panStart.x + translation.x / side))
            self.state.offsetY = max(-1.5, min(1.5, self.panStart.y + translation.y / side))
            self.refresh()
        default:
            break
        }
    }

    @objc private func handlePinch(_ gesture: UIPinchGestureRecognizer) {
        guard self.photo != nil else {
            return
        }
        switch gesture.state {
        case .began:
            self.pinchStart = self.state.zoom
        case .changed:
            self.state.zoom = max(0.4, min(4.0, self.pinchStart * gesture.scale))
            self.refresh()
        default:
            break
        }
    }

    @objc private func handleDoubleTap() {
        self.state.zoom = 1.0
        self.state.offsetX = 0.0
        self.state.offsetY = 0.0
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        self.refresh()
    }

    @objc private func fillChanged() {
        self.state.fill = self.fillControl.selectedSegmentIndex
        self.refresh()
    }

    @objc private func zoomChanged() {
        self.state.zoom = CGFloat(self.zoomSlider.value)
        self.refresh()
    }

    @objc private func markChanged() {
        self.state.mark = self.markSwitch.isOn
        self.refresh()
    }

    @objc private func labelChanged() {
        self.state.label = self.labelField.text ?? ""
        self.homeLabel.text = self.labelText
    }

    @objc private func choosePhoto() {
        var configuration = PHPickerConfiguration()
        configuration.filter = .images
        configuration.selectionLimit = 1
        let picker = PHPickerViewController(configuration: configuration)
        picker.delegate = self.pickerDelegate
        self.present?(picker)
    }

    @objc private func installPressed() {
        self.endEditing(true)
        self.install?()
    }

    @objc private func sharePressed() {
        self.endEditing(true)
        self.share?()
    }

    private lazy var pickerDelegate: AyuCustomIconPickerDelegate = AyuCustomIconPickerDelegate { [weak self] image in
        guard let self, let image else {
            return
        }
        let normalized = ayuCustomIconNormalized(image, maxSide: 1600.0)
        self.photo = normalized
        self.blurred = ayuCustomIconBlurred(normalized)
        self.photoChanged = true
        self.state.zoom = 1.0
        self.state.offsetX = 0.0
        self.state.offsetY = 0.0
        if self.state.fill == AyuCustomIconFill.ayu.rawValue {
            self.state.fill = AyuCustomIconFill.blur.rawValue
        }
        self.refresh()
    }
}

private final class AyuCustomIconPickerDelegate: NSObject, PHPickerViewControllerDelegate {
    private let completion: (UIImage?) -> Void

    init(completion: @escaping (UIImage?) -> Void) {
        self.completion = completion
    }

    func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
        picker.dismiss(animated: true, completion: nil)
        guard let provider = results.first?.itemProvider, provider.canLoadObject(ofClass: UIImage.self) else {
            return
        }
        let completion = self.completion
        provider.loadObject(ofClass: UIImage.self) { object, _ in
            let image = object as? UIImage
            DispatchQueue.main.async {
                completion(image)
            }
        }
    }
}

final class AyuCustomIconController: ViewController {
    private let context: AccountContext
    private let presentationData: PresentationData
    private let editor: AyuCustomIconView
    private var server: AyuCustomIconServer?

    init(context: AccountContext) {
        self.context = context
        self.presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let locale = self.presentationData.strings.baseLanguageCode
        self.editor = AyuCustomIconView(theme: self.presentationData.theme, locale: locale)
        super.init(navigationBarPresentationData: NavigationBarPresentationData(presentationData: self.presentationData))
        self.title = i18n("Ayu.CustomIcon.Title", locale)
        self.statusBar.statusBarStyle = self.presentationData.theme.rootController.statusBarStyle.style
        self.navigationItem.backBarButtonItem = UIBarButtonItem(title: self.presentationData.strings.Common_Back, style: .plain, target: nil, action: nil)
        self.navigationItem.setRightBarButton(UIBarButtonItem(title: self.presentationData.strings.Common_Save, style: .done, target: self, action: #selector(self.savePressed)), animated: false)
        self.editor.present = { [weak self] controller in
            self?.present(controller, animated: true, completion: nil)
        }
        self.editor.toast = { [weak self] text in
            self?.showToast(text)
        }
        self.editor.install = { [weak self] in
            self?.installProfile()
        }
        self.editor.share = { [weak self] in
            self?.shareProfile()
        }
        self.attemptNavigation = { [weak self] proceed in
            guard let self, self.editor.isDirty else {
                return true
            }
            let strings = self.presentationData.strings
            self.present(textAlertController(context: self.context, title: nil, text: i18n("Ayu.CustomIcon.ExitText", locale), actions: [
                TextAlertAction(type: .defaultAction, title: strings.Common_Save, action: { [weak self] in
                    self?.editor.save()
                    proceed()
                }),
                TextAlertAction(type: .destructiveAction, title: i18n("Ayu.CustomIcon.Discard", locale), action: {
                    proceed()
                }),
                TextAlertAction(type: .genericAction, title: strings.Common_Cancel, action: {})
            ], actionLayout: .vertical), in: .window(.root))
            return false
        }
    }

    required init(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.server?.stop()
    }

    private func showToast(_ text: String) {
        guard !text.isEmpty else {
            return
        }
        self.present(UndoOverlayController(presentationData: self.presentationData, content: .info(title: nil, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }), in: .current)
    }

    private func makeProfile() -> Data? {
        let locale = self.presentationData.strings.baseLanguageCode
        if self.editor.photo == nil && self.editor.state.fill != 1 {
            self.showToast(i18n("Ayu.CustomIcon.NoPhoto", locale))
            return nil
        }
        self.editor.save()
        guard let data = ayuCustomIconProfile(icon: self.editor.renderIcon(side: 512.0), label: self.editor.labelText) else {
            self.showToast(i18n("Ayu.CustomIcon.Failed", locale))
            return nil
        }
        return data
    }

    private func installProfile() {
        guard let data = self.makeProfile() else {
            return
        }
        let locale = self.presentationData.strings.baseLanguageCode
        self.server?.stop()
        self.server = nil
        if let dataURL = URL(string: "data:application/x-apple-aspen-config;base64," + data.base64EncodedString()) {
            UIApplication.shared.open(dataURL, options: [:]) { [weak self] opened in
                if !opened {
                    self?.installProfileViaServer(data, locale: locale)
                }
            }
        } else {
            self.installProfileViaServer(data, locale: locale)
        }
    }

    private func installProfileViaServer(_ data: Data, locale: String) {
        let server = AyuCustomIconServer(payload: data)
        self.server = server
        server.start { [weak self] port in
            guard let self else {
                return
            }
            guard let port, let url = URL(string: "http://127.0.0.1:\(port)/AyuGram.mobileconfig") else {
                self.showToast(i18n("Ayu.CustomIcon.Failed", locale))
                return
            }
            UIApplication.shared.open(url, options: [:]) { [weak self] opened in
                if !opened {
                    self?.showToast(i18n("Ayu.CustomIcon.Failed", locale))
                }
            }
        }
    }

    private func shareProfile() {
        guard let data = self.makeProfile() else {
            return
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("AyuGram.mobileconfig")
        do {
            try data.write(to: url, options: .atomic)
        } catch {
            self.showToast(i18n("Ayu.CustomIcon.Failed", self.presentationData.strings.baseLanguageCode))
            return
        }
        let controller = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        if let popover = controller.popoverPresentationController {
            popover.sourceView = self.view
            popover.sourceRect = CGRect(x: self.view.bounds.midX, y: self.view.bounds.midY, width: 1.0, height: 1.0)
        }
        self.present(controller, animated: true, completion: nil)
    }

    @objc private func savePressed() {
        self.view.endEditing(true)
        self.editor.save()
        self.showToast(i18n("Ayu.CustomIcon.Saved", self.presentationData.strings.baseLanguageCode))
    }

    override func loadDisplayNode() {
        self.displayNode = ASDisplayNode()
        self.displayNode.backgroundColor = self.presentationData.theme.list.blocksBackgroundColor
        self.displayNodeDidLoad()
        self.displayNode.view.addSubview(self.editor)
    }

    override func containerLayoutUpdated(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        super.containerLayoutUpdated(layout, transition: transition)
        let top = self.navigationLayout(layout: layout).navigationFrame.maxY
        self.editor.frame = CGRect(x: 0.0, y: top, width: layout.size.width, height: max(0.0, layout.size.height - top))
    }
}

public func ayuGramCustomIconController(context: AccountContext) -> ViewController {
    return AyuCustomIconController(context: context)
}
