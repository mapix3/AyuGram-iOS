import Foundation
import UIKit
import PhotosUI
import UniformTypeIdentifiers
import AsyncDisplayKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import UndoUI
import SGSimpleSettings
import SGStrings

private final class AyuStudioAction: NSObject {
    let handler: (Any) -> Void

    init(_ handler: @escaping (Any) -> Void) {
        self.handler = handler
    }

    @objc func run(_ sender: Any) {
        self.handler(sender)
    }
}

private final class AyuStudioTicker: NSObject {
    weak var view: AyuBadgeStudioView?

    @objc func tick(_ link: CADisplayLink) {
        self.view?.tick(link)
    }
}

private let ayuStudioPalette: [String] = ["FFFFFF", "000000", "8E61F2", "D4C2FF", "FF4D6D", "FF7A00", "FFD60A", "FFE7A0", "C9971C", "2ECC71", "00B4D8", "7DF9FF", "3A86FF", "FF006E", "FF2BD6", "30264A", "5B3FA8", "0B3D91", "101018"]

private let ayuStudioSymbols: [String] = ["sparkles", "star.fill", "heart.fill", "flame.fill", "bolt.fill", "crown.fill", "moon.stars.fill", "sun.max.fill", "snowflake", "leaf.fill", "pawprint.fill", "gamecontroller.fill", "music.note", "headphones", "airplane", "paperplane.fill", "eye.fill", "theatermasks.fill", "wand.and.stars", "diamond.fill", "shield.fill", "checkmark.seal.fill", "hare.fill", "tortoise.fill", "ant.fill", "ladybug.fill", "fish.fill", "drop.fill", "cloud.fill", "atom", "infinity", "hand.peace.fill", "gift.fill", "balloon.2.fill", "party.popper.fill", "camera.fill", "lock.fill", "globe", "cpu", "terminal.fill"]

final class AyuBadgeStudioView: UIView, UIGestureRecognizerDelegate, PHPickerViewControllerDelegate, UIColorPickerViewControllerDelegate, UIDocumentPickerDelegate, UITextFieldDelegate {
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

    private(set) var document: AyuBadgeDocument
    private var saved: AyuBadgeDocument?
    private var initial: AyuBadgeDocument
    private var selectedId: String?
    private var undoStack: [AyuBadgeDocument] = []
    private var redoStack: [AyuBadgeDocument] = []
    private var showCutout = true
    private var playing = true
    private var phase: CGFloat = 0.0
    private var lastTick: CFTimeInterval = 0.0
    private var displayLink: CADisplayLink?
    private let ticker = AyuStudioTicker()
    private var gestureDepth = 0
    private var dragStart = CGPoint()
    private var scaleStart: Double = 1.0
    private var rotationStart: Double = 0.0
    private var snappedX = false
    private var snappedY = false
    private var snappedRotation = false
    private var keyboardInset: CGFloat = 0.0
    private var pendingFocus: UITextField?
    private var replacePictureId: String?
    private var colorApply: ((UIColor) -> Void)?
    private var colorRefresh: (() -> Void)?
    private var fixedActions: [AyuStudioAction] = []
    private var rowActions: [AyuStudioAction] = []
    private var presetImages: [String: UIImage] = [:]
    private var storeObserver: NSObjectProtocol?
    private var keyboardObserver: NSObjectProtocol?

    private let previewCard = UIView()
    private let canvas = UIView()
    private let gridLayer = CAShapeLayer()
    private let cutoutLayer = CAShapeLayer()
    private let badgeView = UIImageView()
    private let guideLayer = CAShapeLayer()
    private let selectionLayer = CAShapeLayer()
    private let undoButton = UIButton(type: .system)
    private let redoButton = UIButton(type: .system)
    private let cutoutButton = UIButton(type: .system)
    private let playButton = UIButton(type: .system)
    private let moreButton = UIButton(type: .system)
    private let nameButton = UIButton(type: .system)
    private let scroll = UIScrollView()
    private let stack = UIStackView()
    private let selectionHaptic = UISelectionFeedbackGenerator()
    private let impactHaptic = UIImpactFeedbackGenerator(style: .light)

    var present: ((UIViewController) -> Void)?
    var toast: ((String) -> Void)?

