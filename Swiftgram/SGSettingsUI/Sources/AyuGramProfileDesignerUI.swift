import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import UndoUI
import SGSimpleSettings
import SGStrings
import AyuGramProfileExtras

private func ayuDesignerElementTitle(_ element: String, locale: String) -> String {
    if AyuGramProfileDesigner.isSticker(element) {
        return i18n("Ayu.Designer.Element.media", locale)
    }
    return i18n("Ayu.Designer.Element." + element, locale)
}

private final class AyuProfileDesignerPanel: UIView {
    private let locale: String
    private let accent: UIColor
    private let blur: UIVisualEffectView
    private let titleLabel = UILabel()
    private let mediaButton = UIButton(type: .system)
    private let deleteButton = UIButton(type: .system)
    private let hideButton = UIButton(type: .system)
    private let resetButton = UIButton(type: .system)
    private let opacityIcon = UIImageView()
    private let opacitySlider = UISlider()
    private let resetAllButton = UIButton(type: .system)
    private let cancelButton = UIButton(type: .system)
    private let saveButton = UIButton(type: .system)
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let allowsMedia: Bool
    private var observer: NSObjectProtocol?
    private var finished = false
    private var lastRefreshState: (selected: String?, hidden: Bool, alpha: Float, hasDraft: Bool, status: String?)?

    var statusText: String? {
        didSet {
            if self.statusText != oldValue {
                self.refresh()
            }
        }
    }

    var cancel: (() -> Void)?
    var save: (() -> Void)?
    var addMedia: (() -> Void)?
    var deleteMedia: ((String) -> Void)?

