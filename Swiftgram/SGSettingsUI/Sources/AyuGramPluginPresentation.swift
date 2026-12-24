import Foundation
import UIKit
import AsyncDisplayKit
import Display
import SwiftSignalKit
import TelegramCore
import AccountContext
import TelegramPresentationData
import UndoUI
import SGSimpleSettings

protocol AyuGramPluginOwnedScreen: AnyObject {
}

final class AyuGramPluginPageController: ViewController, AyuGramPluginOwnedScreen, AyuGramPluginSurface {
    let runtime: AyuGramPythonRuntime
    let isPage = true
    private let context: AccountContext
    private let canvas: AyuGramPluginCanvas
    private let strip: AyuGramPluginOwnerLabel
    private var presentationData: PresentationData
    private var presentationDataDisposable: Disposable?
    private var currentLayout: ContainerViewLayout?
    private var bar: [String: Any]
    private var isClosed = false
    private var leaving: (() -> Void)?
    private var attempt = 0
    var event: ((String, [String: Any]) -> Void)?
    var finished: (() -> Void)?

    init(context: AccountContext, runtime: AyuGramPythonRuntime, canvas: AyuGramPluginCanvas, bar: [String: Any], isGuarded: Bool) {
        self.context = context
        self.runtime = runtime
        self.canvas = canvas
        self.bar = bar
        self.strip = AyuGramPluginOwnerLabel(name: runtime.info.name)
        self.presentationData = context.sharedContext.currentPresentationData.with { $0 }
        super.init(navigationBarPresentationData: NavigationBarPresentationData(presentationData: self.presentationData))
        self.statusBar.statusBarStyle = self.presentationData.theme.rootController.statusBarStyle.style
        self.navigationItem.backBarButtonItem = UIBarButtonItem(title: self.presentationData.strings.Common_Back, style: .plain, target: nil, action: nil)
        self.canvas.resized = { [weak self] in
            self?.arrange()
        }
        self.refreshBar()
        if isGuarded {
            self.attemptNavigation = { [weak self] proceed in
                guard let self, !self.isClosed else {
                    return true
                }
                self.leaving = proceed
                self.attempt += 1
                let attempt = self.attempt
                self.event?("back", [:])
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5, execute: { [weak self] in
                    guard let self, self.attempt == attempt, let leaving = self.leaving else {
                        return
                    }
                    self.leaving = nil
                    leaving()
                })
                return false
            }
        }
        self.presentationDataDisposable = (context.sharedContext.presentationData
        |> deliverOnMainQueue).startStrict(next: { [weak self] data in
            guard let self else {
                return
            }
            let previous = self.presentationData.theme
            self.presentationData = data
            guard previous !== data.theme else {
                return
            }
            self.statusBar.statusBarStyle = data.theme.rootController.statusBarStyle.style
            self.navigationBar?.updatePresentationData(NavigationBarPresentationData(presentationData: data), transition: .immediate)
            self.canvas.repaint(AyuGramPluginPalette(theme: data.theme))
            self.repaint()
        })
    }

    required init(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.presentationDataDisposable?.dispose()
    }

    private func repaint() {
        self.strip.apply(self.canvas.palette)
        if self.isNodeLoaded {
            self.displayNode.backgroundColor = self.canvas.palette.grouped
        }
    }

    override func loadDisplayNode() {
        self.displayNode = ASDisplayNode()
        self.displayNodeDidLoad()
        self.displayNode.view.addSubview(self.canvas)
        self.displayNode.view.addSubview(self.strip)
        self.repaint()
    }

    private var menu: [[String: Any]] {
        return self.bar["menu"] as? [[String: Any]] ?? []
    }

    private func refreshBar() {
        self.title = self.bar.text("title") ?? self.runtime.info.name
        let entries = self.menu
        let color = self.presentationData.theme.rootController.navigationBar.accentTextColor
        let direct = entries.count <= 2 ? entries : Array(entries.prefix(1))
        var items = direct.enumerated().map { index, entry -> UIBarButtonItem in
            let item: UIBarButtonItem
            if let picture = (entry["icon"] as? [String: Any]).flatMap({ AyuGramPluginPictures.instant($0, size: 18.0) }) {
                item = UIBarButtonItem(image: picture.isSymbol ? picture.image : picture.colored(color, fitting: CGSize(width: 24.0, height: 24.0), isResized: true).withRenderingMode(.alwaysOriginal), style: .plain, target: self, action: #selector(self.menuPressed(_:)))
            } else {
                item = UIBarButtonItem(title: String((entry.text("text") ?? "•••").prefix(24)), style: .plain, target: self, action: #selector(self.menuPressed(_:)))
            }
            item.tag = index
            item.tintColor = color
            return item
        }
        if direct.count < entries.count {
            let more = UIBarButtonItem(image: UIImage(systemName: "ellipsis"), style: .plain, target: self, action: #selector(self.menuPressed(_:)))
            more.tag = -1
            more.tintColor = color
            items.append(more)
        }
        self.navigationItem.setRightBarButtonItems(items.isEmpty ? nil : items, animated: false)
    }

    @objc private func menuPressed(_ item: UIBarButtonItem) {
        let entries = self.menu
        if item.tag == -1 {
            self.choose(entries.count <= 2 ? entries : Array(entries.dropFirst()))
        } else if item.tag >= 0, item.tag < entries.count {
            self.tapped(entries[item.tag])
        }
    }

    private func tapped(_ entry: [String: Any]) {
        if let items = entry["items"] as? [[String: Any]], !items.isEmpty {
            self.choose(items)
        } else {
            self.event?("menu", ["id": entry.number("id") ?? 0])
        }
    }

    private func choose(_ entries: [[String: Any]]) {
        var card = AyuGramPluginCard()
        card.style = .sheet
        card.rows = entries.map { AyuGramPluginCard.Row(title: $0.text("text") ?? "", icon: $0["icon"] as? [String: Any]) }
        AyuGramPluginScreens.shared.choose(self.runtime, card, completion: { [weak self] index in
            if let index, index < entries.count {
                self?.tapped(entries[index])
            }
        })
    }

    override func containerLayoutUpdated(_ layout: ContainerViewLayout, transition: ContainedViewLayoutTransition) {
        super.containerLayoutUpdated(layout, transition: transition)
        self.currentLayout = layout
        self.arrange()
    }

    private func arrange() {
        guard let layout = self.currentLayout, self.isNodeLoaded else {
            return
        }
        let top = self.navigationLayout(layout: layout).navigationFrame.maxY
        let left = layout.safeInsets.left
        let width = max(0.0, layout.size.width - left - layout.safeInsets.right)
        let strip = self.strip.width(width - 32.0)
        self.strip.frame = CGRect(x: left + ((width - strip) / 2.0).rounded(), y: top + 4.0, width: strip, height: 18.0)
        let start = top + 26.0
        let input = layout.inputHeight ?? 0.0
        let bottom = input > 0.0 ? input : layout.intrinsicInsets.bottom
        let size = CGSize(width: width, height: max(0.0, layout.size.height - start - bottom))
        let _ = self.canvas.fit(width: .exact(size.width), height: .exact(size.height))
        self.canvas.frame = CGRect(origin: CGPoint(x: left, y: start), size: size)
        self.canvas.arrange()
    }

    override func viewDidDisappear(_ animated: Bool) {
        super.viewDidDisappear(animated)
        DispatchQueue.main.async {
            let isKept = (self.navigationController as? NavigationController)?.viewControllers.contains(where: { $0 === self }) ?? false
            if !isKept {
                self.left()
            }
        }
    }

    private func left() {
        guard !self.isClosed else {
            return
        }
        self.event?("dismiss", [:])
        self.end()
    }

    private func end() {
        self.isClosed = true
        self.canvas.close()
        self.finished?()
        self.finished = nil
    }

    func update(_ values: [String: Any]) {
        if values.flag("stay") {
            self.leaving = nil
        }
        if let bar = values["bar"] as? [String: Any] {
            self.bar = bar
            self.refreshBar()
        }
        if let changes = values["changes"] as? [[String: Any]] {
            self.canvas.update(changes)
        }
    }

    func close() {
        guard !self.isClosed else {
            return
        }
        self.leaving = nil
        self.end()
        self.attemptNavigation = { _ in
            return true
        }
        guard let navigation = self.navigationController as? NavigationController else {
            return
        }
        navigation.filterController(self, animated: navigation.topViewController === self)
    }
}

final class AyuGramPluginInline {
    let runtime: AyuGramPythonRuntime
    let surface: Int64
    let canvas: AyuGramPluginCanvas
    var resized: (() -> Void)?

    init?(runtime: AyuGramPythonRuntime, surface: Int64, tree: [String: Any], palette: AyuGramPluginPalette) {
        guard let canvas = AyuGramPluginCanvas(surface: surface, runtime: runtime, tree: tree, palette: palette) else {
            return nil
        }
        self.runtime = runtime
        self.surface = surface
        self.canvas = canvas
        canvas.resized = { [weak self] in
            self?.resized?()
        }
    }

    func height(_ width: CGFloat) -> CGFloat {
        return min(4000.0, self.canvas.fit(width: .exact(width), height: .free).height)
    }

    func place(_ frame: CGRect) {
        let _ = self.canvas.fit(width: .exact(frame.width), height: .exact(frame.height))
        self.canvas.frame = frame
        self.canvas.arrange()
    }
}

final class AyuGramPluginScreens {
    static let shared = AyuGramPluginScreens()

    private final class Reference {
        weak var value: AyuGramPluginInline?

        init(_ value: AyuGramPluginInline) {
            self.value = value
        }
    }

    private var surfaces: [Int64: AyuGramPluginSurface] = [:]
    private var inline: [Int64: Reference] = [:]
    private var counter: Int64 = 0

    private func palette(_ context: AccountContext) -> AyuGramPluginPalette {
        return AyuGramPluginPalette(theme: context.sharedContext.currentPresentationData.with { $0.theme })
    }

    func register(_ value: AyuGramPluginInline) {
        self.inline = self.inline.filter { $0.value.value != nil }
        self.inline[value.surface] = Reference(value)
    }

    func present(_ runtime: AyuGramPythonRuntime, _ options: [String: Any]) {
        guard let surface = options.number("surface") else {
            return
        }
        let isPage = options.text("style") == "page"
        let shown = self.surfaces.values.filter { $0.runtime === runtime && $0.isPage == isPage }.count
        guard runtime.isRunning, let context = runtime.manager?.context, let window = context.sharedContext.mainWindow, shown < (isPage ? 12 : 6), self.surfaces[surface] == nil else {
            runtime.view(surface: surface, view: 0, name: "dismiss")
            return
        }
        let palette = self.palette(context)
        let canvas = (options["view"] as? [String: Any]).flatMap { AyuGramPluginCanvas(surface: surface, runtime: runtime, tree: $0, palette: palette) }
        let event: (String, [String: Any]) -> Void = { [weak runtime] name, data in
            runtime?.view(surface: surface, view: 0, name: name, data: data)
        }
        let finished: () -> Void = { [weak self] in
            self?.surfaces.removeValue(forKey: surface)
        }
        if isPage {
            guard let canvas, let root = AyuGramPluginNavigation.root(of: context) else {
                runtime.view(surface: surface, view: 0, name: "dismiss")
                return
            }
            let controller = AyuGramPluginPageController(context: context, runtime: runtime, canvas: canvas, bar: options["bar"] as? [String: Any] ?? [:], isGuarded: options.flag("guarded"))
            controller.event = event
            controller.finished = finished
            self.surfaces[surface] = controller
            root.pushViewController(controller)
            return
        }
        let controller = AyuGramPluginCardController(context: context, runtime: runtime, card: AyuGramPluginCard(options), canvas: canvas, palette: palette)
        controller.event = event
        controller.finished = finished
        self.surfaces[surface] = controller
        window.present(controller, on: .root)
    }

    func choose(_ runtime: AyuGramPythonRuntime, _ card: AyuGramPluginCard, completion: @escaping (Int?) -> Void) {
        guard runtime.isRunning, let context = runtime.manager?.context, let window = context.sharedContext.mainWindow, self.surfaces.values.filter({ $0.runtime === runtime && !$0.isPage }).count < 6 else {
            completion(nil)
            return
        }
        self.counter -= 1
        let surface = self.counter
        let controller = AyuGramPluginCardController(context: context, runtime: runtime, card: card, canvas: nil, palette: self.palette(context))
        let pending = AyuGramPluginBox(completion)
        controller.event = { [weak controller] name, data in
            switch name {
            case "button":
                pending.take()?(data.number("id").map { Int($0) })
                controller?.close()
            case "item":
                pending.take()?(data.number("index").map { Int($0) })
                controller?.close()
            case "dismiss":
                pending.take()?(nil)
            default:
                break
            }
        }
        controller.finished = { [weak self] in
            self?.surfaces.removeValue(forKey: surface)
            pending.take()?(nil)
        }
        self.surfaces[surface] = controller
        window.present(controller, on: .root)
    }

    func update(_ runtime: AyuGramPythonRuntime, _ values: [String: Any]) {
        guard let surface = values.number("surface") else {
            return
        }
        if let controller = self.surfaces[surface] {
            if controller.runtime === runtime {
                controller.update(values)
            }
        } else if let inline = self.inline[surface]?.value, inline.runtime === runtime, let changes = values["changes"] as? [[String: Any]] {
            inline.canvas.update(changes)
        }
    }

    func dismiss(_ runtime: AyuGramPythonRuntime, _ surface: Int64) {
        if let controller = self.surfaces[surface], controller.runtime === runtime {
            controller.close()
        }
        AyuGramPluginOverlays.shared.dismiss(runtime, surface)
    }

    func close(_ runtime: AyuGramPluginRuntime) {
        for controller in Array(self.surfaces.values) where controller.runtime === runtime {
            controller.close()
        }
        AyuGramPluginOverlays.shared.close(runtime)
    }

    func bulletin(_ runtime: AyuGramPythonRuntime, _ options: [String: Any], completion: @escaping (Bool) -> Void) {
        guard runtime.isRunning, let context = runtime.manager?.context, let window = context.sharedContext.mainWindow, UIApplication.shared.applicationState != .background else {
            completion(false)
            return
        }
        let text = [options.text("text"), options.text("subtitle")].compactMap { $0 }.joined(separator: "\n")
        let duration = options.number("duration") ?? 0
        let timeout = duration > 0 ? min(30.0, Double(duration) / 1000.0) : nil
        let button = options.text("button").map { String($0.prefix(40)) }
        let content: UndoOverlayContent
        if let icon = options.text("icon"), let image = AyuGramPluginPictures.symbol(icon, size: 22.0)?.withTintColor(.white, renderingMode: .alwaysOriginal) {
            content = .universalImage(image: image, size: nil, title: runtime.info.name, text: String(text.prefix(300)), customUndoText: button, timeout: timeout)
        } else {
            content = .info(title: runtime.info.name, text: String(text.prefix(300)), timeout: timeout, customUndoText: button)
        }
        let pending = AyuGramPluginBox(completion)
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        window.present(UndoOverlayController(presentationData: presentationData, content: content, elevatedLayout: false, action: { action in
            if case .undo = action {
                pending.take()?(true)
            } else if case .commit = action {
                pending.take()?(false)
            }
            return true
        }), on: .root)
    }
}

extension AyuGramPythonRuntime {
    func screenCall(_ method: String, _ arguments: AyuGramPluginArguments) -> AyuGramPluginReply? {
        switch method {
        case "ui.present":
            let options = self.imaging.captured(arguments.object(0))
            DispatchQueue.main.async {
                AyuGramPluginScreens.shared.present(self, options)
            }
        case "ui.update":
            let values = self.imaging.captured(arguments.object(0))
            DispatchQueue.main.async {
                AyuGramPluginScreens.shared.update(self, values)
            }
        case "ui.watch":
            let rows = arguments.object(0).flag("rows")
            return .value(ayuGramPluginOnMain { self.isRunning ? AyuGramPluginOverlays.shared.watch(self, rows: rows) : nil } ?? nil)
        case "ui.rows":
            let options = self.imaging.captured(arguments.object(0))
            DispatchQueue.main.async {
                AyuGramPluginRows.shared.arrange(self, options)
            }
        case "ui.mount":
            let options = self.imaging.captured(arguments.object(0))
            DispatchQueue.main.async {
                AyuGramPluginOverlays.shared.mount(self, options)
            }
        case "ui.dismiss":
            guard let surface = arguments.int64(0) else {
                return .arguments
            }
            DispatchQueue.main.async {
                AyuGramPluginScreens.shared.dismiss(self, surface)
            }
        default:
            return nil
        }
        return .value(true)
    }

    func screenPost(_ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) -> Bool {
        switch method {
        case "ui.bulletin":
            let options = arguments.object(0)
            DispatchQueue.main.async {
                AyuGramPluginScreens.shared.bulletin(self, options, completion: { pressed in
                    completion(.value(pressed))
                })
            }
        case "ui.dialog", "ui.androidDialog":
            let card = AyuGramPluginCard(dialog: arguments.object(0))
            DispatchQueue.main.async {
                AyuGramPluginScreens.shared.choose(self, card, completion: { index in
                    completion(.value(index ?? -1))
                })
            }
        case "ui.androidPrompt":
            let label = arguments.string(0) ?? ""
            let options = arguments.object(1)
            DispatchQueue.main.async {
                guard self.isRunning, let manager = self.manager else {
                    completion(.value(nil))
                    return
                }
                let pending = AyuGramPluginBox(completion)
                manager.prompt(title: label.isEmpty ? self.info.name : self.info.name + " · " + String(label.prefix(160)), value: options.text("value"), placeholder: options.text("placeholder"), completion: { value in
                    pending.take()?(.value(value))
                })
            }
        case "chat.pickPeer":
            AyuGramPluginNavigation.pickPeers(self, arguments.object(0), completion: completion)
        case "system.share":
            let options = arguments.object(0)
            let paths = (options["files"] as? [String] ?? []).prefix(30)
            guard paths.allSatisfy({ AyuGramPythonHost.Configuration.shares($0) }) else {
                completion(.failure("a file is outside of the plugin folders"))
                return true
            }
            DispatchQueue.main.async {
                guard self.isRunning, let context = self.manager?.context else {
                    completion(.value(false))
                    return
                }
                var items: [Any] = paths.map { URL(fileURLWithPath: $0) }
                if let text = options.text("text") {
                    items.insert(text, at: 0)
                }
                AyuGramPluginNavigation.share(context, items: items, completion: { done in
                    completion(.value(done))
                })
            }
        default:
            return false
        }
        return true
    }
}
