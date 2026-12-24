import Foundation
import UIKit
import ObjectiveC
import Display
import TelegramCore
import AccountContext
import TelegramPresentationData
import SGSimpleSettings

final class AyuGramPluginOverlayView: UIView {
    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {
        guard let found = super.hitTest(point, with: event), found !== self, !(found is AyuGramPluginCanvas) else {
            return nil
        }
        return found
    }
}

final class AyuGramPluginStageToken {
    let id: Int64
    let kind: AyuGramPluginStage.Kind
    let dialogId: Int64
    let threadId: Int64
    private(set) weak var controller: ViewController?
    var stage: AyuGramPluginStage?
    var transition: ContainedViewLayoutTransition = .immediate
    var isShown = false
    var isPlanned = false

    init(id: Int64, kind: AyuGramPluginStage.Kind, dialogId: Int64, threadId: Int64, controller: ViewController) {
        self.id = id
        self.kind = kind
        self.dialogId = dialogId
        self.threadId = threadId
        self.controller = controller
    }

    deinit {
        let id = self.id
        DispatchQueue.main.async {
            AyuGramPluginOverlays.shared.gone(id)
        }
    }

    var payload: [String: Any] {
        var result = self.stage?.payload ?? [:]
        result["screen"] = self.id
        result["kind"] = self.kind.rawValue
        result["dialogId"] = String(self.dialogId)
        result["threadId"] = String(self.threadId)
        return result
    }
}

final class AyuGramPluginOverlays {
    static let shared = AyuGramPluginOverlays()

    private static var tokenKey: UInt8 = 0
    private static var rowsKey: UInt8 = 0
    private static let limit = 24

    private final class Reference<Value: AnyObject> {
        weak var value: Value?

        init(_ value: Value) {
            self.value = value
        }
    }

    private final class Overlay {
        let inline: AyuGramPluginInline
        let screen: Int64
        let view = AyuGramPluginOverlayView()

        init(inline: AyuGramPluginInline, screen: Int64) {
            self.inline = inline
            self.screen = screen
            self.view.addSubview(inline.canvas)
        }
    }

    private var overlays: [Int64: Overlay] = [:]
    private var tokens: [Int64: Reference<AyuGramPluginStageToken>] = [:]
    private var watchers: [Reference<AyuGramPythonRuntime>] = []
    private weak var current: AyuGramPluginStageToken?
    private weak var theme: PresentationTheme?
    private var counter: Int64 = 0

    private func known(_ controller: ViewController) -> AyuGramPluginStageToken? {
        return objc_getAssociatedObject(controller, &AyuGramPluginOverlays.tokenKey) as? AyuGramPluginStageToken
    }

    private func token(_ controller: ViewController, _ context: AccountContext?) -> AyuGramPluginStageToken? {
        if let token = self.known(controller) {
            return token
        }
        guard let (kind, dialogId, threadId) = AyuGramPluginNavigation.stage(of: controller, context) else {
            return nil
        }
        self.counter += 1
        let token = AyuGramPluginStageToken(id: self.counter, kind: kind, dialogId: dialogId, threadId: threadId, controller: controller)
        objc_setAssociatedObject(controller, &AyuGramPluginOverlays.tokenKey, token, .OBJC_ASSOCIATION_RETAIN_NONATOMIC)
        self.tokens[token.id] = Reference(token)
        return token
    }

    func token(_ screen: Int64) -> AyuGramPluginStageToken? {
        return self.tokens[screen]?.value
    }

    func note(_ rows: [[[String]]], on controller: ViewController) {
        guard self.rows(of: controller) != rows else {
            return
        }
        objc_setAssociatedObject(controller, &AyuGramPluginOverlays.rowsKey, rows as NSArray, .OBJC_ASSOCIATION_RETAIN_NONATOMIC)
        if let token = self.known(controller) {
            self.plan(token)
        }
    }

    private func rows(of controller: ViewController) -> [[[String]]]? {
        return objc_getAssociatedObject(controller, &AyuGramPluginOverlays.rowsKey) as? [[[String]]]
    }