    init(locale: String, theme: PresentationTheme, allowsMedia: Bool) {
        self.locale = locale
        self.accent = theme.list.itemAccentColor
        self.allowsMedia = allowsMedia
        self.blur = UIVisualEffectView(effect: UIBlurEffect(style: theme.overallDarkAppearance ? .systemThickMaterialDark : .systemThickMaterialLight))
        super.init(frame: CGRect())

        self.blur.layer.cornerRadius = 24.0
        self.blur.layer.cornerCurve = .continuous
        self.blur.clipsToBounds = true
        self.addSubview(self.blur)
        self.layer.shadowColor = UIColor.black.cgColor
        self.layer.shadowOpacity = 0.3
        self.layer.shadowRadius = 18.0
        self.layer.shadowOffset = CGSize(width: 0.0, height: 6.0)

        let primary = theme.list.itemPrimaryTextColor
        self.titleLabel.font = ayuUIFont(15.0, .semibold)
        self.titleLabel.textColor = primary
        self.titleLabel.adjustsFontSizeToFitWidth = true
        self.titleLabel.minimumScaleFactor = 0.7

        for (button, symbol) in [(self.mediaButton, "photo.badge.plus"), (self.deleteButton, "trash"), (self.hideButton, "eye.slash"), (self.resetButton, "arrow.counterclockwise")] {
            button.setImage(UIImage(systemName: symbol, withConfiguration: UIImage.SymbolConfiguration(pointSize: 17.0, weight: .semibold)), for: .normal)
            button.tintColor = self.accent
        }
        self.deleteButton.tintColor = theme.list.itemDestructiveColor
        self.mediaButton.isHidden = !allowsMedia
        self.mediaButton.addTarget(self, action: #selector(self.mediaPressed), for: .touchUpInside)
        self.deleteButton.addTarget(self, action: #selector(self.deletePressed), for: .touchUpInside)
        self.hideButton.addTarget(self, action: #selector(self.hidePressed), for: .touchUpInside)
        self.resetButton.addTarget(self, action: #selector(self.resetPressed), for: .touchUpInside)

        self.opacityIcon.image = UIImage(systemName: "circle.lefthalf.filled", withConfiguration: UIImage.SymbolConfiguration(pointSize: 15.0, weight: .medium))
        self.opacityIcon.tintColor = theme.list.itemSecondaryTextColor
        self.opacityIcon.contentMode = .center
        self.opacitySlider.minimumValue = 0.05
        self.opacitySlider.maximumValue = 1.0
        self.opacitySlider.minimumTrackTintColor = self.accent
        self.opacitySlider.addTarget(self, action: #selector(self.opacityChanged), for: .valueChanged)

        self.resetAllButton.setTitle(i18n("Ayu.Designer.ResetAll", locale), for: .normal)
        self.resetAllButton.tintColor = theme.list.itemDestructiveColor
        self.resetAllButton.titleLabel?.font = ayuUIFont(15.0, .medium)
        self.resetAllButton.addTarget(self, action: #selector(self.resetAllPressed), for: .touchUpInside)

        self.cancelButton.setTitle(i18n("Ayu.Designer.Cancel", locale), for: .normal)
        self.cancelButton.tintColor = primary
        self.cancelButton.titleLabel?.font = ayuUIFont(16.0, .medium)
        self.cancelButton.addTarget(self, action: #selector(self.cancelPressed), for: .touchUpInside)

        self.saveButton.setTitle(i18n("Ayu.Designer.Save", locale), for: .normal)
        self.saveButton.setTitleColor(.white, for: .normal)
        self.saveButton.backgroundColor = self.accent
        self.saveButton.titleLabel?.font = ayuUIFont(16.0, .semibold)
        self.saveButton.layer.cornerRadius = 14.0
        self.saveButton.layer.cornerCurve = .continuous
        self.saveButton.addTarget(self, action: #selector(self.savePressed), for: .touchUpInside)
        self.spinner.color = .white
        self.spinner.hidesWhenStopped = true
        self.saveButton.addSubview(self.spinner)

        for view in [self.titleLabel, self.mediaButton, self.deleteButton, self.hideButton, self.resetButton, self.opacityIcon, self.opacitySlider, self.resetAllButton, self.cancelButton, self.saveButton] as [UIView] {
            self.blur.contentView.addSubview(view)
        }

        self.observer = NotificationCenter.default.addObserver(forName: AyuGramProfileDesigner.didChange, object: nil, queue: .main, using: { [weak self] _ in
            self?.refresh()
        })
        self.refresh()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        if let observer = self.observer {
            NotificationCenter.default.removeObserver(observer)
        }
    }

    var isFinished: Bool {
        return self.finished
    }

    func markFinished() {
        self.finished = true
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if self.window == nil && !self.finished {
            self.finished = true
            AyuGramProfileDesigner.shared.end()
        }
    }

    func setBusy(_ busy: Bool) {
        self.saveButton.isEnabled = !busy
        self.cancelButton.isEnabled = !busy
        self.saveButton.setTitle(busy ? "" : i18n("Ayu.Designer.Save", self.locale), for: .normal)
        if busy {
            self.spinner.startAnimating()
        } else {
            self.spinner.stopAnimating()
        }
    }

    private func refresh() {
        let designer = AyuGramProfileDesigner.shared
        let selected = designer.selected
        let item = selected.map { designer.item($0) }
        let hidden = item?.hidden ?? false
        let alpha = Float(item?.alpha ?? 1.0)
        let hasDraft = designer.hasChanges || !designer.draft.filter({ !AyuGramProfileDesigner.isSticker($0.key) }).isEmpty
        let status = self.statusText
        if let last = self.lastRefreshState, last.selected == selected && last.hidden == hidden && abs(last.alpha - alpha) < 0.001 && last.hasDraft == hasDraft && last.status == status {
            return
        }
        self.lastRefreshState = (selected, hidden, alpha, hasDraft, status)
        if let selected {
            self.titleLabel.text = status ?? ayuDesignerElementTitle(selected, locale: self.locale)
            self.hideButton.isEnabled = true
            self.resetButton.isEnabled = true
            self.opacitySlider.isEnabled = !hidden
            if !self.opacitySlider.isTracking {
                self.opacitySlider.value = alpha
            }
            self.hideButton.setImage(UIImage(systemName: hidden ? "eye" : "eye.slash", withConfiguration: UIImage.SymbolConfiguration(pointSize: 17.0, weight: .semibold)), for: .normal)
        } else {
            self.titleLabel.text = status ?? i18n("Ayu.Designer.Hint", self.locale)
            self.hideButton.isEnabled = false
            self.resetButton.isEnabled = false
            self.opacitySlider.isEnabled = false
            self.opacitySlider.value = 1.0
        }
        self.deleteButton.isHidden = !(selected.map { AyuGramProfileDesigner.isSticker($0) } ?? false)
        self.mediaButton.isEnabled = status == nil
        self.resetAllButton.isEnabled = !designer.draft.filter({ !AyuGramProfileDesigner.isSticker($0.key) }).isEmpty
        self.setNeedsLayout()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let bounds = self.bounds
        self.blur.frame = bounds
        self.layer.shadowPath = UIBezierPath(roundedRect: bounds, cornerRadius: 24.0).cgPath
        let inset: CGFloat = 16.0
        let width = bounds.width - inset * 2.0
        var right = bounds.width - inset
        for button in [self.resetButton, self.hideButton, self.deleteButton, self.mediaButton] where !button.isHidden {
            button.frame = CGRect(x: right - 36.0, y: 7.0, width: 36.0, height: 36.0)
            right -= 44.0
        }
        self.titleLabel.frame = CGRect(x: inset, y: 14.0, width: max(40.0, right - inset), height: 22.0)
        self.opacityIcon.frame = CGRect(x: inset, y: 48.0, width: 22.0, height: 30.0)
        self.opacitySlider.frame = CGRect(x: inset + 30.0, y: 48.0, width: width - 30.0, height: 30.0)
        self.resetAllButton.frame = CGRect(x: inset, y: 92.0, width: 110.0, height: 44.0)
        self.resetAllButton.contentHorizontalAlignment = .leading
        self.saveButton.frame = CGRect(x: bounds.width - inset - 128.0, y: 92.0, width: 128.0, height: 44.0)
        self.cancelButton.frame = CGRect(x: self.saveButton.frame.minX - 96.0, y: 92.0, width: 88.0, height: 44.0)
        self.spinner.center = CGPoint(x: self.saveButton.bounds.midX, y: self.saveButton.bounds.midY)
    }

    @objc private func mediaPressed() {
        self.addMedia?()
    }

    @objc private func deletePressed() {
        guard let selected = AyuGramProfileDesigner.shared.selected, AyuGramProfileDesigner.isSticker(selected) else {
            return
        }
        self.deleteMedia?(selected)
    }

    @objc private func hidePressed() {
        let designer = AyuGramProfileDesigner.shared
        guard let selected = designer.selected else {
            return
        }
        designer.update(selected) { item in
            item.hidden = !item.hidden
        }
    }

    @objc private func resetPressed() {
        let designer = AyuGramProfileDesigner.shared
        guard let selected = designer.selected else {
            return
        }
        if AyuGramProfileDesigner.isSticker(selected) {
            designer.update(selected) { item in
                item.scale = 1.0
                item.alpha = 1.0
                item.hidden = false
            }
        } else {
            designer.reset(selected)
        }
    }

    @objc private func opacityChanged() {
        let designer = AyuGramProfileDesigner.shared
        guard let selected = designer.selected else {
            return
        }
        let value = Double(self.opacitySlider.value)
        designer.update(selected) { item in
            item.alpha = value
        }
    }

    @objc private func resetAllPressed() {
        AyuGramProfileDesigner.shared.resetAll()
    }

    @objc private func cancelPressed() {
        self.cancel?()
    }

    @objc private func savePressed() {
        self.save?()
    }
}

private final class AyuProfileDesignerHostBox {
    weak var controller: ViewController?
}

private final class AyuProfileDesignerSession {
    let picker = AyuProfileMediaPicker()
    var exporter: AyuProfileVideoExporter?
    var saving = false
}

func ayuGramOpenProfileDesigner(context: AccountContext, push: @escaping (ViewController) -> Void, present: @escaping (ViewController) -> Void) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let accountPeerId = context.account.peerId
    let accountId = accountPeerId.id._internalGetInt64Value()
    let rawId = ayuGramRawPeerId(accountPeerId)
    let hostBox = AyuProfileDesignerHostBox()
    let outerPresent = present
    let present: (ViewController) -> Void = { next in
        if let host = hostBox.controller, host.view.window != nil {
            host.present(next, in: .window(.root))
        } else {
            outerPresent(next)
        }
    }

    let showError: (String) -> Void = { key in
        present(textAlertController(context: context, title: nil, text: i18n(key, locale), actions: [TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})]))
    }
    let showToast: (String) -> Void = { text in
        let data = context.sharedContext.currentPresentationData.with { $0 }
        present(UndoOverlayController(presentationData: data, content: .info(title: nil, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }))
    }

    AyuGramProfileRelay.shared.loadOwn(accountId: accountId, completion: { result in
        DispatchQueue.main.async {
            guard case let .success(own) = result else {
                showError("Ayu.Designer.LoadFailed")
                return
            }
            guard own.verified else {
                showError("Ayu.Designer.NeedVerify")
                return
            }
            let baseStyle = own.entry.style ?? AyuGramProfileStyle.standard
            let limits = own.limits
            let _ = (context.engine.data.get(TelegramEngine.EngineData.Item.Peer.Peer(id: accountPeerId))
            |> deliverOnMainQueue).startStandalone(next: { peer in
                guard let peer else {
                    showError("Ayu.Designer.LoadFailed")
                    return
                }
                Task { @MainActor in
                    AyuGramProfileDesigner.shared.begin(peerId: rawId, layout: baseStyle.layout ?? [:])
                    guard let controller = await context.sharedContext.makePeerInfoController(context: context, updatedPresentationData: nil, peer: peer, mode: .myProfile, avatarInitiallyExpanded: false, fromChat: false, requestsContext: nil) else {
                        AyuGramProfileDesigner.shared.end()
                        showError("Ayu.Designer.LoadFailed")
                        return
                    }
                    let session = AyuProfileDesignerSession()
                    hostBox.controller = controller
                    session.picker.controller = controller
                    push(controller)
                    let panel = AyuProfileDesignerPanel(locale: locale, theme: presentationData.theme, allowsMedia: AyuGramVariant.isCustom)
                    let layoutPanel: () -> Void = { [weak panel, weak controller] in
                        guard let panel, let view = controller?.view else {
                            return
                        }
                        let width = min(view.bounds.width - 24.0, 520.0)
                        let bottom = view.safeAreaInsets.bottom
                        panel.frame = CGRect(x: floor((view.bounds.width - width) / 2.0), y: view.bounds.height - bottom - 12.0 - 148.0, width: width, height: 148.0)
                    }
                    controller.view.addSubview(panel)
                    layoutPanel()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: {
                        layoutPanel()
                        if let view = controller.view {
                            view.bringSubviewToFront(panel)
                        }
                    })

                    let finish: (@escaping () -> Void) -> Void = { [weak panel] proceed in
                        panel?.markFinished()
                        AyuGramProfileDesigner.shared.end()
                        proceed()
                    }
                    let discard: (@escaping () -> Void) -> Void = { proceed in
                        for slot in AyuGramProfileDesigner.shared.uploadedStickers {
                            if let mediaSlot = AyuGramProfileMediaSlot(rawValue: slot) {
                                AyuGramProfileRelay.shared.removeBackground(accountId: accountId, slot: mediaSlot, completion: { _ in })
                            }
                        }
                        finish(proceed)
                    }
                    let save: (@escaping () -> Void) -> Void = { [weak panel] proceed in
                        let designer = AyuGramProfileDesigner.shared
                        if designer.isUploading {
                            showToast(i18n("Ayu.Designer.WaitUpload", locale))
                            return
                        }
                        if session.saving {
                            return
                        }
                        session.saving = true
                        panel?.setBusy(true)
                        let removed = designer.removedStickers.compactMap { AyuGramProfileMediaSlot(rawValue: $0) }
                        var style = baseStyle
                        let layout = designer.draft.filter { !designer.removedStickers.contains($0.key) }
                        style = AyuGramProfileStyle(accent: style.accent, plate: style.plate, opacity: style.opacity, list: style.list, avatar: style.avatar, title: style.title, blur: style.blur, layout: layout, top: style.top, bottom: style.bottom)
                        let change: AyuGramProfileStyleChange = style.isStandard ? .clear : .set(style)
                        let failed: () -> Void = {
                            session.saving = false
                            panel?.setBusy(false)
                            showError("Ayu.Designer.SaveFailed")
                        }
                        let writeStyle: () -> Void = {
                            AyuGramProfileRelay.shared.updateOwn(accountId: accountId, patch: AyuGramProfilePatch(style: change), completion: { result in
                                DispatchQueue.main.async {
                                    switch result {
                                    case .success:
                                        session.saving = false
                                        panel?.setBusy(false)
                                        designer.markSaved()
                                        finish(proceed)
                                        let data = context.sharedContext.currentPresentationData.with { $0 }
                                        present(UndoOverlayController(presentationData: data, content: .succeed(text: i18n("Ayu.Designer.Saved", locale), timeout: nil, customUndoText: nil), elevatedLayout: false, animateInAsReplacement: false, action: { _ in return false }))
                                    case .failure:
                                        failed()
                                    }
                                }
                            })
                        }
                        func removeNext(_ list: [AyuGramProfileMediaSlot]) {
                            guard let slot = list.first else {
                                writeStyle()
                                return
                            }
                            AyuGramProfileRelay.shared.removeBackground(accountId: accountId, slot: slot, completion: { result in
                                DispatchQueue.main.async {
                                    if case .failure = result {
                                        failed()
                                    } else {
                                        removeNext(Array(list.dropFirst()))
                                    }
                                }
                            })
                        }
                        removeNext(removed)
                    }
                    let requestExit: (@escaping () -> Void) -> Void = { proceed in
                        let designer = AyuGramProfileDesigner.shared
                        guard designer.hasChanges else {
                            finish(proceed)
                            return
                        }
                        let data = context.sharedContext.currentPresentationData.with { $0 }
                        present(textAlertController(context: context, title: i18n("Ayu.Designer.ExitTitle", locale), text: i18n("Ayu.Designer.ExitText", locale), actions: [
                            TextAlertAction(type: .defaultAction, title: i18n("Ayu.Designer.Save", locale), action: {
                                save(proceed)
                            }),
                            TextAlertAction(type: .destructiveAction, title: i18n("Ayu.Designer.Discard", locale), action: {
                                discard(proceed)
                            }),
                            TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {})
                        ], actionLayout: .vertical))
                    }

                    let previousAttempt = controller.attemptNavigation
                    controller.attemptNavigation = { [weak panel] action in
                        guard let panel, !panel.isFinished else {
                            return previousAttempt(action)
                        }
                        requestExit(action)
                        return false
                    }

                    panel.cancel = { [weak controller] in
                        requestExit({
                            controller?.dismiss()
                        })
                    }
                    panel.save = { [weak controller] in
                        save({
                            controller?.dismiss()
                        })
                    }
                    panel.deleteMedia = { slot in
                        AyuGramProfileDesigner.shared.removeSticker(slot)
                    }
                    session.picker.completion = { [weak panel, weak session] url, isVideo in
                        guard let url else {
                            showError("Ayu.Designer.MediaFailed")
                            return
                        }
                        let designer = AyuGramProfileDesigner.shared
                        guard designer.isActive(peerId: rawId) else {
                            try? FileManager.default.removeItem(at: url)
                            return
                        }
                        guard let slot = designer.freeStickerSlot(occupied: Set(AyuGramProfileRelay.shared.stickerMedia(rawId: rawId).keys)), let mediaSlot = AyuGramProfileMediaSlot(rawValue: slot) else {
                            try? FileManager.default.removeItem(at: url)
                            showToast(i18n("Ayu.Designer.MediaLimit", locale, "\(AyuGramProfileLayoutItem.stickerSlots.count)"))
                            return
                        }
                        panel?.statusText = i18n("Ayu.ProfileExtras.Preparing", locale)
                        let upload: (AyuPreparedProfileMedia) -> Void = { prepared in
                            guard designer.isActive(peerId: rawId) else {
                                panel?.statusText = nil
                                return
                            }
                            let aspect = prepared.width > 0 && prepared.height > 0 ? Double(prepared.width) / Double(prepared.height) : 1.0
                            designer.beginStickerUpload(slot: slot, preview: AyuGramProfileStickerPreview(url: prepared.url, isVideo: prepared.isVideo, aspect: aspect))
                            panel?.statusText = i18n("Ayu.ProfileExtras.Uploading", locale, "0%")
                            AyuGramProfileRelay.shared.uploadBackground(accountId: accountId, slot: mediaSlot, file: prepared.url, mime: prepared.mime, width: prepared.width, height: prepared.height, progress: { value in
                                panel?.statusText = i18n("Ayu.ProfileExtras.Uploading", locale, "\(Int((value * 100.0).rounded()))%")
                            }, completion: { result in
                                panel?.statusText = nil
                                switch result {
                                case .success:
                                    if designer.isActive(peerId: rawId) {
                                        designer.finishStickerUpload(slot: slot, success: true)
                                    } else {
                                        AyuGramProfileRelay.shared.removeBackground(accountId: accountId, slot: mediaSlot, completion: { _ in })
                                    }
                                case .failure:
                                    if designer.isActive(peerId: rawId) {
                                        designer.finishStickerUpload(slot: slot, success: false)
                                    }
                                    showError("Ayu.Designer.MediaFailed")
                                }
                            })
                        }
                        if isVideo {
                            let exporter = AyuProfileVideoExporter(source: url, maxSeconds: limits.seconds, maxBytes: min(limits.video, 8388608), progress: { value in
                                panel?.statusText = i18n("Ayu.ProfileExtras.Preparing", locale) + " \(Int((value * 100.0).rounded()))%"
                            }, completion: { prepared in
                                session?.exporter = nil
                                try? FileManager.default.removeItem(at: url)
                                if let prepared {
                                    upload(prepared)
                                } else {
                                    panel?.statusText = nil
                                    showError("Ayu.Designer.MediaFailed")
                                }
                            })
                            session?.exporter = exporter
                            exporter.start()
                        } else {
                            DispatchQueue.global(qos: .userInitiated).async {
                                let prepared = ayuPrepareProfilePhoto(url, maxBytes: limits.photo)
                                try? FileManager.default.removeItem(at: url)
                                DispatchQueue.main.async {
                                    if let prepared {
                                        upload(prepared)
                                    } else {
                                        panel?.statusText = nil
                                        showError("Ayu.Designer.MediaFailed")
                                    }
                                }
                            }
                        }
                    }
                    panel.addMedia = {
                        let data = context.sharedContext.currentPresentationData.with { $0 }
                        present(textAlertController(context: context, title: i18n("Ayu.Designer.AddMedia", locale), text: i18n("Ayu.Designer.AddMediaText", locale), actions: [
                            TextAlertAction(type: .defaultAction, title: i18n("Ayu.Designer.AddPhoto", locale), action: {
                                session.picker.choose(video: false)
                            }),
                            TextAlertAction(type: .defaultAction, title: i18n("Ayu.Designer.AddVideo", locale), action: {
                                session.picker.choose(video: true)
                            }),
                            TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {})
                        ], actionLayout: .vertical))
                    }
                }
            })
        }
    })
}