    init(theme: PresentationTheme, locale: String) {
        self.theme = theme
        self.locale = locale
        let opened = AyuBadgeStudioView.openingDocument(locale: locale)
        self.document = opened.0
        self.saved = opened.1
        self.initial = opened.0
        super.init(frame: CGRect())
        self.ayuInstallEdgeSwipe()
        self.ticker.view = self
        self.backgroundColor = theme.list.blocksBackgroundColor

        self.previewCard.backgroundColor = UIColor(red: 0.05, green: 0.05, blue: 0.07, alpha: 1.0)
        self.previewCard.layer.cornerRadius = 20.0
        self.previewCard.layer.cornerCurve = .continuous
        self.previewCard.clipsToBounds = true
        self.addSubview(self.previewCard)
        self.previewCard.addSubview(self.canvas)
        self.gridLayer.strokeColor = UIColor(white: 1.0, alpha: 0.05).cgColor
        self.gridLayer.lineWidth = 1.0
        self.canvas.layer.addSublayer(self.gridLayer)
        self.cutoutLayer.fillColor = UIColor(white: 0.0, alpha: 0.0).cgColor
        self.cutoutLayer.strokeColor = UIColor(white: 1.0, alpha: 0.35).cgColor
        self.cutoutLayer.lineDashPattern = [5, 4]
        self.cutoutLayer.lineWidth = 1.0
        self.canvas.layer.addSublayer(self.cutoutLayer)
        self.badgeView.contentMode = .scaleToFill
        self.canvas.addSubview(self.badgeView)
        self.guideLayer.strokeColor = UIColor(red: 1.0, green: 0.27, blue: 0.62, alpha: 0.9).cgColor
        self.guideLayer.lineWidth = 1.0
        self.guideLayer.fillColor = nil
        self.canvas.layer.addSublayer(self.guideLayer)
        self.selectionLayer.strokeColor = theme.list.itemAccentColor.cgColor
        self.selectionLayer.fillColor = nil
        self.selectionLayer.lineWidth = 1.5
        self.selectionLayer.lineDashPattern = [4, 3]
        self.canvas.layer.addSublayer(self.selectionLayer)

        let tap = UITapGestureRecognizer(target: self, action: #selector(self.canvasTap(_:)))
        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(self.canvasDoubleTap(_:)))
        doubleTap.numberOfTapsRequired = 2
        tap.require(toFail: doubleTap)
        let pan = UIPanGestureRecognizer(target: self, action: #selector(self.canvasPan(_:)))
        let pinch = UIPinchGestureRecognizer(target: self, action: #selector(self.canvasPinch(_:)))
        let rotation = UIRotationGestureRecognizer(target: self, action: #selector(self.canvasRotation(_:)))
        for recognizer in [tap, doubleTap, pan, pinch, rotation] as [UIGestureRecognizer] {
            recognizer.delegate = self
            self.canvas.addGestureRecognizer(recognizer)
        }

        let toolbar: [(UIButton, String, Selector)] = [
            (self.undoButton, "arrow.uturn.backward", #selector(self.undoPressed)),
            (self.redoButton, "arrow.uturn.forward", #selector(self.redoPressed)),
            (self.cutoutButton, "capsule.portrait", #selector(self.cutoutPressed)),
            (self.playButton, "pause.fill", #selector(self.playPressed)),
            (self.moreButton, "ellipsis", #selector(self.morePressed))
        ]
        for (button, symbol, selector) in toolbar {
            button.setImage(UIImage(systemName: symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: 14.0, weight: .semibold)), for: .normal)
            button.tintColor = .white
            button.backgroundColor = UIColor(white: 1.0, alpha: 0.12)
            button.layer.cornerRadius = 17.0
            button.addTarget(self, action: selector, for: .touchUpInside)
            self.previewCard.addSubview(button)
        }
        self.nameButton.setTitleColor(UIColor(white: 1.0, alpha: 0.7), for: .normal)
        self.nameButton.titleLabel?.font = ayuUIFont(13.0, .medium)
        self.nameButton.titleLabel?.lineBreakMode = .byTruncatingTail
        self.nameButton.addTarget(self, action: #selector(self.renamePressed), for: .touchUpInside)
        self.previewCard.addSubview(self.nameButton)

        self.scroll.alwaysBounceVertical = true
        self.scroll.keyboardDismissMode = .interactive
        self.scroll.delaysContentTouches = false
        self.addSubview(self.scroll)
        self.stack.axis = .vertical
        self.stack.spacing = 8.0
        self.stack.translatesAutoresizingMaskIntoConstraints = false
        self.scroll.addSubview(self.stack)
        NSLayoutConstraint.activate([
            self.stack.topAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.topAnchor, constant: 4.0),
            self.stack.bottomAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.bottomAnchor, constant: -28.0),
            self.stack.leadingAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.leadingAnchor, constant: 16.0),
            self.stack.trailingAnchor.constraint(equalTo: self.scroll.contentLayoutGuide.trailingAnchor, constant: -16.0),
            self.stack.widthAnchor.constraint(equalTo: self.scroll.frameLayoutGuide.widthAnchor, constant: -32.0)
        ])

        self.storeObserver = NotificationCenter.default.addObserver(forName: AyuBadgeStore.didChange, object: nil, queue: .main) { [weak self] _ in
            self?.rebuild()
        }
        self.keyboardObserver = NotificationCenter.default.addObserver(forName: UIResponder.keyboardWillChangeFrameNotification, object: nil, queue: .main) { [weak self] notification in
            guard let self, let frame = (notification.userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? NSValue)?.cgRectValue else {
                return
            }
            let local = self.convert(frame, from: nil)
            self.keyboardInset = max(0.0, self.bounds.maxY - local.minY)
            self.setNeedsLayout()
        }

        self.rebuild()
        self.render()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.displayLink?.invalidate()
        if let storeObserver = self.storeObserver {
            NotificationCenter.default.removeObserver(storeObserver)
        }
        if let keyboardObserver = self.keyboardObserver {
            NotificationCenter.default.removeObserver(keyboardObserver)
        }
    }

    private func L(_ key: String) -> String {
        return i18n("Ayu.BadgeStudio." + key, self.locale)
    }

    private static func freshDocument(locale: String) -> AyuBadgeDocument {
        var document = AyuBadgeRenderer.presets()[0]
        document.id = "badge-" + UUID().uuidString.lowercased()
        document.name = i18n("Ayu.BadgeStudio.Unnamed", locale) + " \(AyuBadgeStore.shared.documents.count + 1)"
        return document
    }

    private static func openingDocument(locale: String) -> (AyuBadgeDocument, AyuBadgeDocument?) {
        let personal = AyuGramPersonalization.shared.settings
        if let current = AyuBadgeStore.shared.document(id: personal.appBadgeStudio) {
            return (current, current)
        }
        if let first = AyuBadgeStore.shared.documents.first {
            return (first, first)
        }
        var document = AyuBadgeStudioView.freshDocument(locale: locale)
        if personal.appBadgeEnabled {
            document.colors = [personal.appBadgeTop, personal.appBadgeBottom]
            document.angle = 12.0
            var text = AyuBadgeLayer(kind: .text)
            text.text = personal.appBadgeText
            text.size = 13.0
            text.weight = 2
            text.color = personal.appBadgeDarkText ? "141414" : "FFFFFF"
            var layers: [AyuBadgeLayer] = []
            if personal.appBadgeShowsIcon {
                if let url = AyuGramPersonalization.shared.appBadgeImageURL, let data = try? Data(contentsOf: url), let file = AyuBadgeStore.shared.storeAsset(badge: document.id, data: data, ext: "png") {
                    var picture = AyuBadgeLayer(kind: .image)
                    picture.file = file
                    picture.fill = true
                    picture.corner = 0.5
                    picture.x = -38.0
                    layers.append(picture)
                } else {
                    var logo = AyuBadgeLayer(kind: .logo)
                    logo.x = -38.0
                    logo.size = 12.5
                    logo.color = text.color
                    layers.append(logo)
                }
                text.x = 9.0
            }
            layers.append(text)
            document.layers = layers
        }
        return (document, nil)
    }

    var isDirty: Bool {
        if let saved = self.saved {
            return !self.document.sameContent(as: saved)
        }
        return !self.document.sameContent(as: self.initial)
    }

    private var isNew: Bool {
        return self.saved == nil
    }

    func save() {
        if self.document.name.trimmingCharacters(in: .whitespaces).isEmpty {
            self.document.name = self.L("Unnamed")
        }
        let stored = AyuBadgeStore.shared.save(self.document)
        self.document = stored
        self.saved = stored
        self.initial = stored
        AyuGramPersonalization.shared.update { settings in
            settings.appBadgeStudio = stored.id
            settings.appBadgeEnabled = true
        }
        self.toast?(self.L("Saved"))
        self.rebuild()
        self.render()
    }

    func discard() {
        AyuBadgeStore.shared.discardDraft(self.document, saved: self.saved)
    }

    private func open(_ document: AyuBadgeDocument, saved: AyuBadgeDocument?) {
        self.document = document
        self.saved = saved
        self.initial = document
        self.selectedId = nil
        self.undoStack.removeAll()
        self.redoStack.removeAll()
        self.phase = 0.0
        self.rebuild()
        self.render()
    }

    private func confirmLeave(_ then: @escaping () -> Void) {
        guard self.isDirty else {
            then()
            return
        }
        let alert = UIAlertController(title: nil, message: self.L("ExitText"), preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: self.L("SaveAction"), style: .default, handler: { [weak self] _ in
            self?.save()
            then()
        }))
        alert.addAction(UIAlertAction(title: self.L("Discard"), style: .destructive, handler: { [weak self] _ in
            self?.discard()
            then()
        }))
        alert.addAction(UIAlertAction(title: self.L("Cancel"), style: .cancel, handler: nil))
        self.present?(alert)
    }

    private func pushUndo() {
        self.undoStack.append(self.document)
        if self.undoStack.count > 80 {
            self.undoStack.removeFirst()
        }
        self.redoStack.removeAll()
        self.updateToolbar()
    }

    private func changed() {
        self.render()
        self.updateToolbar()
    }

    private func layer(_ id: String?) -> AyuBadgeLayer? {
        guard let id else {
            return nil
        }
        return self.document.layers.first { $0.id == id }
    }

    private func updateLayer(_ id: String, _ f: (inout AyuBadgeLayer) -> Void) {
        guard let index = self.document.layers.firstIndex(where: { $0.id == id }) else {
            return
        }
        f(&self.document.layers[index])
    }

    private func select(_ id: String?) {
        if id != self.selectedId {
            self.selectedId = id
            if id != nil {
                self.selectionHaptic.selectionChanged()
            }
            self.rebuild()
        }
        self.updateSelection()
    }

    private var zoom: CGFloat {
        let width = self.canvas.bounds.width
        let height = self.canvas.bounds.height - 56.0
        guard width > 0.0, height > 0.0 else {
            return 3.0
        }
        return max(1.0, min(3.4, min((width - 36.0) / CGFloat(self.document.width), (height - 20.0) / CGFloat(self.document.height))))
    }

    private var renderPhase: CGFloat? {
        if !self.document.isAnimated {
            return 0.25
        }
        if self.playing {
            return self.phase
        }
        return self.document.effect == 0 || self.document.effect == 1 ? nil : 0.25
    }

    private func render() {
        let zoom = self.zoom
        let size = CGSize(width: CGFloat(self.document.width) * zoom, height: CGFloat(self.document.height) * zoom)
        let center = CGPoint(x: self.canvas.bounds.midX, y: (self.canvas.bounds.height - 48.0) / 2.0 + 4.0)
        self.badgeView.frame = CGRect(x: floor(center.x - size.width / 2.0), y: floor(center.y - size.height / 2.0), width: size.width, height: size.height)
        self.badgeView.image = AyuBadgeRenderer.image(self.document, scale: zoom * UIScreen.main.scale, phase: self.renderPhase)
        let cutout = CGSize(width: 126.0 * zoom, height: 37.0 * zoom)
        self.cutoutLayer.path = UIBezierPath(roundedRect: CGRect(x: center.x - cutout.width / 2.0, y: center.y - zoom - cutout.height / 2.0, width: cutout.width, height: cutout.height), cornerRadius: cutout.height / 2.0).cgPath
        self.cutoutLayer.isHidden = !self.showCutout
        self.nameButton.setTitle(self.document.name + (self.isDirty ? " •" : ""), for: .normal)
        self.updateSelection()
        self.updateTicker()
    }

    private func updateSelection() {
        guard let id = self.selectedId, let index = self.document.layers.firstIndex(where: { $0.id == id }) else {
            self.selectionLayer.path = nil
            return
        }
        let box = AyuBadgeRenderer.boxes(self.document)[index]
        let zoom = self.zoom
        let origin = self.badgeView.frame.origin
        let width = box.size.width * box.scale * zoom + 8.0
        let height = box.size.height * box.scale * zoom + 8.0
        let path = UIBezierPath(roundedRect: CGRect(x: -width / 2.0, y: -height / 2.0, width: width, height: height), cornerRadius: 5.0)
        path.apply(CGAffineTransform(rotationAngle: box.rotation))
        path.apply(CGAffineTransform(translationX: origin.x + box.center.x * zoom, y: origin.y + box.center.y * zoom))
        self.selectionLayer.path = path.cgPath
        self.selectionLayer.opacity = self.document.layers[index].hidden ? 0.4 : 1.0
    }

    private func updateGuides() {
        let path = UIBezierPath()
        let frame = self.badgeView.frame
        if self.snappedX {
            path.move(to: CGPoint(x: frame.midX, y: frame.minY - 14.0))
            path.addLine(to: CGPoint(x: frame.midX, y: frame.maxY + 14.0))
        }
        if self.snappedY {
            path.move(to: CGPoint(x: frame.minX - 14.0, y: frame.midY))
            path.addLine(to: CGPoint(x: frame.maxX + 14.0, y: frame.midY))
        }
        self.guideLayer.path = path.cgPath
    }

    private func updateToolbar() {
        self.undoButton.isEnabled = !self.undoStack.isEmpty
        self.undoButton.alpha = self.undoStack.isEmpty ? 0.4 : 1.0
        self.redoButton.isEnabled = !self.redoStack.isEmpty
        self.redoButton.alpha = self.redoStack.isEmpty ? 0.4 : 1.0
        self.cutoutButton.backgroundColor = self.showCutout ? self.theme.list.itemAccentColor.withAlphaComponent(0.55) : UIColor(white: 1.0, alpha: 0.12)
        self.playButton.setImage(UIImage(systemName: self.playing ? "pause.fill" : "play.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 14.0, weight: .semibold)), for: .normal)
        self.playButton.isHidden = !self.document.isAnimated
        self.nameButton.setTitle(self.document.name + (self.isDirty ? " •" : ""), for: .normal)
    }

    private func updateTicker() {
        let needs = self.window != nil && self.playing && self.document.isAnimated
        if needs && self.displayLink == nil {
            let link = CADisplayLink(target: self.ticker, selector: #selector(AyuStudioTicker.tick(_:)))
            link.preferredFrameRateRange = CAFrameRateRange(minimum: 20.0, maximum: 30.0, preferred: 30.0)
            link.add(to: .main, forMode: .common)
            self.displayLink = link
            self.lastTick = 0.0
        } else if !needs, let link = self.displayLink {
            link.invalidate()
            self.displayLink = nil
        }
    }

    func tick(_ link: CADisplayLink) {
        let now = link.timestamp
        let dt = self.lastTick == 0.0 ? 0.0 : min(0.1, now - self.lastTick)
        self.lastTick = now
        self.phase = (self.phase + CGFloat(dt / AyuBadgeRenderer.duration(self.document))).truncatingRemainder(dividingBy: 1.0)
        self.badgeView.image = AyuBadgeRenderer.image(self.document, scale: self.zoom * UIScreen.main.scale, phase: self.phase)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        self.updateTicker()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let width = self.bounds.width
        self.previewCard.frame = CGRect(x: 16.0, y: 10.0, width: width - 32.0, height: 188.0)
        self.canvas.frame = self.previewCard.bounds
        let grid = UIBezierPath()
        var x: CGFloat = 12.0
        while x < self.canvas.bounds.width {
            grid.move(to: CGPoint(x: x, y: 0.0))
            grid.addLine(to: CGPoint(x: x, y: self.canvas.bounds.height))
            x += 16.0
        }
        var y: CGFloat = 12.0
        while y < self.canvas.bounds.height {
            grid.move(to: CGPoint(x: 0.0, y: y))
            grid.addLine(to: CGPoint(x: self.canvas.bounds.width, y: y))
            y += 16.0
        }
        self.gridLayer.path = grid.cgPath
        let cardHeight = self.previewCard.bounds.height
        let cardWidth = self.previewCard.bounds.width
        let side: CGFloat = 34.0
        let bottom = cardHeight - side - 10.0
        self.undoButton.frame = CGRect(x: 10.0, y: bottom, width: side, height: side)
        self.redoButton.frame = CGRect(x: 10.0 + side + 8.0, y: bottom, width: side, height: side)
        self.moreButton.frame = CGRect(x: cardWidth - 10.0 - side, y: bottom, width: side, height: side)
        self.playButton.frame = CGRect(x: cardWidth - 10.0 - side * 2.0 - 8.0, y: bottom, width: side, height: side)
        self.cutoutButton.frame = CGRect(x: cardWidth - 10.0 - side * 3.0 - 16.0, y: bottom, width: side, height: side)
        let nameLeft = 10.0 + side * 2.0 + 16.0
        self.nameButton.frame = CGRect(x: nameLeft, y: bottom, width: self.cutoutButton.frame.minX - 8.0 - nameLeft, height: side)
        let top = self.previewCard.frame.maxY + 8.0
        self.scroll.frame = CGRect(x: 0.0, y: top, width: width, height: max(0.0, self.bounds.height - top))
        self.scroll.contentInset.bottom = self.keyboardInset
        self.scroll.verticalScrollIndicatorInsets.bottom = self.keyboardInset
        self.render()
        self.updateToolbar()
        if let field = self.pendingFocus {
            self.pendingFocus = nil
            DispatchQueue.main.async {
                field.becomeFirstResponder()
            }
        }
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
        return true
    }

    private func canvasPoint(_ point: CGPoint) -> CGPoint {
        let zoom = self.zoom
        let frame = self.badgeView.frame
        return CGPoint(x: (point.x - frame.minX) / zoom, y: (point.y - frame.minY) / zoom)
    }

    private func beginGesture() {
        if self.gestureDepth == 0 {
            self.pushUndo()
            self.impactHaptic.prepare()
        }
        self.gestureDepth += 1
    }

    private func endGesture() {
        self.gestureDepth = max(0, self.gestureDepth - 1)
        if self.gestureDepth == 0 {
            if let last = self.undoStack.last, last == self.document {
                self.undoStack.removeLast()
            }
            self.snappedX = false
            self.snappedY = false
            self.snappedRotation = false
            self.updateGuides()
            self.rebuild()
            self.changed()
        }
    }

    @objc private func canvasTap(_ recognizer: UITapGestureRecognizer) {
        let point = self.canvasPoint(recognizer.location(in: self.canvas))
        self.select(AyuBadgeRenderer.hitTest(self.document, point: point, tolerance: 10.0 / self.zoom))
    }

    @objc private func canvasDoubleTap(_ recognizer: UITapGestureRecognizer) {
        let point = self.canvasPoint(recognizer.location(in: self.canvas))
        guard let id = AyuBadgeRenderer.hitTest(self.document, point: point, tolerance: 10.0 / self.zoom), let layer = self.layer(id) else {
            return
        }
        self.selectedId = id
        self.rebuild()
        self.updateSelection()
        if layer.kind == .text, let field = self.findTextField(in: self.stack) {
            self.scroll.scrollRectToVisible(field.convert(field.bounds, to: self.scroll).insetBy(dx: 0.0, dy: -40.0), animated: true)
            field.becomeFirstResponder()
        }
    }

    private func findTextField(in view: UIView) -> UITextField? {
        if let field = view as? UITextField {
            return field
        }
        for subview in view.subviews {
            if let field = self.findTextField(in: subview) {
                return field
            }
        }
        return nil
    }

    @objc private func canvasPan(_ recognizer: UIPanGestureRecognizer) {
        switch recognizer.state {
        case .began:
            let point = self.canvasPoint(recognizer.location(in: self.canvas))
            if let hit = AyuBadgeRenderer.hitTest(self.document, point: point, tolerance: 10.0 / self.zoom) {
                if hit != self.selectedId {
                    self.selectedId = hit
                    self.selectionHaptic.selectionChanged()
                }
            }
            guard let layer = self.layer(self.selectedId) else {
                recognizer.state = .cancelled
                return
            }
            self.beginGesture()
            self.dragStart = CGPoint(x: layer.x, y: layer.y)
        case .changed:
            guard let id = self.selectedId else {
                return
            }
            let translation = recognizer.translation(in: self.canvas)
            let zoom = self.zoom
            var x = Double(self.dragStart.x + translation.x / zoom)
            var y = Double(self.dragStart.y + translation.y / zoom)
            let snapX = abs(x) < 1.4
            let snapY = abs(y) < 1.0
            if snapX {
                x = 0.0
            }
            if snapY {
                y = 0.0
            }
            if (snapX && !self.snappedX) || (snapY && !self.snappedY) {
                self.impactHaptic.impactOccurred()
            }
            self.snappedX = snapX
            self.snappedY = snapY
            let limitX = self.document.width
            let limitY = self.document.height
            self.updateLayer(id) { layer in
                layer.x = max(-limitX, min(limitX, x))
                layer.y = max(-limitY, min(limitY, y))
            }
            self.render()
            self.updateGuides()
        case .ended, .cancelled, .failed:
            if self.gestureDepth > 0 {
                self.endGesture()
            }
        default:
            break
        }
    }

    @objc private func canvasPinch(_ recognizer: UIPinchGestureRecognizer) {
        switch recognizer.state {
        case .began:
            guard let layer = self.layer(self.selectedId) else {
                recognizer.state = .cancelled
                return
            }
            self.beginGesture()
            self.scaleStart = layer.scale
        case .changed:
            guard let id = self.selectedId else {
                return
            }
            let value = max(0.2, min(6.0, self.scaleStart * Double(recognizer.scale)))
            self.updateLayer(id) { $0.scale = value }
            self.render()
        case .ended, .cancelled, .failed:
            if self.gestureDepth > 0 {
                self.endGesture()
            }
        default:
            break
        }
    }

    @objc private func canvasRotation(_ recognizer: UIRotationGestureRecognizer) {
        switch recognizer.state {
        case .began:
            guard let layer = self.layer(self.selectedId) else {
                recognizer.state = .cancelled
                return
            }
            self.beginGesture()
            self.rotationStart = layer.rotation
        case .changed:
            guard let id = self.selectedId else {
                return
            }
            var value = self.rotationStart + Double(recognizer.rotation) * 180.0 / .pi
            value = value.truncatingRemainder(dividingBy: 360.0)
            if value > 180.0 {
                value -= 360.0
            } else if value < -180.0 {
                value += 360.0
            }
            let nearest = (value / 90.0).rounded() * 90.0
            let snap = abs(value - nearest) < 4.0
            if snap {
                value = nearest == -180.0 ? 180.0 : nearest
            }
            if snap && !self.snappedRotation {
                self.impactHaptic.impactOccurred()
            }
            self.snappedRotation = snap
            self.updateLayer(id) { $0.rotation = value }
            self.render()
        case .ended, .cancelled, .failed:
            if self.gestureDepth > 0 {
                self.endGesture()
            }
        default:
            break
        }
    }

    @objc private func undoPressed() {
        guard let last = self.undoStack.popLast() else {
            return
        }
        self.redoStack.append(self.document)
        self.document = last
        if self.layer(self.selectedId) == nil {
            self.selectedId = nil
        }
        self.selectionHaptic.selectionChanged()
        self.rebuild()
        self.changed()
    }

    @objc private func redoPressed() {
        guard let next = self.redoStack.popLast() else {
            return
        }
        self.undoStack.append(self.document)
        self.document = next
        if self.layer(self.selectedId) == nil {
            self.selectedId = nil
        }
        self.selectionHaptic.selectionChanged()
        self.rebuild()
        self.changed()
    }

    @objc private func cutoutPressed() {
        self.showCutout = !self.showCutout
        self.render()
        self.updateToolbar()
    }

    @objc private func playPressed() {
        self.playing = !self.playing
        self.render()
        self.updateToolbar()
    }

    @objc private func renamePressed() {
        let alert = UIAlertController(title: self.L("Rename"), message: nil, preferredStyle: .alert)
        alert.addTextField { [weak self] field in
            field.text = self?.document.name
            field.autocapitalizationType = .sentences
            field.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: self.L("Cancel"), style: .cancel, handler: nil))
        alert.addAction(UIAlertAction(title: self.L("Done"), style: .default, handler: { [weak self, weak alert] _ in
            guard let self else {
                return
            }
            let value = String((alert?.textFields?.first?.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines).prefix(32))
            guard !value.isEmpty, value != self.document.name else {
                return
            }
            self.pushUndo()
            self.document.name = value
            self.changed()
        }))
        self.present?(alert)
    }

    @objc private func morePressed() {
        let sheet = UIAlertController(title: nil, message: nil, preferredStyle: .actionSheet)
        sheet.addAction(UIAlertAction(title: self.L("New"), style: .default, handler: { [weak self] _ in
            self?.newPressed()
        }))
        sheet.addAction(UIAlertAction(title: self.L("ShareFile"), style: .default, handler: { [weak self] _ in
            guard let self else {
                return
            }
            self.shareFile(self.document, source: self.moreButton)
        }))
        sheet.addAction(UIAlertAction(title: self.L("ShareGhostgram"), style: .default, handler: { [weak self] _ in
            guard let self else {
                return
            }
            self.shareGhostgram(self.document, source: self.moreButton)
        }))
        sheet.addAction(UIAlertAction(title: self.L("CopyCode"), style: .default, handler: { [weak self] _ in
            guard let self else {
                return
            }
            self.copyCode(self.document)
        }))
        sheet.addAction(UIAlertAction(title: self.L("ImportFile"), style: .default, handler: { [weak self] _ in
            self?.importFile()
        }))
        sheet.addAction(UIAlertAction(title: self.L("PasteCode"), style: .default, handler: { [weak self] _ in
            self?.pasteCode()
        }))
        sheet.addAction(UIAlertAction(title: self.L("Rename"), style: .default, handler: { [weak self] _ in
            self?.renamePressed()
        }))
        let personal = AyuGramPersonalization.shared.settings
        if personal.appBadgeEnabled {
            sheet.addAction(UIAlertAction(title: self.L("TurnOff"), style: .default, handler: { [weak self] _ in
                AyuGramPersonalization.shared.update { $0.appBadgeEnabled = false }
                self?.toast?(self?.L("TurnedOff") ?? "")
                self?.rebuild()
            }))
        }
        if !self.isNew {
            sheet.addAction(UIAlertAction(title: self.L("Delete"), style: .destructive, handler: { [weak self] _ in
                guard let self else {
                    return
                }
                self.confirmDelete(self.document)
            }))
        }
        sheet.addAction(UIAlertAction(title: self.L("Cancel"), style: .cancel, handler: nil))
        sheet.popoverPresentationController?.sourceView = self.moreButton
        sheet.popoverPresentationController?.sourceRect = self.moreButton.bounds
        self.present?(sheet)
    }

    private func newPressed() {
        self.confirmLeave { [weak self] in
            guard let self else {
                return
            }
            self.open(AyuBadgeStudioView.freshDocument(locale: self.locale), saved: nil)
        }
    }

    private func confirmDelete(_ target: AyuBadgeDocument) {
        let alert = UIAlertController(title: self.L("DeleteTitle"), message: target.name, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: self.L("Cancel"), style: .cancel, handler: nil))
        alert.addAction(UIAlertAction(title: self.L("Delete"), style: .destructive, handler: { [weak self] _ in
            guard let self else {
                return
            }
            let editing = target.id == self.document.id
            AyuBadgeStore.shared.delete(id: target.id)
            if editing {
                if let next = AyuBadgeStore.shared.documents.first {
                    self.open(next, saved: next)
                } else {
                    self.open(AyuBadgeStudioView.freshDocument(locale: self.locale), saved: nil)
                }
            }
        }))
        self.present?(alert)
    }

    private func shareFile(_ target: AyuBadgeDocument, source: UIView) {
        guard let data = AyuBadgeStore.shared.exportData(target) else {
            return
        }
        let safe = target.name.components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: "-")
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent((safe.isEmpty ? "badge" : safe) + ".ayubadge")
        do {
            try data.write(to: url, options: .atomic)
        } catch {
            return
        }
        let controller = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        controller.popoverPresentationController?.sourceView = source
        controller.popoverPresentationController?.sourceRect = source.bounds
        self.present?(controller)
    }

    private func shareGhostgram(_ target: AyuBadgeDocument, source: UIView) {
        var rendered: [String: (png: Data, height: Double)] = [:]
        for layer in target.layers where layer.kind != .text {
            guard let image = AyuBadgeRenderer.layerImage(target, layer, scale: 3.0), let png = image.pngData() else {
                continue
            }
            rendered[layer.id] = (png, Double(image.size.height))
        }
        guard let data = AyuBadgeStore.shared.ghostgramPackage(target, renderedLayers: rendered) else {
            self.toast?(self.L("ExportFailed"))
            return
        }
        let safe = target.name.components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: "-")
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent((safe.isEmpty ? "badge" : safe) + "." + AyuBadgeGG.fileExtension)
        do {
            try data.write(to: url, options: .atomic)
        } catch {
            self.toast?(self.L("ExportFailed"))
            return
        }
        let controller = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        controller.popoverPresentationController?.sourceView = source
        controller.popoverPresentationController?.sourceRect = source.bounds
        self.present?(controller)
    }

    private func copyCode(_ target: AyuBadgeDocument) {
        guard let code = AyuBadgeStore.shared.exportCode(target) else {
            return
        }
        UIPasteboard.general.string = code
        self.toast?(self.L("CodeCopied"))
    }

    private func importFile() {
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: [UTType.data, UTType.json, UTType.plainText, UTType.item], asCopy: true)
        picker.delegate = self
        picker.allowsMultipleSelection = false
        self.present?(picker)
    }

    private func pasteCode() {
        guard let text = UIPasteboard.general.string, let data = text.data(using: .utf8) else {
            self.toast?(self.L("ImportFailed"))
            return
        }
        self.importData(data)
    }

    private func importData(_ data: Data) {
        self.confirmLeave { [weak self] in
            guard let self else {
                return
            }
            guard let imported = AyuBadgeStore.shared.importDocument(data: data) else {
                self.toast?(self.L("ImportFailed"))
                return
            }
            self.open(imported, saved: imported)
            self.toast?(self.L("Imported"))
        }
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        guard let url = urls.first else {
            return
        }
        let access = url.startAccessingSecurityScopedResource()
        let data = try? Data(contentsOf: url)
        if access {
            url.stopAccessingSecurityScopedResource()
        }
        guard let data else {
            self.toast?(self.L("ImportFailed"))
            return
        }
        self.importData(data)
    }

    private func addLayer(_ kind: AyuBadgeLayer.Kind) {
        if self.document.layers.count >= AyuBadgeDocument.maxLayers {
            self.toast?(self.L("LimitLayers"))
            return
        }
        if kind == .image {
            if self.document.pictureCount >= AyuBadgeDocument.maxPictures {
                self.toast?(self.L("LimitPictures"))
                return
            }
            self.replacePictureId = nil
            self.pickPicture()
            return
        }
        self.pushUndo()
        var layer = AyuBadgeLayer(kind: kind)
        if kind == .text {
            layer.text = self.L("DefaultText")
            layer.size = 12.0
        }
        self.document.layers.append(layer)
        self.selectedId = layer.id
        self.rebuild()
        self.changed()
    }

    private func addEmoji() {
        if self.document.layers.count >= AyuBadgeDocument.maxLayers {
            self.toast?(self.L("LimitLayers"))
            return
        }
        self.pushUndo()
        var layer = AyuBadgeLayer(kind: .text)
        layer.text = "🔥"
        layer.size = 13.0
        layer.weight = 0
        self.document.layers.append(layer)
        self.selectedId = layer.id
        self.rebuild()
        self.changed()
        if let field = self.findTextField(in: self.stack) {
            self.pendingFocus = field
            self.setNeedsLayout()
        }
    }

    private func pickPicture() {
        var configuration = PHPickerConfiguration()
        configuration.filter = .images
        configuration.selectionLimit = 1
        let picker = PHPickerViewController(configuration: configuration)
        picker.delegate = self
        self.present?(picker)
    }

    func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
        picker.dismiss(animated: true)
        guard let provider = results.first?.itemProvider, provider.canLoadObject(ofClass: UIImage.self) else {
            return
        }
        let badgeId = self.document.id
        let _ = provider.loadObject(ofClass: UIImage.self, completionHandler: { [weak self] object, _ in
            guard let image = object as? UIImage else {
                return
            }
            let limit: CGFloat = 256.0
            let ratio = min(1.0, limit / max(1.0, max(image.size.width, image.size.height)))
            let size = CGSize(width: max(1.0, floor(image.size.width * ratio)), height: max(1.0, floor(image.size.height * ratio)))
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1.0
            format.opaque = false
            let resized = UIGraphicsImageRenderer(size: size, format: format).image { _ in
                image.draw(in: CGRect(origin: .zero, size: size))
            }
            guard let data = resized.pngData(), let file = AyuBadgeStore.shared.storeAsset(badge: badgeId, data: data, ext: "png") else {
                return
            }
            DispatchQueue.main.async {
                guard let self, self.document.id == badgeId else {
                    return
                }
                self.pushUndo()
                if let replace = self.replacePictureId, self.layer(replace) != nil {
                    self.updateLayer(replace) { $0.file = file }
                    self.selectedId = replace
                } else {
                    var layer = AyuBadgeLayer(kind: .image)
                    layer.file = file
                    layer.fill = true
                    layer.corner = 0.5
                    self.document.layers.append(layer)
                    self.selectedId = layer.id
                }
                self.replacePictureId = nil
                self.rebuild()
                self.changed()
            }
        })
    }

    func colorPickerViewController(_ viewController: UIColorPickerViewController, didSelect color: UIColor, continuously: Bool) {
        self.colorApply?(color)
    }

    func colorPickerViewControllerDidFinish(_ viewController: UIColorPickerViewController) {
        self.colorRefresh?()
        self.colorApply = nil
        self.colorRefresh = nil
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        textField.resignFirstResponder()
        return false
    }

    private func action(_ handler: @escaping (Any) -> Void) -> AyuStudioAction {
        let action = AyuStudioAction(handler)
        self.rowActions.append(action)
        return action
    }

    private func makeLabel(_ text: String, size: CGFloat = 15.0, weight: UIFont.Weight = .regular, color: UIColor? = nil) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = ayuUIFont(size, weight)
        label.textColor = color ?? self.theme.list.itemPrimaryTextColor
        label.translatesAutoresizingMaskIntoConstraints = false
        return label
    }