    func watch(_ runtime: AyuGramPythonRuntime, rows: Bool) -> [String: Any]? {
        if rows {
            AyuGramPluginRows.shared.read(runtime)
        }
        self.watchers.removeAll(where: { $0.value == nil })
        if !self.watchers.contains(where: { $0.value === runtime }) {
            self.watchers.append(Reference(runtime))
        }
        if ViewController.stageObserver == nil {
            ViewController.stageObserver = { [weak self] controller, stage in
                self?.observe(controller, stage)
            }
        }
        return self.visible(runtime.manager?.context)
    }

    func visible(_ context: AccountContext?) -> [String: Any]? {
        guard let controller = AyuGramPluginNavigation.top(of: context), let token = self.token(controller, context) else {
            return nil
        }
        self.enter(token)
        return token.payload
    }

    private func enter(_ token: AyuGramPluginStageToken) {
        let wasShown = token.isShown
        token.isShown = true
        self.current = token
        if self.settle(token, .immediate), wasShown {
            self.send(token, "moved")
        }
    }

    private func observe(_ controller: ViewController, _ stage: ViewController.Stage) {
        switch stage {
        case .appeared:
            guard let token = self.token(controller, AyuGramPluginManager.shared.context) else {
                return
            }
            self.enter(token)
            self.send(token, "shown")
        case .disappeared:
            guard let token = self.known(controller), token.isShown else {
                return
            }
            token.isShown = false
            self.send(token, "hidden")
        case let .laidOut(transition):
            guard let token = self.known(controller) else {
                return
            }
            if !token.isPlanned || transition.isAnimated {
                token.transition = transition
            }
            self.plan(token)
        }
    }

    private func plan(_ token: AyuGramPluginStageToken) {
        guard !token.isPlanned else {
            return
        }
        token.isPlanned = true
        DispatchQueue.main.async { [weak self, weak token] in
            guard let self, let token else {
                return
            }
            token.isPlanned = false
            if self.settle(token, token.transition), token.isShown {
                self.send(token, "moved")
            }
        }
    }

    private func send(_ token: AyuGramPluginStageToken, _ state: String) {
        var payload = token.payload
        payload["state"] = state
        for watcher in self.watchers {
            watcher.value?.staged(payload)
        }
    }

    private func settle(_ token: AyuGramPluginStageToken, _ transition: ContainedViewLayoutTransition) -> Bool {
        guard let controller = token.controller, controller.isViewLoaded, let layout = controller.currentlyAppliedLayout else {
            return false
        }
        var stage = AyuGramPluginStage(kind: token.kind, size: layout.size)
        stage.status = layout.statusBarHeight ?? 0.0
        stage.bar = max(0.0, controller.navigationLayout(layout: layout).navigationFrame.maxY)
        stage.keyboard = layout.inputHeight ?? 0.0
        stage.covered = max(layout.intrinsicInsets.bottom, stage.keyboard)
        if token.kind == .profile || token.kind == .settings {
            stage.rows = self.rows(of: controller)
        }
        if token.kind == .chat, let chat = controller as? AyuGramPluginChat {
            stage.panel = chat.ayuPluginPanelTop
            stage.bar = max(stage.bar, chat.ayuPluginHeaderBottom)
        }
        let isChanged = token.stage != stage
        token.stage = stage
        for (_, overlay) in self.overlays.sorted(by: { $0.key < $1.key }) where overlay.screen == token.id || (overlay.screen == 0 && self.current === token) {
            self.place(overlay, on: controller, stage, transition)
        }
        return isChanged
    }

    private func place(_ overlay: Overlay, on controller: ViewController, _ stage: AyuGramPluginStage, _ transition: ContainedViewLayoutTransition) {
        guard let stand = controller.view else {
            return
        }
        let view = overlay.view
        let isNew = view.superview !== stand
        if isNew {
            stand.addSubview(view)
            overlay.inline.canvas.restage(stand)
        } else if let index = stand.subviews.firstIndex(of: view), stand.subviews[(index + 1)...].contains(where: { !($0 is AyuGramPluginOverlayView) }) {
            stand.bringSubviewToFront(view)
        }
        let frame = overlay.screen == 0 ? CGRect(origin: CGPoint(), size: stage.size) : stage.frame
        guard isNew || view.frame != frame else {
            return
        }
        let update = {
            view.frame = frame
            overlay.inline.place(CGRect(origin: CGPoint(), size: frame.size))
        }
        if isNew {
            UIView.performWithoutAnimation(update)
        } else {
            transition.animateView(allowUserInteraction: true, update)
        }
    }

    func mount(_ runtime: AyuGramPythonRuntime, _ options: [String: Any]) {
        guard let surface = options.number("surface"), self.overlays[surface] == nil else {
            return
        }
        let screen = options.number("screen") ?? 0
        let token = screen == 0 ? self.current : self.tokens[screen]?.value
        let count = self.overlays.values.filter { $0.inline.runtime === runtime }.count
        guard runtime.isRunning, let context = runtime.manager?.context, screen == 0 || token != nil, count < AyuGramPluginOverlays.limit, let tree = options["view"] as? [String: Any] else {
            runtime.view(surface: surface, view: 0, name: "dismiss")
            return
        }
        let theme = context.sharedContext.currentPresentationData.with { $0.theme }
        guard let inline = AyuGramPluginInline(runtime: runtime, surface: surface, tree: tree, palette: AyuGramPluginPalette(theme: theme)) else {
            runtime.view(surface: surface, view: 0, name: "dismiss")
            return
        }
        inline.canvas.isSealed = true
        let overlay = Overlay(inline: inline, screen: screen)
        inline.canvas.arranged = { [weak self] in
            self?.stack(screen)
        }
        inline.resized = { [weak overlay] in
            guard let overlay, !overlay.view.bounds.isEmpty else {
                return
            }
            overlay.inline.place(overlay.view.bounds)
        }
        self.overlays[surface] = overlay
        AyuGramPluginScreens.shared.register(inline)
        if let token, let controller = token.controller, let stage = token.stage {
            self.place(overlay, on: controller, stage, .immediate)
        }
    }

    private func stack(_ screen: Int64) {
        var taken: [Int: CGFloat] = [:]
        for (_, overlay) in self.overlays.sorted(by: { $0.key < $1.key }) where overlay.screen == screen {
            for (edge, element) in overlay.inline.canvas.docks {
                let offset = taken[edge] ?? 0.0
                element.shift = edge > 0 ? offset : -offset
                taken[edge] = offset + element.bounds.height
            }
        }
    }

    private func remove(_ surface: Int64) {
        guard let overlay = self.overlays.removeValue(forKey: surface) else {
            return
        }
        overlay.inline.canvas.close()
        overlay.view.removeFromSuperview()
        self.stack(overlay.screen)
    }

    func dismiss(_ runtime: AyuGramPythonRuntime, _ surface: Int64) {
        if let overlay = self.overlays[surface], overlay.inline.runtime === runtime {
            self.remove(surface)
        }
    }

    func close(_ runtime: AyuGramPluginRuntime) {
        AyuGramPluginRows.shared.close(runtime)
        for (surface, overlay) in self.overlays where overlay.inline.runtime === runtime {
            self.remove(surface)
        }
        self.watchers.removeAll(where: { $0.value == nil || $0.value === runtime })
        if self.watchers.isEmpty {
            ViewController.stageObserver = nil
        }
    }

    fileprivate func gone(_ id: Int64) {
        self.tokens.removeValue(forKey: id)
        AyuGramPluginRows.shared.gone(id)
        for (surface, overlay) in self.overlays where overlay.screen == id {
            self.remove(surface)
        }
        for watcher in self.watchers {
            watcher.value?.staged(["screen": id, "state": "gone"])
        }
    }

    func repaint(_ theme: PresentationTheme) {
        guard self.theme !== theme else {
            return
        }
        self.theme = theme
        for overlay in self.overlays.values {
            overlay.inline.canvas.repaint(AyuGramPluginPalette(theme: theme))
        }
        AyuGramPluginRows.shared.repaint(AyuGramPluginPalette(theme: theme))
    }
}