    private func header(_ text: String) -> UIView {
        let container = UIView()
        let label = self.makeLabel(text.uppercased(), size: 13.0, weight: .regular, color: self.theme.list.sectionHeaderTextColor)
        container.addSubview(label)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: 16.0),
            label.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: -16.0),
            label.topAnchor.constraint(equalTo: container.topAnchor, constant: 14.0),
            label.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -2.0)
        ])
        return container
    }

    private func footer(_ text: String) -> UIView {
        let container = UIView()
        let label = self.makeLabel(text, size: 13.0, color: self.theme.list.freeTextColor)
        label.numberOfLines = 0
        container.addSubview(label)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: 16.0),
            label.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: -16.0),
            label.topAnchor.constraint(equalTo: container.topAnchor, constant: 2.0),
            label.bottomAnchor.constraint(equalTo: container.bottomAnchor)
        ])
        return container
    }

    private func card(_ rows: [UIView]) -> UIView {
        let container = UIView()
        container.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        container.layer.cornerRadius = 14.0
        container.layer.cornerCurve = .continuous
        let inner = UIStackView(arrangedSubviews: rows)
        inner.axis = .vertical
        inner.spacing = 2.0
        inner.translatesAutoresizingMaskIntoConstraints = false
        container.addSubview(inner)
        NSLayoutConstraint.activate([
            inner.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: 14.0),
            inner.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: -14.0),
            inner.topAnchor.constraint(equalTo: container.topAnchor, constant: 8.0),
            inner.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -8.0)
        ])
        return container
    }

    private func sliderRow(_ title: String, value: Double, range: ClosedRange<Double>, format: @escaping (Double) -> String, change: @escaping (Double) -> Void) -> UIView {
        let row = UIView()
        let titleLabel = self.makeLabel(title)
        let valueLabel = self.makeLabel(format(value), size: 15.0, color: self.theme.list.itemSecondaryTextColor)
        valueLabel.font = (AyuGramFontOverride.font(size: 15.0, weight: .regular) ?? UIFont.monospacedDigitSystemFont(ofSize: 15.0, weight: .regular))
        valueLabel.textAlignment = .right
        let slider = UISlider()
        slider.translatesAutoresizingMaskIntoConstraints = false
        slider.minimumValue = Float(range.lowerBound)
        slider.maximumValue = Float(range.upperBound)
        slider.value = Float(min(range.upperBound, max(range.lowerBound, value)))
        slider.minimumTrackTintColor = self.theme.list.itemAccentColor
        slider.addTarget(self.action { [weak self] _ in
            self?.pushUndo()
        }, action: #selector(AyuStudioAction.run(_:)), for: .touchDown)
        slider.addTarget(self.action { [weak self, weak slider, weak valueLabel] _ in
            guard let self, let slider else {
                return
            }
            let value = Double(slider.value)
            valueLabel?.text = format(value)
            change(value)
            self.changed()
        }, action: #selector(AyuStudioAction.run(_:)), for: .valueChanged)
        slider.addTarget(self.action { [weak self] _ in
            guard let self else {
                return
            }
            if let last = self.undoStack.last, last == self.document {
                self.undoStack.removeLast()
                self.updateToolbar()
            }
        }, action: #selector(AyuStudioAction.run(_:)), for: [.touchUpInside, .touchUpOutside, .touchCancel])
        row.addSubview(titleLabel)
        row.addSubview(valueLabel)
        row.addSubview(slider)
        NSLayoutConstraint.activate([
            titleLabel.leadingAnchor.constraint(equalTo: row.leadingAnchor),
            titleLabel.topAnchor.constraint(equalTo: row.topAnchor, constant: 8.0),
            valueLabel.trailingAnchor.constraint(equalTo: row.trailingAnchor),
            valueLabel.firstBaselineAnchor.constraint(equalTo: titleLabel.firstBaselineAnchor),
            valueLabel.leadingAnchor.constraint(greaterThanOrEqualTo: titleLabel.trailingAnchor, constant: 8.0),
            slider.leadingAnchor.constraint(equalTo: row.leadingAnchor),
            slider.trailingAnchor.constraint(equalTo: row.trailingAnchor),
            slider.topAnchor.constraint(equalTo: titleLabel.bottomAnchor, constant: 4.0),
            slider.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -6.0)
        ])
        return row
    }

    private func segmentedRow(_ items: [String], selected: Int, change: @escaping (Int) -> Void) -> UIView {
        let row = UIView()
        let control = UISegmentedControl(items: items)
        control.translatesAutoresizingMaskIntoConstraints = false
        control.selectedSegmentIndex = selected
        ayuStyleSegmented(control)
        control.addTarget(self.action { [weak self, weak control] _ in
            guard let self, let control else {
                return
            }
            self.pushUndo()
            change(control.selectedSegmentIndex)
            self.selectionHaptic.selectionChanged()
            self.changed()
            DispatchQueue.main.async {
                self.rebuild()
            }
        }, action: #selector(AyuStudioAction.run(_:)), for: .valueChanged)
        row.addSubview(control)
        NSLayoutConstraint.activate([
            control.leadingAnchor.constraint(equalTo: row.leadingAnchor),
            control.trailingAnchor.constraint(equalTo: row.trailingAnchor),
            control.topAnchor.constraint(equalTo: row.topAnchor, constant: 8.0),
            control.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -8.0),
            control.heightAnchor.constraint(equalToConstant: 32.0)
        ])
        return row
    }

    private func switchRow(_ title: String, isOn: Bool, structural: Bool = false, change: @escaping (Bool) -> Void) -> UIView {
        let row = UIView()
        let label = self.makeLabel(title)
        let control = UISwitch()
        control.translatesAutoresizingMaskIntoConstraints = false
        control.isOn = isOn
        control.onTintColor = self.theme.list.itemAccentColor
        control.addTarget(self.action { [weak self, weak control] _ in
            guard let self, let control else {
                return
            }
            self.pushUndo()
            change(control.isOn)
            if structural {
                DispatchQueue.main.async {
                    self.rebuild()
                }
            }
            self.changed()
        }, action: #selector(AyuStudioAction.run(_:)), for: .valueChanged)
        row.addSubview(label)
        row.addSubview(control)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: row.leadingAnchor),
            label.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            label.trailingAnchor.constraint(lessThanOrEqualTo: control.leadingAnchor, constant: -8.0),
            control.trailingAnchor.constraint(equalTo: row.trailingAnchor),
            control.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            row.heightAnchor.constraint(equalToConstant: 46.0)
        ])
        return row
    }

    private func buttonsRow(_ items: [(String, String, Bool, () -> Void)]) -> UIView {
        let row = UIStackView()
        row.axis = .horizontal
        row.spacing = 8.0
        row.distribution = .fillEqually
        for (title, symbol, destructive, handler) in items {
            let button = UIButton(type: .system)
            var configuration = UIButton.Configuration.tinted()
            configuration.title = title
            configuration.image = UIImage(systemName: symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: 13.0, weight: .semibold))
            configuration.imagePlacement = .top
            configuration.imagePadding = 4.0
            configuration.cornerStyle = .medium
            configuration.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { incoming in
                var outgoing = incoming
                outgoing.font = ayuUIFont(12.0, .medium)
                return outgoing
            }
            configuration.baseForegroundColor = destructive ? self.theme.list.itemDestructiveColor : self.theme.list.itemAccentColor
            configuration.baseBackgroundColor = destructive ? self.theme.list.itemDestructiveColor : self.theme.list.itemAccentColor
            button.configuration = configuration
            button.addTarget(self.action { _ in
                handler()
            }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
            row.addArrangedSubview(button)
        }
        let container = UIView()
        row.translatesAutoresizingMaskIntoConstraints = false
        container.addSubview(row)
        NSLayoutConstraint.activate([
            row.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            row.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            row.topAnchor.constraint(equalTo: container.topAnchor, constant: 6.0),
            row.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -6.0),
            row.heightAnchor.constraint(equalToConstant: 54.0)
        ])
        return container
    }

    private func horizontalStrip(_ views: [UIView], height: CGFloat, inset: CGFloat = 0.0) -> UIView {
        let strip = UIScrollView()
        strip.showsHorizontalScrollIndicator = false
        strip.alwaysBounceHorizontal = true
        strip.delaysContentTouches = false
        strip.translatesAutoresizingMaskIntoConstraints = false
        let row = UIStackView(arrangedSubviews: views)
        row.axis = .horizontal
        row.spacing = 8.0
        row.alignment = .center
        row.translatesAutoresizingMaskIntoConstraints = false
        strip.addSubview(row)
        NSLayoutConstraint.activate([
            row.leadingAnchor.constraint(equalTo: strip.contentLayoutGuide.leadingAnchor, constant: inset),
            row.trailingAnchor.constraint(equalTo: strip.contentLayoutGuide.trailingAnchor, constant: -inset),
            row.topAnchor.constraint(equalTo: strip.contentLayoutGuide.topAnchor),
            row.bottomAnchor.constraint(equalTo: strip.contentLayoutGuide.bottomAnchor),
            row.heightAnchor.constraint(equalTo: strip.frameLayoutGuide.heightAnchor),
            strip.heightAnchor.constraint(equalToConstant: height)
        ])
        return strip
    }

    private func colorRow(_ title: String, allowsNone: Bool, get: @escaping () -> String, set: @escaping (String) -> Void) -> UIView {
        let container = UIView()
        let label = self.makeLabel(title)
        container.addSubview(label)
        var buttons: [(UIButton, String?)] = []
        let side: CGFloat = 30.0
        func swatch(_ hex: String?) -> UIButton {
            let button = UIButton(type: .custom)
            button.translatesAutoresizingMaskIntoConstraints = false
            button.layer.cornerRadius = side / 2.0
            button.layer.borderWidth = 2.5
            NSLayoutConstraint.activate([
                button.widthAnchor.constraint(equalToConstant: side),
                button.heightAnchor.constraint(equalToConstant: side)
            ])
            if let hex {
                if hex.isEmpty {
                    button.setImage(UIImage(systemName: "nosign", withConfiguration: UIImage.SymbolConfiguration(pointSize: 16.0, weight: .medium)), for: .normal)
                    button.tintColor = self.theme.list.itemSecondaryTextColor
                    button.backgroundColor = self.theme.list.blocksBackgroundColor
                } else {
                    let color = ayuBadgeColor(hex: hex)
                    button.backgroundColor = color
                }
            } else {
                button.setImage(UIImage(systemName: "eyedropper.halffull", withConfiguration: UIImage.SymbolConfiguration(pointSize: 14.0, weight: .semibold)), for: .normal)
                button.tintColor = .white
            }
            return button
        }
        let refresh: () -> Void = { [weak self] in
            guard let self else {
                return
            }
            let current = get().uppercased()
            var matched = false
            for (button, hex) in buttons {
                guard let hex else {
                    continue
                }
                let on = hex.uppercased() == current
                matched = matched || on
                button.layer.borderColor = on ? self.theme.list.itemAccentColor.cgColor : self.theme.list.itemBlocksSeparatorColor.withAlphaComponent(0.6).cgColor
            }
            for (button, hex) in buttons where hex == nil {
                let custom = !matched && !current.isEmpty
                button.backgroundColor = custom ? ayuBadgeColor(hex: current) : UIColor(red: 0.45, green: 0.42, blue: 0.55, alpha: 1.0)
                button.layer.borderColor = custom ? self.theme.list.itemAccentColor.cgColor : self.theme.list.itemBlocksSeparatorColor.withAlphaComponent(0.6).cgColor
            }
        }
        var hexes: [String?] = allowsNone ? [""] : []
        hexes.append(contentsOf: ayuStudioPalette.map { Optional($0) })
        hexes.append(nil)
        for hex in hexes {
            let button = swatch(hex)
            buttons.append((button, hex))
            button.addTarget(self.action { [weak self] _ in
                guard let self else {
                    return
                }
                if let hex {
                    self.pushUndo()
                    set(hex)
                    self.selectionHaptic.selectionChanged()
                    refresh()
                    self.changed()
                } else {
                    let picker = UIColorPickerViewController()
                    let current = get()
                    picker.selectedColor = current.isEmpty ? .white : ayuBadgeColor(hex: current)
                    picker.supportsAlpha = true
                    picker.delegate = self
                    self.pushUndo()
                    self.colorApply = { [weak self] color in
                        set(ayuBadgeHex(color))
                        refresh()
                        self?.changed()
                    }
                    self.colorRefresh = refresh
                    self.present?(picker)
                }
            }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
        }
        refresh()
        let strip = self.horizontalStrip(buttons.map { $0.0 }, height: side + 8.0, inset: 2.0)
        container.addSubview(strip)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            label.topAnchor.constraint(equalTo: container.topAnchor, constant: 8.0),
            strip.leadingAnchor.constraint(equalTo: container.leadingAnchor, constant: -2.0),
            strip.trailingAnchor.constraint(equalTo: container.trailingAnchor, constant: 2.0),
            strip.topAnchor.constraint(equalTo: label.bottomAnchor, constant: 6.0),
            strip.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -4.0)
        ])
        return container
    }

    private func chipsRow(_ titles: [(String, UIFont?)], selected: @escaping () -> Int, change: @escaping (Int) -> Void) -> UIView {
        var chips: [UIButton] = []
        let refresh: () -> Void = { [weak self] in
            guard let self else {
                return
            }
            let index = selected()
            for (i, chip) in chips.enumerated() {
                let on = i == index
                chip.backgroundColor = on ? self.theme.list.itemAccentColor : self.theme.list.blocksBackgroundColor
                chip.configuration?.baseForegroundColor = on ? self.theme.list.itemCheckColors.foregroundColor : self.theme.list.itemPrimaryTextColor
            }
        }
        for (index, item) in titles.enumerated() {
            let chip = UIButton(type: .custom)
            var configuration = UIButton.Configuration.plain()
            configuration.attributedTitle = AttributedString(item.0, attributes: AttributeContainer([.font: item.1 ?? ayuUIFont(14.0, .medium)]))
            configuration.contentInsets = NSDirectionalEdgeInsets(top: 4.0, leading: 12.0, bottom: 4.0, trailing: 12.0)
            configuration.titleLineBreakMode = .byClipping
            chip.configuration = configuration
            chip.layer.cornerRadius = 15.0
            chip.clipsToBounds = true
            chip.translatesAutoresizingMaskIntoConstraints = false
            chip.heightAnchor.constraint(equalToConstant: 30.0).isActive = true
            chip.addTarget(self.action { [weak self] _ in
                guard let self else {
                    return
                }
                self.pushUndo()
                change(index)
                self.selectionHaptic.selectionChanged()
                refresh()
                self.changed()
            }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
            chips.append(chip)
        }
        refresh()
        let strip = self.horizontalStrip(chips, height: 42.0)
        let container = UIView()
        container.addSubview(strip)
        NSLayoutConstraint.activate([
            strip.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            strip.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            strip.topAnchor.constraint(equalTo: container.topAnchor),
            strip.bottomAnchor.constraint(equalTo: container.bottomAnchor)
        ])
        return container
    }

    private func textFieldRow(_ layerId: String, text: String) -> UIView {
        let container = UIView()
        let field = UITextField()
        field.translatesAutoresizingMaskIntoConstraints = false
        field.text = text
        field.placeholder = self.L("TextPlaceholder")
        field.font = ayuUIFont(16.0)
        field.textColor = self.theme.list.itemPrimaryTextColor
        field.backgroundColor = self.theme.list.blocksBackgroundColor
        field.layer.cornerRadius = 10.0
        field.layer.cornerCurve = .continuous
        field.leftView = UIView(frame: CGRect(x: 0.0, y: 0.0, width: 12.0, height: 1.0))
        field.leftViewMode = .always
        field.clearButtonMode = .whileEditing
        field.returnKeyType = .done
        field.autocorrectionType = .no
        field.keyboardAppearance = self.theme.overallDarkAppearance ? .dark : .light
        field.delegate = self
        field.addTarget(self.action { [weak self] _ in
            self?.pushUndo()
        }, action: #selector(AyuStudioAction.run(_:)), for: .editingDidBegin)
        field.addTarget(self.action { [weak self, weak field] _ in
            guard let self, let field else {
                return
            }
            let value = String((field.text ?? "").prefix(40))
            self.updateLayer(layerId) { $0.text = value }
            self.changed()
        }, action: #selector(AyuStudioAction.run(_:)), for: .editingChanged)
        field.addTarget(self.action { [weak self] _ in
            guard let self else {
                return
            }
            if let last = self.undoStack.last, last == self.document {
                self.undoStack.removeLast()
            }
            DispatchQueue.main.async {
                self.rebuild()
                self.changed()
            }
        }, action: #selector(AyuStudioAction.run(_:)), for: .editingDidEnd)
        container.addSubview(field)
        NSLayoutConstraint.activate([
            field.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            field.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            field.topAnchor.constraint(equalTo: container.topAnchor, constant: 8.0),
            field.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -6.0),
            field.heightAnchor.constraint(equalToConstant: 42.0)
        ])
        return container
    }

    private func symbolGrid(_ layerId: String) -> UIView {
        var buttons: [(UIButton, String)] = []
        let refresh: () -> Void = { [weak self] in
            guard let self else {
                return
            }
            let current = self.layer(layerId)?.symbol ?? ""
            for (button, name) in buttons {
                let on = name == current
                button.backgroundColor = on ? self.theme.list.itemAccentColor : self.theme.list.blocksBackgroundColor
                button.tintColor = on ? self.theme.list.itemCheckColors.foregroundColor : self.theme.list.itemPrimaryTextColor
            }
        }
        for name in ayuStudioSymbols {
            let button = UIButton(type: .system)
            button.setImage(UIImage(systemName: name, withConfiguration: UIImage.SymbolConfiguration(pointSize: 15.0, weight: .semibold)), for: .normal)
            button.layer.cornerRadius = 10.0
            button.translatesAutoresizingMaskIntoConstraints = false
            NSLayoutConstraint.activate([
                button.widthAnchor.constraint(equalToConstant: 40.0),
                button.heightAnchor.constraint(equalToConstant: 36.0)
            ])
            button.addTarget(self.action { [weak self] _ in
                guard let self else {
                    return
                }
                self.pushUndo()
                self.updateLayer(layerId) { $0.symbol = name }
                self.selectionHaptic.selectionChanged()
                refresh()
                self.changed()
            }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
            buttons.append((button, name))
        }
        refresh()
        var columns: [UIView] = []
        var index = 0
        while index < buttons.count {
            let column = UIStackView(arrangedSubviews: buttons[index ..< min(buttons.count, index + 2)].map { $0.0 })
            column.axis = .vertical
            column.spacing = 6.0
            columns.append(column)
            index += 2
        }
        let strip = self.horizontalStrip(columns, height: 84.0)
        let container = UIView()
        container.addSubview(strip)
        NSLayoutConstraint.activate([
            strip.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            strip.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            strip.topAnchor.constraint(equalTo: container.topAnchor, constant: 6.0),
            strip.bottomAnchor.constraint(equalTo: container.bottomAnchor, constant: -2.0)
        ])
        return container
    }

    private func thumbnail(_ document: AyuBadgeDocument) -> UIImage {
        let zoom = min(104.0 / CGFloat(document.width), 34.0 / CGFloat(document.height))
        return AyuBadgeRenderer.image(document, scale: zoom * UIScreen.main.scale, phase: 0.25)
    }

    private func tile(_ image: UIImage, title: String, highlighted: Bool, checked: Bool, tap: @escaping () -> Void, longPress: (() -> Void)?) -> UIView {
        let button = UIButton(type: .custom)
        button.translatesAutoresizingMaskIntoConstraints = false
        button.backgroundColor = UIColor(red: 0.07, green: 0.07, blue: 0.09, alpha: 1.0)
        button.layer.cornerRadius = 12.0
        button.layer.cornerCurve = .continuous
        button.layer.borderWidth = highlighted ? 2.0 : 0.0
        button.layer.borderColor = self.theme.list.itemAccentColor.cgColor
        let imageView = UIImageView(image: image)
        imageView.contentMode = image.size.width < 40.0 ? .center : .scaleAspectFit
        imageView.translatesAutoresizingMaskIntoConstraints = false
        imageView.isUserInteractionEnabled = false
        button.addSubview(imageView)
        let label = self.makeLabel(title, size: 12.0, weight: .medium, color: self.theme.list.itemSecondaryTextColor)
        label.textAlignment = .center
        label.lineBreakMode = .byTruncatingTail
        let container = UIView()
        container.translatesAutoresizingMaskIntoConstraints = false
        container.addSubview(button)
        container.addSubview(label)
        NSLayoutConstraint.activate([
            container.widthAnchor.constraint(equalToConstant: 120.0),
            button.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            button.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            button.topAnchor.constraint(equalTo: container.topAnchor),
            button.heightAnchor.constraint(equalToConstant: 52.0),
            imageView.centerXAnchor.constraint(equalTo: button.centerXAnchor),
            imageView.centerYAnchor.constraint(equalTo: button.centerYAnchor),
            imageView.widthAnchor.constraint(equalToConstant: 104.0),
            imageView.heightAnchor.constraint(equalToConstant: 34.0),
            label.leadingAnchor.constraint(equalTo: container.leadingAnchor),
            label.trailingAnchor.constraint(equalTo: container.trailingAnchor),
            label.topAnchor.constraint(equalTo: button.bottomAnchor, constant: 4.0),
            label.bottomAnchor.constraint(equalTo: container.bottomAnchor)
        ])
        if checked {
            let check = UIImageView(image: UIImage(systemName: "checkmark.circle.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 15.0, weight: .bold)))
            check.tintColor = self.theme.list.itemAccentColor
            check.backgroundColor = .white
            check.layer.cornerRadius = 8.0
            check.clipsToBounds = true
            check.translatesAutoresizingMaskIntoConstraints = false
            button.addSubview(check)
            NSLayoutConstraint.activate([
                check.topAnchor.constraint(equalTo: button.topAnchor, constant: 4.0),
                check.trailingAnchor.constraint(equalTo: button.trailingAnchor, constant: -4.0)
            ])
        }
        button.addTarget(self.action { _ in
            tap()
        }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
        if let longPress {
            let recognizer = UILongPressGestureRecognizer(target: self.action { sender in
                if let recognizer = sender as? UILongPressGestureRecognizer, recognizer.state == .began {
                    UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                    longPress()
                }
            }, action: #selector(AyuStudioAction.run(_:)))
            button.addGestureRecognizer(recognizer)
        }
        return container
    }

    private func galleryMenu(_ target: AyuBadgeDocument, source: UIView) {
        let sheet = UIAlertController(title: target.name, message: nil, preferredStyle: .actionSheet)
        let personal = AyuGramPersonalization.shared.settings
        if !(personal.appBadgeEnabled && personal.appBadgeStudio == target.id) {
            sheet.addAction(UIAlertAction(title: self.L("Use"), style: .default, handler: { [weak self] _ in
                AyuGramPersonalization.shared.update { settings in
                    settings.appBadgeStudio = target.id
                    settings.appBadgeEnabled = true
                }
                self?.toast?(self?.L("Applied") ?? "")
                self?.rebuild()
            }))
        }
        sheet.addAction(UIAlertAction(title: self.L("Duplicate"), style: .default, handler: { [weak self] _ in
            guard let self else {
                return
            }
            let copy = AyuBadgeStore.shared.duplicate(target, name: target.name + " 2")
            self.confirmLeave {
                self.open(copy, saved: copy)
            }
        }))
        sheet.addAction(UIAlertAction(title: self.L("ShareFile"), style: .default, handler: { [weak self] _ in
            self?.shareFile(target, source: source)
        }))
        sheet.addAction(UIAlertAction(title: self.L("ShareGhostgram"), style: .default, handler: { [weak self] _ in
            self?.shareGhostgram(target, source: source)
        }))
        sheet.addAction(UIAlertAction(title: self.L("CopyCode"), style: .default, handler: { [weak self] _ in
            self?.copyCode(target)
        }))
        sheet.addAction(UIAlertAction(title: self.L("Delete"), style: .destructive, handler: { [weak self] _ in
            self?.confirmDelete(target)
        }))
        sheet.addAction(UIAlertAction(title: self.L("Cancel"), style: .cancel, handler: nil))
        sheet.popoverPresentationController?.sourceView = source
        sheet.popoverPresentationController?.sourceRect = source.bounds
        self.present?(sheet)
    }

    private func layerTitle(_ layer: AyuBadgeLayer) -> String {
        switch layer.kind {
        case .text:
            let text = layer.text.trimmingCharacters(in: .whitespaces)
            return text.isEmpty ? self.L("LayerText") : text
        case .image:
            return self.L("LayerPicture")
        case .symbol:
            return self.L("LayerSymbol")
        case .logo:
            return self.L("LayerLogo")
        }
    }

    private func layerIcon(_ layer: AyuBadgeLayer) -> String {
        switch layer.kind {
        case .text:
            return "textformat"
        case .image:
            return "photo"
        case .symbol:
            return layer.symbol.isEmpty ? "star" : layer.symbol
        case .logo:
            return "paperplane.fill"
        }
    }

    private func layerRow(_ layer: AyuBadgeLayer, index: Int) -> UIView {
        let selected = layer.id == self.selectedId
        let row = UIButton(type: .custom)
        row.translatesAutoresizingMaskIntoConstraints = false
        row.backgroundColor = selected ? self.theme.list.itemAccentColor.withAlphaComponent(0.14) : .clear
        row.layer.cornerRadius = 10.0
        row.heightAnchor.constraint(equalToConstant: 44.0).isActive = true
        row.addTarget(self.action { [weak self] _ in
            self?.select(layer.id)
        }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
        let icon = UIImageView(image: UIImage(systemName: self.layerIcon(layer), withConfiguration: UIImage.SymbolConfiguration(pointSize: 15.0, weight: .semibold)))
        icon.tintColor = selected ? self.theme.list.itemAccentColor : self.theme.list.itemSecondaryTextColor
        icon.contentMode = .center
        icon.translatesAutoresizingMaskIntoConstraints = false
        let label = self.makeLabel("\(self.document.layers.count - index). " + self.layerTitle(layer), size: 15.0, weight: selected ? .semibold : .regular)
        label.lineBreakMode = .byTruncatingTail
        label.alpha = layer.hidden ? 0.45 : 1.0
        row.addSubview(icon)
        row.addSubview(label)
        var controls: [UIButton] = []
        let items: [(String, Bool, () -> Void)] = [
            (layer.hidden ? "eye.slash" : "eye", true, { [weak self] in
                guard let self else {
                    return
                }
                self.pushUndo()
                self.updateLayer(layer.id) { $0.hidden = !$0.hidden }
                self.rebuild()
                self.changed()
            }),
            ("chevron.up", index < self.document.layers.count - 1, { [weak self] in
                self?.moveLayer(layer.id, by: 1)
            }),
            ("chevron.down", index > 0, { [weak self] in
                self?.moveLayer(layer.id, by: -1)
            }),
            ("trash", true, { [weak self] in
                self?.deleteLayer(layer.id)
            })
        ]
        for (symbol, enabled, handler) in items {
            let button = UIButton(type: .system)
            button.setImage(UIImage(systemName: symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: 14.0, weight: .semibold)), for: .normal)
            button.tintColor = symbol == "trash" ? self.theme.list.itemDestructiveColor : self.theme.list.itemAccentColor
            button.isEnabled = enabled
            button.alpha = enabled ? 1.0 : 0.3
            button.translatesAutoresizingMaskIntoConstraints = false
            button.addTarget(self.action { _ in
                handler()
            }, action: #selector(AyuStudioAction.run(_:)), for: .touchUpInside)
            row.addSubview(button)
            controls.append(button)
        }
        NSLayoutConstraint.activate([
            icon.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 8.0),
            icon.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            icon.widthAnchor.constraint(equalToConstant: 24.0),
            label.leadingAnchor.constraint(equalTo: icon.trailingAnchor, constant: 10.0),
            label.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            label.trailingAnchor.constraint(lessThanOrEqualTo: controls[0].leadingAnchor, constant: -6.0)
        ])
        var trailing = row.trailingAnchor
        for button in controls.reversed() {
            NSLayoutConstraint.activate([
                button.trailingAnchor.constraint(equalTo: trailing, constant: -2.0),
                button.centerYAnchor.constraint(equalTo: row.centerYAnchor),
                button.widthAnchor.constraint(equalToConstant: 36.0),
                button.heightAnchor.constraint(equalToConstant: 36.0)
            ])
            trailing = button.leadingAnchor
        }
        return row
    }

    private func deleteLayer(_ id: String) {
        guard self.document.layers.contains(where: { $0.id == id }) else {
            return
        }
        self.pushUndo()
        self.document.layers.removeAll { $0.id == id }
        if self.selectedId == id {
            self.selectedId = nil
        }
        self.selectionHaptic.selectionChanged()
        self.rebuild()
        self.changed()
    }

    private func moveLayer(_ id: String, by delta: Int) {
        guard let index = self.document.layers.firstIndex(where: { $0.id == id }) else {
            return
        }
        let target = index + delta
        guard target >= 0, target < self.document.layers.count else {
            return
        }
        self.pushUndo()
        self.document.layers.swapAt(index, target)
        self.selectionHaptic.selectionChanged()
        self.rebuild()
        self.changed()
    }

    private static func percent(_ value: Double) -> String {
        return "\(Int((value * 100.0).rounded()))%"
    }

    private static func points(_ value: Double) -> String {
        return String(format: "%.1f", value)
    }

    private func layerInspector(_ layer: AyuBadgeLayer) -> [UIView] {
        let id = layer.id
        var rows: [UIView] = []
        let weights = [self.L("WeightRegular"), self.L("WeightMedium"), self.L("WeightSemibold"), self.L("WeightBold"), self.L("WeightHeavy")]
        switch layer.kind {
        case .text:
            rows.append(self.textFieldRow(id, text: layer.text))
            let customFamily = AyuGramPersonalization.shared.settings.customFontFamily
            let families = AyuBadgeRenderer.fontFamilies.filter { family in
                if family == "custom" {
                    return !customFamily.isEmpty
                }
                if family.isEmpty || family == "rounded" || family == "serif" || family == "mono" || AyuGramBundledFonts.font(id: family) != nil {
                    return true
                }
                return !UIFont.fontNames(forFamilyName: family).isEmpty
            }
            let titles: [(String, UIFont?)] = families.map { family in
                var probe = AyuBadgeLayer(kind: .text)
                probe.font = family
                probe.size = 14.0
                probe.weight = 2
                switch family {
                case "":
                    return (self.L("FontSystem"), nil)
                case "rounded":
                    return (self.L("FontRounded"), AyuBadgeRenderer.font(probe))
                case "serif":
                    return (self.L("FontSerif"), AyuBadgeRenderer.font(probe))
                case "mono":
                    return (self.L("FontMono"), AyuBadgeRenderer.font(probe))
                case "custom":
                    return (self.L("FontCustom"), AyuBadgeRenderer.font(probe))
                default:
                    return (AyuGramBundledFonts.font(id: family)?.title ?? family, AyuBadgeRenderer.font(probe))
                }
            }
            rows.append(self.chipsRow(titles, selected: { [weak self] in
                families.firstIndex(of: self?.layer(id)?.font ?? "") ?? 0
            }, change: { [weak self] index in
                self?.updateLayer(id) { $0.font = families[index] }
            }))
            rows.append(self.segmentedRow(weights, selected: layer.weight, change: { [weak self] index in
                self?.updateLayer(id) { $0.weight = index }
            }))
            rows.append(self.switchRow(self.L("Italic"), isOn: layer.italic, change: { [weak self] value in
                self?.updateLayer(id) { $0.italic = value }
            }))
            rows.append(self.sliderRow(self.L("FontSize"), value: layer.size, range: 6.0 ... 26.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.size = value }
            }))
            rows.append(self.sliderRow(self.L("Spacing"), value: layer.tracking, range: -2.0 ... 6.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.tracking = value }
            }))
        case .symbol:
            rows.append(self.symbolGrid(id))
            rows.append(self.segmentedRow(weights, selected: layer.weight, change: { [weak self] index in
                self?.updateLayer(id) { $0.weight = index }
            }))
            rows.append(self.sliderRow(self.L("FontSize"), value: layer.size, range: 5.0 ... 24.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.size = value }
            }))
        case .logo:
            rows.append(self.sliderRow(self.L("FontSize"), value: layer.size, range: 5.0 ... 24.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.size = value }
            }))
        case .image:
            rows.append(self.buttonsRow([
                (self.L("Replace"), "photo.on.rectangle", false, { [weak self] in
                    self?.replacePictureId = id
                    self?.pickPicture()
                }),
                (self.L("Cover"), "rectangle.inset.filled", false, { [weak self] in
                    guard let self else {
                        return
                    }
                    self.pushUndo()
                    let side = max(8.0, self.document.height - 5.0)
                    let factor = max(self.document.width / side, self.document.height / side)
                    self.updateLayer(id) { layer in
                        layer.fill = true
                        layer.corner = 0.0
                        layer.x = 0.0
                        layer.y = 0.0
                        layer.rotation = 0.0
                        layer.scale = factor
                    }
                    if let index = self.document.layers.firstIndex(where: { $0.id == id }) {
                        let moved = self.document.layers.remove(at: index)
                        self.document.layers.insert(moved, at: 0)
                    }
                    self.rebuild()
                    self.changed()
                })
            ]))
            rows.append(self.switchRow(self.L("Crop"), isOn: layer.fill, change: { [weak self] value in
                self?.updateLayer(id) { $0.fill = value }
            }))
            rows.append(self.sliderRow(self.L("PictureCorners"), value: layer.corner, range: 0.0 ... 0.5, format: { AyuBadgeStudioView.percent($0 * 2.0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.corner = value }
            }))
            rows.append(self.colorRow(self.L("Tint"), allowsNone: true, get: { [weak self] in
                self?.layer(id)?.tint ?? ""
            }, set: { [weak self] hex in
                self?.updateLayer(id) { $0.tint = hex }
            }))
        }
        if layer.kind != .image {
            rows.append(self.colorRow(layer.kind == .logo ? self.L("LogoColor") : self.L("Color"), allowsNone: false, get: { [weak self] in
                self?.layer(id)?.color ?? "FFFFFF"
            }, set: { [weak self] hex in
                self?.updateLayer(id) { $0.color = hex }
            }))
            rows.append(self.colorRow(layer.kind == .logo ? self.L("LogoColor2") : self.L("GradientColor"), allowsNone: true, get: { [weak self] in
                self?.layer(id)?.color2 ?? ""
            }, set: { [weak self] hex in
                self?.updateLayer(id) { $0.color2 = hex }
            }))
        }
        if layer.kind == .text {
            rows.append(self.sliderRow(self.L("Outline"), value: layer.stroke, range: 0.0 ... 4.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.stroke = value }
            }))
            rows.append(self.colorRow(self.L("OutlineColor"), allowsNone: false, get: { [weak self] in
                self?.layer(id)?.strokeColor ?? "000000"
            }, set: { [weak self] hex in
                self?.updateLayer(id) { $0.strokeColor = hex }
            }))
        }
        rows.append(self.sliderRow(self.L("Glow"), value: layer.glow, range: 0.0 ... 10.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
            self?.updateLayer(id) { $0.glow = value }
        }))
        rows.append(self.colorRow(self.L("GlowColor"), allowsNone: false, get: { [weak self] in
            self?.layer(id)?.glowColor ?? "FFFFFF"
        }, set: { [weak self] hex in
            self?.updateLayer(id) { $0.glowColor = hex }
        }))
        rows.append(self.sliderRow(self.L("Shadow"), value: layer.shadow, range: 0.0 ... 8.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
            self?.updateLayer(id) { $0.shadow = value }
        }))
        rows.append(self.sliderRow(self.L("Scale"), value: layer.scale, range: 0.2 ... 6.0, format: { String(format: "×%.2f", $0) }, change: { [weak self] value in
            self?.updateLayer(id) { $0.scale = value }
        }))
        rows.append(self.sliderRow(self.L("Rotation"), value: layer.rotation, range: -180.0 ... 180.0, format: { "\(Int($0.rounded()))°" }, change: { [weak self] value in
            self?.updateLayer(id) { $0.rotation = value }
        }))
        rows.append(self.sliderRow(self.L("Opacity"), value: layer.opacity, range: 0.0 ... 1.0, format: { AyuBadgeStudioView.percent($0) }, change: { [weak self] value in
            self?.updateLayer(id) { $0.opacity = value }
        }))
        let motionHeader = UIView()
        let motionLabel = self.makeLabel(self.L("Motion"), size: 15.0, weight: .semibold)
        motionHeader.addSubview(motionLabel)
        NSLayoutConstraint.activate([
            motionHeader.heightAnchor.constraint(equalToConstant: 34.0),
            motionLabel.leadingAnchor.constraint(equalTo: motionHeader.leadingAnchor),
            motionLabel.bottomAnchor.constraint(equalTo: motionHeader.bottomAnchor, constant: -4.0)
        ])
        rows.append(motionHeader)
        let motionTitles: [(String, UIFont?)] = (0 ..< AyuBadgeLayer.motionCount).map { (self.L("Motion\($0)"), nil) }
        rows.append(self.chipsRow(motionTitles, selected: { [weak self] in
            return self?.layer(id)?.motion ?? 0
        }, change: { [weak self] index in
            guard let self else {
                return
            }
            let before = self.layer(id)?.motion ?? 0
            self.updateLayer(id) { $0.motion = index }
            if index != 0 {
                self.playing = true
            }
            if (before == 0) != (index == 0) {
                DispatchQueue.main.async {
                    self.rebuild()
                }
            }
        }))
        if layer.motion != 0 {
            rows.append(self.sliderRow(self.L("MotionAmount"), value: layer.motionAmount, range: 0.2 ... 2.0, format: { String(format: "×%.1f", $0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.motionAmount = value }
            }))
            rows.append(self.sliderRow(self.L("MotionDelay"), value: layer.motionDelay, range: 0.0 ... 1.0, format: { AyuBadgeStudioView.percent($0) }, change: { [weak self] value in
                self?.updateLayer(id) { $0.motionDelay = value }
            }))
        }
        rows.append(self.buttonsRow([
            (self.L("Center"), "align.horizontal.center", false, { [weak self] in
                guard let self else {
                    return
                }
                self.pushUndo()
                self.updateLayer(id) { layer in
                    layer.x = 0.0
                    layer.y = 0.0
                }
                self.changed()
            }),
            (self.L("Duplicate"), "plus.square.on.square", false, { [weak self] in
                guard let self, let source = self.layer(id) else {
                    return
                }
                if self.document.layers.count >= AyuBadgeDocument.maxLayers {
                    self.toast?(self.L("LimitLayers"))
                    return
                }
                if source.kind == .image && self.document.pictureCount >= AyuBadgeDocument.maxPictures {
                    self.toast?(self.L("LimitPictures"))
                    return
                }
                self.pushUndo()
                var copy = source
                copy.id = UUID().uuidString.lowercased()
                copy.x += 6.0
                copy.y += 2.0
                if let index = self.document.layers.firstIndex(where: { $0.id == id }) {
                    self.document.layers.insert(copy, at: index + 1)
                }
                self.selectedId = copy.id
                self.rebuild()
                self.changed()
            }),
            (layer.hidden ? self.L("Show") : self.L("Hide"), layer.hidden ? "eye" : "eye.slash", false, { [weak self] in
                guard let self else {
                    return
                }
                self.pushUndo()
                self.updateLayer(id) { $0.hidden = !$0.hidden }
                self.rebuild()
                self.changed()
            }),
            (self.L("Delete"), "trash", true, { [weak self] in
                guard let self else {
                    return
                }
                self.pushUndo()
                self.document.layers.removeAll { $0.id == id }
                self.selectedId = nil
                self.rebuild()
                self.changed()
            })
        ]))
        return rows
    }

    private func backgroundInspector() -> [UIView] {
        var rows: [UIView] = []
        rows.append(self.segmentedRow([self.L("BgNone"), self.L("BgColor"), self.L("BgGradient"), self.L("BgAurora")], selected: self.document.background, change: { [weak self] index in
            guard let self else {
                return
            }
            self.document.background = index
            if index >= 2 && self.document.colors.count < 2 {
                self.document.colors.append("5B3FA8")
            }
            if index == 3 && self.document.colors.count < 3 {
                self.document.colors.append("101018")
            }
        }))
        let background = self.document.background
        if background != 0 {
            let count = background == 1 ? 1 : min(3, self.document.colors.count)
            for index in 0 ..< count {
                rows.append(self.colorRow(count == 1 ? self.L("Color") : self.L("Color") + " \(index + 1)", allowsNone: false, get: { [weak self] in
                    guard let self, index < self.document.colors.count else {
                        return "000000"
                    }
                    return self.document.colors[index]
                }, set: { [weak self] hex in
                    guard let self else {
                        return
                    }
                    while self.document.colors.count <= index {
                        self.document.colors.append(hex)
                    }
                    self.document.colors[index] = hex
                }))
            }
            if background == 2 {
                rows.append(self.switchRow(self.L("ThirdColor"), isOn: self.document.colors.count >= 3, structural: true, change: { [weak self] value in
                    guard let self else {
                        return
                    }
                    if value {
                        if self.document.colors.count < 3 {
                            self.document.colors.append("FF7A00")
                        }
                    } else {
                        self.document.colors = Array(self.document.colors.prefix(2))
                    }
                }))
                rows.append(self.sliderRow(self.L("Angle"), value: self.document.angle, range: 0.0 ... 360.0, format: { "\(Int($0.rounded()))°" }, change: { [weak self] value in
                    self?.document.angle = value
                }))
            }
        }
        rows.append(self.sliderRow(self.L("Corners"), value: self.document.corner, range: 0.0 ... 1.0, format: { AyuBadgeStudioView.percent($0) }, change: { [weak self] value in
            self?.document.corner = value
        }))
        rows.append(self.sliderRow(self.L("Border"), value: self.document.border, range: 0.0 ... 3.0, format: { AyuBadgeStudioView.points($0) }, change: { [weak self] value in
            self?.document.border = value
        }))
        rows.append(self.colorRow(self.L("BorderColor"), allowsNone: false, get: { [weak self] in
            self?.document.borderColor ?? "FFFFFF"
        }, set: { [weak self] hex in
            self?.document.borderColor = hex
        }))
        rows.append(self.switchRow(self.L("Gloss"), isOn: self.document.gloss, change: { [weak self] value in
            self?.document.gloss = value
        }))
        rows.append(self.sliderRow(self.L("Sparkles"), value: Double(self.document.sparkles), range: 0.0 ... 40.0, format: { "\(Int($0.rounded()))" }, change: { [weak self] value in
            self?.document.sparkles = Int(value.rounded())
        }))
        rows.append(self.colorRow(self.L("SparkleColor"), allowsNone: false, get: { [weak self] in
            self?.document.sparkleColor ?? "FFFFFF"
        }, set: { [weak self] hex in
            self?.document.sparkleColor = hex
        }))
        return rows
    }

    func rebuild() {
        for view in self.stack.arrangedSubviews {
            self.stack.removeArrangedSubview(view)
            view.removeFromSuperview()
        }
        let retired = self.rowActions
        self.rowActions = []
        DispatchQueue.main.async {
            let _ = retired.count
        }
        let personal = AyuGramPersonalization.shared.settings
        let activeId = personal.appBadgeEnabled ? personal.appBadgeStudio : ""

        self.stack.addArrangedSubview(self.header(self.L("Gallery")))
        var galleryTiles: [UIView] = []
        let newTile = self.tile(UIImage(systemName: "plus", withConfiguration: UIImage.SymbolConfiguration(pointSize: 18.0, weight: .semibold))?.withTintColor(.white, renderingMode: .alwaysOriginal) ?? UIImage(), title: self.L("New"), highlighted: false, checked: false, tap: { [weak self] in
            self?.newPressed()
        }, longPress: nil)
        galleryTiles.append(newTile)
        if self.isNew {
            galleryTiles.append(self.tile(self.thumbnail(self.document), title: self.document.name, highlighted: true, checked: false, tap: {}, longPress: nil))
        }
        for document in AyuBadgeStore.shared.documents {
            let editing = document.id == self.document.id
            let shown = editing ? self.document : document
            var tileView: UIView?
            let view = self.tile(self.thumbnail(shown), title: document.name, highlighted: editing, checked: document.id == activeId, tap: { [weak self] in
                guard let self, document.id != self.document.id else {
                    return
                }
                self.confirmLeave {
                    if let fresh = AyuBadgeStore.shared.document(id: document.id) {
                        self.open(fresh, saved: fresh)
                    }
                }
            }, longPress: { [weak self] in
                guard let self, let tileView else {
                    return
                }
                self.galleryMenu(document, source: tileView)
            })
            tileView = view
            galleryTiles.append(view)
        }
        self.stack.addArrangedSubview(self.horizontalStrip(galleryTiles, height: 74.0))


        self.stack.addArrangedSubview(self.header(self.L("Layers")))
        var layerRows: [UIView] = []
        layerRows.append(self.buttonsRow([
            (self.L("AddText"), "textformat", false, { [weak self] in
                self?.addLayer(.text)
            }),
            (self.L("AddEmoji"), "face.smiling", false, { [weak self] in
                self?.addEmoji()
            }),
            (self.L("AddPicture"), "photo", false, { [weak self] in
                self?.addLayer(.image)
            }),
            (self.L("AddSymbol"), "star", false, { [weak self] in
                self?.addLayer(.symbol)
            }),
            (self.L("AddLogo"), "paperplane", false, { [weak self] in
                self?.addLayer(.logo)
            })
        ]))
        for (index, layer) in self.document.layers.enumerated().reversed() {
            layerRows.append(self.layerRow(layer, index: index))
        }
        self.stack.addArrangedSubview(self.card(layerRows))
        if self.document.layers.isEmpty {
            self.stack.addArrangedSubview(self.footer(self.L("LayersEmpty")))
        } else if self.selectedId == nil {
            self.stack.addArrangedSubview(self.footer(self.L("LayersHint")))
        }

        if let layer = self.layer(self.selectedId) {
            self.stack.addArrangedSubview(self.header(self.layerTitle(layer)))
            self.stack.addArrangedSubview(self.card(self.layerInspector(layer)))
        }

        self.stack.addArrangedSubview(self.header(self.L("Background")))
        self.stack.addArrangedSubview(self.card(self.backgroundInspector()))

        self.stack.addArrangedSubview(self.header(self.L("Size")))
        self.stack.addArrangedSubview(self.card([
            self.sliderRow(self.L("Width"), value: self.document.width, range: AyuBadgeDocument.widthRange, format: { "\(Int($0.rounded()))" }, change: { [weak self] value in
                self?.document.width = value.rounded()
            }),
            self.sliderRow(self.L("Height"), value: self.document.height, range: AyuBadgeDocument.heightRange, format: { "\(Int($0.rounded()))" }, change: { [weak self] value in
                self?.document.height = value.rounded()
            })
        ]))

        self.stack.addArrangedSubview(self.header(self.L("Animation")))
        var animationRows: [UIView] = [self.segmentedRow([self.L("AnimNone"), self.L("AnimShine"), self.L("AnimPulse"), self.L("AnimTwinkle"), self.L("AnimFlow")], selected: self.document.effect, change: { [weak self] index in
            guard let self else {
                return
            }
            self.document.effect = index
            self.playing = true
            self.phase = 0.0
        })]
        if self.document.isAnimated {
            animationRows.append(self.sliderRow(self.L("Speed"), value: self.document.speed, range: 0.25 ... 3.0, format: { String(format: "×%.2f", $0) }, change: { [weak self] value in
                self?.document.speed = value
            }))
        }
        self.stack.addArrangedSubview(self.card(animationRows))
        self.stack.addArrangedSubview(self.footer(self.L("Hint")))

        let extras = AyuBadgeRenderer.extraPresets()
        self.stack.addArrangedSubview(self.header(self.L("PresetsTemplates")))
        self.stack.addArrangedSubview(self.presetStrip(AyuBadgeRenderer.presets()))
        self.stack.addArrangedSubview(self.header(self.L("PresetsMore")))
        self.stack.addArrangedSubview(self.presetStrip(extras))
        self.stack.addArrangedSubview(self.header(self.L("PresetsClassic")))
        self.stack.addArrangedSubview(self.classicStrip(ayuGramAppBadgeStyles, personal: personal))
        self.stack.addArrangedSubview(self.header("Swiftgram"))
        self.stack.addArrangedSubview(self.classicStrip(swiftgramAppBadgeStyles, personal: personal))
        self.stack.addArrangedSubview(self.footer(self.L("PresetsFooter")))
        self.updateToolbar()
    }

    private func presetStrip(_ presets: [AyuBadgeDocument]) -> UIView {
        var tiles: [UIView] = []
        for preset in presets {
            let image: UIImage
            if let cached = self.presetImages[preset.name] {
                image = cached
            } else {
                image = self.thumbnail(preset)
                self.presetImages[preset.name] = image
            }
            tiles.append(self.tile(image, title: preset.name, highlighted: false, checked: false, tap: { [weak self] in
                guard let self else {
                    return
                }
                self.pushUndo()
                var applied = preset
                applied.id = self.document.id
                applied.name = self.isNew && self.document.sameContent(as: self.initial) ? preset.name : self.document.name
                applied.updated = self.document.updated
                self.document = applied
                self.selectedId = nil
                self.selectionHaptic.selectionChanged()
                self.rebuild()
                self.changed()
            }, longPress: nil))
        }
        return self.horizontalStrip(tiles, height: 74.0)
    }

    private func classicStrip(_ styles: [(name: String, title: String)], personal: AyuGramPersonalizationSettings) -> UIView {
        let current = SGSimpleSettings.shared.customAppBadge
        var tiles: [UIView] = []
        for style in styles where !style.name.hasSuffix("DuckyAppBadge") || SGSimpleSettings.shared.duckyAppIconAvailable {
            let key = "classic:" + style.name
            let image: UIImage
            if let cached = self.presetImages[key] {
                image = cached
            } else {
                image = ayuGramAppBadgeImage(style: style.name, scale: UIScreen.main.scale * 2.0)
                self.presetImages[key] = image
            }
            let checked = !personal.appBadgeEnabled && (current == style.name || (current.isEmpty && style.name == ayuGramAppBadgeStyles[0].name))
            tiles.append(self.tile(image, title: style.title, highlighted: false, checked: checked, tap: { [weak self] in
                guard let self else {
                    return
                }
                SGSimpleSettings.shared.customAppBadge = style.name
                self.selectionHaptic.selectionChanged()
                if AyuGramPersonalization.shared.settings.appBadgeEnabled {
                    AyuGramPersonalization.shared.update { $0.appBadgeEnabled = false }
                } else {
                    NotificationCenter.default.post(name: AyuGramPersonalization.didChange, object: nil)
                }
                self.rebuild()
            }, longPress: nil))
        }
        return self.horizontalStrip(tiles, height: 74.0)
    }
}

final class AyuBadgeStudioController: ViewController {
    private let context: AccountContext
    private let presentationData: PresentationData
    private let studio: AyuBadgeStudioView

    init(context: AccountContext) {
        self.context = context
        self.presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let locale = self.presentationData.strings.baseLanguageCode
        self.studio = AyuBadgeStudioView(theme: self.presentationData.theme, locale: locale)
        super.init(navigationBarPresentationData: NavigationBarPresentationData(presentationData: self.presentationData))
        self.title = i18n("Ayu.BadgeStudio.Title", locale)
        self.statusBar.statusBarStyle = self.presentationData.theme.rootController.statusBarStyle.style
        self.navigationItem.backBarButtonItem = UIBarButtonItem(title: self.presentationData.strings.Common_Back, style: .plain, target: nil, action: nil)
        self.navigationItem.setRightBarButton(UIBarButtonItem(title: self.presentationData.strings.Common_Save, style: .done, target: self, action: #selector(self.savePressed)), animated: false)
        self.studio.present = { [weak self] controller in
            self?.present(controller, animated: true, completion: nil)
        }
        self.studio.toast = { [weak self] text in
            guard let self, !text.isEmpty else {
                return
            }
            self.present(UndoOverlayController(presentationData: self.presentationData, content: .succeed(text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }), in: .current)
        }
        self.attemptNavigation = { [weak self] proceed in
            guard let self, self.studio.isDirty else {
                return true
            }
            let strings = self.presentationData.strings
            self.present(textAlertController(context: self.context, title: nil, text: i18n("Ayu.BadgeStudio.ExitText", locale), actions: [
                TextAlertAction(type: .defaultAction, title: strings.Common_Save, action: { [weak self] in
                    self?.studio.save()
                    proceed()
                }),
                TextAlertAction(type: .destructiveAction, title: i18n("Ayu.BadgeStudio.Discard", locale), action: { [weak self] in
                    self?.studio.discard()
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

    @objc private func savePressed() {
        self.view.endEditing(true)
        self.studio.save()
    }

    override func loadDisplayNode() {
        self.displayNode = ASDisplayNode()
        self.displayNode.backgroundColor = self.presentationData.theme.list.blocksBackgroundColor
        self.displayNodeDidLoad()
        self.displayNode.view.addSubview(self.studio)
    }

    override func containerLayoutUpdated(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        super.containerLayoutUpdated(layout, transition: transition)
        let top = self.navigationLayout(layout: layout).navigationFrame.maxY
        self.studio.frame = CGRect(x: 0.0, y: top, width: layout.size.width, height: max(0.0, layout.size.height - top))
    }
}

public func ayuGramBadgeStudioController(context: AccountContext) -> ViewController {
    return AyuBadgeStudioController(context: context)
}
