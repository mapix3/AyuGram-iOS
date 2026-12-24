import Foundation
import UIKit
import UniformTypeIdentifiers
import Display
import SwiftSignalKit
import Postbox
import TelegramCore
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import ItemListUI
import PromptUI
import UndoUI
import OverlayStatusController
import SGSimpleSettings
import SGStrings

private final class AyuGramPluginsArguments {
    let market: () -> Void
    let toggleTranslate: (Bool) -> Void
    let toggle: (String, Bool) -> Void
    let open: (AyuGramPluginInfo) -> Void
    let installFile: () -> Void
    let installURL: () -> Void

    init(market: @escaping () -> Void, toggleTranslate: @escaping (Bool) -> Void, toggle: @escaping (String, Bool) -> Void, open: @escaping (AyuGramPluginInfo) -> Void, installFile: @escaping () -> Void, installURL: @escaping () -> Void) {
        self.market = market
        self.toggleTranslate = toggleTranslate
        self.toggle = toggle
        self.open = open
        self.installFile = installFile
        self.installURL = installURL
    }
}

private enum AyuGramPluginsEntry: ItemListNodeEntry {
    case market(Int, String, String)
    case translateDescriptions(Int, String, Bool)
    case marketInfo(Int, String)
    case header(Int, String)
    case plugin(Int, AyuGramPluginInfo)
    case empty(Int, String)
    case installFile(Int, String)
    case installURL(Int, String)
    case footer(Int, String)

    var section: ItemListSectionId {
        switch self {
        case .market, .translateDescriptions, .marketInfo:
            return 0
        case .header, .plugin, .empty:
            return 1
        case .installFile, .installURL, .footer:
            return 2
        }
    }

    var stableId: Int {
        switch self {
        case let .market(id, _, _), let .translateDescriptions(id, _, _), let .marketInfo(id, _), let .header(id, _), let .plugin(id, _), let .empty(id, _), let .installFile(id, _), let .installURL(id, _), let .footer(id, _):
            return id
        }
    }

    static func < (lhs: AyuGramPluginsEntry, rhs: AyuGramPluginsEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    static func == (lhs: AyuGramPluginsEntry, rhs: AyuGramPluginsEntry) -> Bool {
        switch (lhs, rhs) {
        case let (.market(lId, lText, lLabel), .market(rId, rText, rLabel)):
            return lId == rId && lText == rText && lLabel == rLabel
        case let (.translateDescriptions(lId, lText, lVal), .translateDescriptions(rId, rText, rVal)):
            return lId == rId && lText == rText && lVal == rVal
        case let (.marketInfo(lId, lText), .marketInfo(rId, rText)):
            return lId == rId && lText == rText
        case let (.header(lId, lText), .header(rId, rText)):
            return lId == rId && lText == rText
        case let (.plugin(lId, lInfo), .plugin(rId, rInfo)):
            return lId == rId && lInfo == rInfo
        case let (.empty(lId, lText), .empty(rId, rText)):
            return lId == rId && lText == rText
        case let (.installFile(lId, lText), .installFile(rId, rText)):
            return lId == rId && lText == rText
        case let (.installURL(lId, lText), .installURL(rId, rText)):
            return lId == rId && lText == rText
        case let (.footer(lId, lText), .footer(rId, rText)):
            return lId == rId && lText == rText
        default:
            return false
        }
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        let args = arguments as! AyuGramPluginsArguments
        switch self {
        case let .market(_, text, label):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon("bag.fill", color: AyuGramRowColor.purple), title: text, label: label, sectionId: self.section, style: .blocks, action: {
                args.market()
            })
        case let .translateDescriptions(_, text, value):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon("character.book.closed.fill", color: AyuGramRowColor.blue), title: text, value: value, maximumNumberOfLines: 0, sectionId: self.section, style: .blocks, updated: { value in
                args.toggleTranslate(value)
            })
        case let .marketInfo(_, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        case let .header(_, text):
            return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
        case let .plugin(_, info):
            let detail: String
            if info.forged != nil {
                detail = i18n("Ayu.Plugins.ForgedStatus", presentationData.strings.baseLanguageCode)
            } else if info.launchFailed == true {
                detail = i18n("Ayu.Plugins.StartFailed", presentationData.strings.baseLanguageCode)
            } else {
                detail = ([info.version] + (info.author.isEmpty ? [] : [info.author]) + (info.isPython ? ["Python"] : [])).joined(separator: " · ")
            }
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: info.name, text: detail, value: info.enabled, maximumNumberOfLines: 1, sectionId: self.section, style: .blocks, updated: { value in
                args.toggle(info.id, value)
            }, action: {
                args.open(info)
            })
        case let .empty(_, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        case let .installFile(_, text):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon("doc.badge.plus", color: AyuGramRowColor.blue), title: text, label: "", sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
                args.installFile()
            })
        case let .installURL(_, text):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, icon: ayuGramRowIcon("link", color: AyuGramRowColor.teal), title: text, label: "", sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
                args.installURL()
            })
        case let .footer(_, text):
            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
        }
    }
}

final class AyuGramPluginPickerDelegate: NSObject, UIDocumentPickerDelegate {
    let picked: (URL) -> Void
    var keepAlive: AyuGramPluginPickerDelegate?

    init(picked: @escaping (URL) -> Void) {
        self.picked = picked
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        if let url = urls.first {
            self.picked(url)
        }
        self.keepAlive = nil
    }

    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        self.keepAlive = nil
    }
}

func ayuGramPluginPermissionTitle(_ permission: String, locale: String) -> String {
    return i18n("Ayu.Plugins.Perm." + permission, locale)
}

func ayuGramPluginPermissionSymbol(_ permission: String) -> String {
    switch permission {
    case "messages.read":
        return "bubble.left.fill"
    case "messages.send":
        return "paperplane.fill"
    case "messages.intercept":
        return "slider.horizontal.3"
    case "account.basic":
        return "person.crop.circle.fill"
    case "ui.inject":
        return "rectangle.3.group.fill"
    case "network.client":
        return "globe"
    case "notifications":
        return "bell.fill"
    case "translate":
        return "character.book.closed.fill"
    case "telegram.api":
        return "terminal.fill"
    default:
        return "lock.shield.fill"
    }
}

func ayuGramOpenPluginSheet(context: AccountContext, info: AyuGramPluginInfo, present: @escaping (ViewController) -> Void, push: ((ViewController) -> Void)? = nil) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let sheet = ActionSheetController(presentationData: presentationData)
    var items: [ActionSheetItem] = []
    var description: [String] = [info.name + " " + info.version]
    if !info.description.isEmpty {
        description.append(info.description)
    }
    if let forged = info.forged {
        description.append(i18n("Ayu.Plugins.Forged", locale) + "\n" + forged)
    }
    if info.isPython {
        description.append(i18n("Ayu.Py.InstallKind", locale))
    } else if !info.permissions.isEmpty {
        description.append(info.permissions.map { ayuGramPluginPermissionTitle($0, locale: locale) }.joined(separator: ", "))
    }
    items.append(ActionSheetTextItem(title: description.joined(separator: "\n")))
    if info.enabled && info.isPython && AyuGramPluginManager.shared.pluginHasSettings(info.id) {
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Py.Settings", locale), color: .accent, action: { [weak sheet] in
            sheet?.dismissAnimated()
            let controller = ayuGramPythonSettingsController(context: context, pluginId: info.id, title: info.name)
            if let push {
                push(controller)
            } else {
                present(controller)
            }
        }))
    }
    if info.denied?.contains("telegram.api") == true {
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Plugins.AllowRequests", locale), color: .accent, action: { [weak sheet] in
            sheet?.dismissAnimated()
            AyuGramPluginManager.shared.decide("telegram.api", for: info.id, allowed: true)
            AyuGramPluginManager.shared.reload(info.id)
        }))
    }
    items.append(ActionSheetButtonItem(title: i18n("Ayu.Plugins.Log", locale), color: .accent, action: { [weak sheet] in
        sheet?.dismissAnimated()
        let log = AyuGramPluginManager.shared.log(info.id)
        let text = log.isEmpty ? i18n("Ayu.Plugins.LogEmpty", locale) : log.suffix(40).joined(separator: "\n")
        present(textAlertController(context: context, title: info.name, text: text, actions: [
            TextAlertAction(type: .genericAction, title: i18n("Ayu.AICopy", locale), action: {
                UIPasteboard.general.string = log.joined(separator: "\n")
            }),
            TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})
        ]))
    }))
    if info.enabled || info.launchFailed == true {
        items.append(ActionSheetButtonItem(title: i18n("Ayu.Plugins.Reload", locale), color: .accent, action: { [weak sheet] in
            sheet?.dismissAnimated()
            if info.enabled {
                AyuGramPluginManager.shared.reload(info.id)
            } else {
                AyuGramPluginManager.shared.setEnabled(info.id, true)
            }
        }))
    }
    items.append(ActionSheetButtonItem(title: i18n("Ayu.Plugins.Delete", locale), color: .destructive, action: { [weak sheet] in
        sheet?.dismissAnimated()
        AyuGramPluginManager.shared.remove(info.id)
    }))
    sheet.setItemGroups([
        ActionSheetItemGroup(items: items),
        ActionSheetItemGroup(items: [ActionSheetButtonItem(title: presentationData.strings.Common_Cancel, color: .accent, action: { [weak sheet] in sheet?.dismissAnimated() })])
    ])
    present(sheet)
}

public func ayuGramPresentPluginInstall(context: AccountContext, package: AyuGramPluginPackage, notice: String? = nil, present: @escaping (ViewController) -> Void, completion: ((AyuGramPluginInfo?) -> Void)? = nil) {
    guard package.info.isPython else {
        ayuGramOfferPluginInstall(context: context, package: package, inspection: nil, notice: notice, present: present, completion: completion)
        return
    }
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let progress = OverlayStatusController(theme: presentationData.theme, type: .loading(cancelled: nil))
    let shown = DispatchWorkItem(block: {
        present(progress)
    })
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: shown)
    AyuGramPluginManager.shared.inspect(package, completion: { package, inspection in
        shown.cancel()
        progress.dismiss()
        guard AyuGramPluginManager.shared.accountPeerId == context.account.peerId else {
            completion?(nil)
            return
        }
        if let refusal = inspection.refusal(locale: presentationData.strings.baseLanguageCode) {
            present(textAlertController(context: context, title: package.info.name, text: refusal, actions: [TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {
                completion?(nil)
            })], dismissOnOutsideTap: false))
            return
        }
        ayuGramOfferPluginInstall(context: context, package: package, inspection: inspection, notice: notice, present: present, completion: completion)
    })
}

private func ayuGramOfferPluginInstall(context: AccountContext, package: AyuGramPluginPackage, inspection: AyuGramPythonInspection?, notice: String?, present: @escaping (ViewController) -> Void, completion: ((AyuGramPluginInfo?) -> Void)?) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    var lines: [String] = []
    lines.append(package.info.name + " " + package.info.version + (package.info.author.isEmpty ? "" : " · " + package.info.author))
    if !package.info.description.isEmpty {
        lines.append(package.info.description)
    }
    if let inspection {
        lines.append("\n" + i18n("Ayu.Py.InstallKind", locale))
        lines.append(contentsOf: inspection.summary(locale: locale))
        lines.append("\n" + i18n("Ayu.Py.InstallAccess", locale))
    } else if package.info.permissions.isEmpty {
        lines.append("\n" + i18n("Ayu.Plugins.NoPermissions", locale))
    } else {
        lines.append("\n" + i18n("Ayu.Plugins.Requests", locale))
        for permission in package.info.permissions {
            lines.append("• " + ayuGramPluginPermissionTitle(permission, locale: locale))
        }
    }
    if !package.info.domains.isEmpty && !package.info.isPython {
        lines.append("\n" + i18n("Ayu.Plugins.Domains", locale) + " " + package.info.domains.joined(separator: ", "))
    }
    if let notice, !notice.isEmpty {
        lines.append("\n" + notice)
    }
    lines.append("\n" + i18n("Ayu.Plugins.Warning", locale))
    let exists = AyuGramPluginManager.shared.plugins.contains(where: { $0.id == package.info.id })
    present(textAlertController(context: context, title: i18n(exists ? "Ayu.Plugins.UpdateTitle" : "Ayu.Plugins.InstallTitle", locale), text: lines.joined(separator: "\n"), actions: [
        TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {
            completion?(nil)
        }),
        TextAlertAction(type: .defaultAction, title: i18n(exists ? "Ayu.Plugins.Update" : "Ayu.Plugins.Install", locale), action: {
            guard AyuGramPluginManager.shared.accountPeerId == context.account.peerId else {
                completion?(nil)
                return
            }
            AyuGramPluginManager.shared.install(package) { installed in
                completion?(installed ? package.info : nil)
                guard !installed, AyuGramPluginManager.shared.accountPeerId == context.account.peerId else {
                    return
                }
                let failedToStart = AyuGramPluginManager.shared.plugins.contains { $0.id == package.info.id && $0.launchFailed == true }
                let reason = AyuGramPluginManager.shared.log(package.info.id).last(where: { $0.contains(" ERROR ") }).map { "\n\n" + String($0.prefix(600)) } ?? ""
                present(textAlertController(context: context, title: package.info.name, text: i18n(failedToStart ? "Ayu.Plugins.StartFailed" : "Ayu.Plugins.InstallFailed", locale) + reason, actions: [TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})]))
            }
        })
    ], dismissOnOutsideTap: completion == nil))
}

func ayuGramConfirmPluginScan(context: AccountContext, name: String, present: @escaping (ViewController) -> Void, cancel: (() -> Void)? = nil, skip: (() -> Void)? = nil, scan: @escaping () -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    var actions = [TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {
        cancel?()
    })]
    if let skip {
        actions.append(TextAlertAction(type: .genericAction, title: i18n("Ayu.Plugins.SkipScan", locale), action: skip))
    }
    actions.append(TextAlertAction(type: .defaultAction, title: i18n("Ayu.Plugins.Scan", locale), action: scan))
    present(textAlertController(context: context, title: i18n("Ayu.Plugins.ScanConsentTitle", locale), text: i18n("Ayu.Plugins.ScanConsentText", locale) + "\n\n" + String(name.prefix(128)), actions: actions, actionLayout: .vertical, dismissOnOutsideTap: cancel == nil))
}

private func ayuGramAskPluginPassword(context: AccountContext, fileURL: URL, isWrong: Bool, present: @escaping (ViewController) -> Void, completion: ((Bool) -> Void)?) {
    let locale = context.sharedContext.currentPresentationData.with { $0 }.strings.baseLanguageCode
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent("ayugram-locked-" + UUID().uuidString, isDirectory: true)
    let copy = folder.appendingPathComponent(fileURL.lastPathComponent)
    do {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try FileManager.default.copyItem(at: fileURL, to: copy)
    } catch {
        completion?(false)
        return
    }
    var isAnswered = false
    let finish: (String?) -> Void = { password in
        guard !isAnswered else {
            return
        }
        isAnswered = true
        defer {
            try? FileManager.default.removeItem(at: folder)
        }
        guard let password, !password.isEmpty else {
            completion?(false)
            return
        }
        ayuGramInstallPlugin(context: context, fileURL: copy, password: password, present: present, completion: completion)
    }
    present(promptController(context: context, text: i18n(isWrong ? "Ayu.Plugins.WrongPassword" : "Ayu.Plugins.Password", locale), value: "", placeholder: i18n("Ayu.Plugins.PasswordPlaceholder", locale), characterLimit: 256, apply: finish, dismissed: {
        finish(nil)
    }))
}

public func ayuGramInstallPlugin(context: AccountContext, fileURL: URL, password: String? = nil, present: @escaping (ViewController) -> Void, completion: ((Bool) -> Void)? = nil) {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    do {
        let package = try ayuGramReadPluginPackage(at: fileURL, password: password)
        let unscanned = i18n("Ayu.Plugins.NotScanned", locale)
        let finish: ((AyuGramPluginInfo?) -> Void)? = completion.map { completion in
            return { info in
                completion(info != nil)
            }
        }
        let skip = {
            ayuGramPresentPluginInstall(context: context, package: package, notice: unscanned, present: present, completion: finish)
        }
        guard AyuGramServer.isEnabled, password == nil, let data = try? Data(contentsOf: fileURL), data.count <= 2 * 1024 * 1024 else {
            skip()
            return
        }
        ayuGramConfirmPluginScan(context: context, name: fileURL.lastPathComponent, present: present, cancel: {
            completion?(false)
        }, skip: skip) {
            AyuGramMarketClient.shared.scan(data: data, name: fileURL.lastPathComponent, completion: { scan in
                ayuGramPresentPluginInstall(context: context, package: package, notice: scan.map { ayuGramMarketScanText($0, locale: locale) } ?? unscanned, present: present, completion: finish)
            })
        }
    } catch AyuGramPluginParseError.password(let isWrong) {
        ayuGramAskPluginPassword(context: context, fileURL: fileURL, isWrong: isWrong, present: present, completion: completion)
    } catch {
        completion?(false)
        present(textAlertController(context: context, title: nil, text: i18n("Ayu.Plugins.BadFile", locale), actions: [TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})]))
    }
}

public func ayuGramIsPluginFileName(_ name: String) -> Bool {
    let lower = name.lowercased()
    return [".js", ".plugin", ".wgplugin", ".py", ".elyx", ".eaf"].contains(where: { lower.hasSuffix($0) })
}

public func ayuGramInstallPluginFromMessage(context: AccountContext, message: Message, present: @escaping (ViewController) -> Void) {
    guard let file = message.media.first(where: { $0 is TelegramMediaFile }) as? TelegramMediaFile else {
        return
    }
    let name = ((file.fileName ?? "plugin.js") as NSString).lastPathComponent
    guard !name.isEmpty, !name.utf8.contains(0) else { return }
    let _ = (context.account.postbox.mediaBox.resourceData(file.resource, option: .complete(waitUntilFetchStatus: false))
    |> filter { $0.complete }
    |> take(1)
    |> deliverOnMainQueue).startStandalone(next: { data in
        let target = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + "-" + name)
        defer { try? FileManager.default.removeItem(at: target) }
        guard data.export(to: target.path) else {
            return
        }
        ayuGramInstallPlugin(context: context, fileURL: target, present: present)
    })
    let _ = fetchedMediaResource(mediaBox: context.account.postbox.mediaBox, userLocation: .peer(message.id.peerId), userContentType: .file, reference: .media(media: .message(message: MessageReference(message), media: file), resource: file.resource)).startStandalone()
}

public func ayuGramPluginsController(context: AccountContext) -> ViewController {
    var presentImpl: ((ViewController) -> Void)?
    var openImpl: ((AyuGramPluginInfo) -> Void)?
    var installFileImpl: (() -> Void)?
    var installURLImpl: (() -> Void)?
    var marketImpl: (() -> Void)?
    var pushImpl: ((ViewController) -> Void)?
    let arguments = AyuGramPluginsArguments(market: {
        marketImpl?()
    }, toggleTranslate: { value in
        AyuGramPluginTranslator.enabled = value
    }, toggle: { id, value in
        AyuGramPluginManager.shared.setEnabled(id, value)
    }, open: { info in
        openImpl?(info)
    }, installFile: {
        installFileImpl?()
    }, installURL: {
        installURLImpl?()
    })
    let changes = Signal<Int, NoError> { subscriber in
        subscriber.putNext(0)
        let observer = NotificationCenter.default.addObserver(forName: AyuGramPluginManager.didChange, object: nil, queue: .main, using: { _ in
            subscriber.putNext(0)
        })
        return ActionDisposable {
            NotificationCenter.default.removeObserver(observer)
        }
    }
    let signal = combineLatest(context.sharedContext.presentationData, changes)
    |> map { presentationData, _ -> (ItemListControllerState, (ItemListNodeState, Any)) in
        let locale = presentationData.strings.baseLanguageCode
        var entries: [AyuGramPluginsEntry] = []
        entries.append(.market(-3, i18n("Ayu.Market.Title", locale), ""))
        entries.append(.translateDescriptions(-2, i18n("Ayu.Plugins.TranslateDescriptions", locale), AyuGramPluginTranslator.enabled))
        entries.append(.marketInfo(-1, i18n("Ayu.Market.EntryInfo", locale)))
        entries.append(.header(0, i18n("Ayu.Plugins.Installed", locale)))
        let plugins = AyuGramPluginManager.shared.plugins.sorted(by: { $0.installedAt < $1.installedAt })
        if plugins.isEmpty {
            entries.append(.empty(1, i18n("Ayu.Plugins.Empty", locale)))
        }
        for (index, plugin) in plugins.enumerated() {
            entries.append(.plugin(10 + index, plugin))
        }
        entries.append(.installFile(1000, i18n("Ayu.Plugins.FromFile", locale)))
        entries.append(.installURL(1001, i18n("Ayu.Plugins.FromURL", locale)))
        entries.append(.footer(1002, i18n("Ayu.Plugins.Footer", locale)))
        let state = ItemListControllerState(presentationData: ItemListPresentationData(presentationData), title: .text(i18n("Ayu.Plugins.Title", locale)), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: presentationData.strings.Common_Back))
        return (state, (ItemListNodeState(presentationData: ItemListPresentationData(presentationData), entries: entries, style: .blocks), arguments))
    }
    let controller = ItemListController(context: context, state: signal)
    presentImpl = { [weak controller] next in
        controller?.present(next, in: .window(.root))
    }
    pushImpl = { [weak controller] next in
        (controller?.navigationController as? NavigationController)?.pushViewController(next)
    }
    marketImpl = { [weak controller] in
        ayuGramWithServer(context: context, present: { controller?.present($0, in: .window(.root)) }) {
            (controller?.navigationController as? NavigationController)?.pushViewController(ayuGramMarketController(context: context))
        }
    }
    installFileImpl = { [weak controller] in
        guard let controller else {
            return
        }
        var types: [UTType] = [.javaScript, .pythonScript, .zip, .plainText]
        types.append(contentsOf: ["plugin", "elyx", "eaf"].compactMap { UTType(filenameExtension: $0) })
        types.append(.data)
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: types, asCopy: true)
        let delegate = AyuGramPluginPickerDelegate(picked: { url in
            ayuGramInstallPlugin(context: context, fileURL: url, present: { next in
                presentImpl?(next)
            })
        })
        delegate.keepAlive = delegate
        picker.delegate = delegate
        controller.view.window?.rootViewController?.present(picker, animated: true)
    }
    installURLImpl = {
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        let locale = presentationData.strings.baseLanguageCode
        presentImpl?(promptController(context: context, text: i18n("Ayu.Plugins.URLPrompt", locale), value: "", placeholder: "https://…/plugin.js", characterLimit: 1000, apply: { value in
            guard let value, let url = URL(string: value.trimmingCharacters(in: .whitespacesAndNewlines)), url.scheme?.lowercased() == "https" else {
                return
            }
            URLSession.shared.downloadTask(with: url, completionHandler: { location, response, _ in
                let component = (url.lastPathComponent as NSString).lastPathComponent
                let name = component.isEmpty ? "plugin.js" : component
                let target = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + "-" + (ayuGramIsPluginFileName(name) ? name : name + ".js"))
                let saved = location.map { temporary in
                    !name.utf8.contains(0) && response?.url?.scheme?.lowercased() == "https" &&
                    (response as? HTTPURLResponse)?.statusCode == 200 && (try? FileManager.default.moveItem(at: temporary, to: target)) != nil
                } ?? false
                DispatchQueue.main.async {
                    guard saved else {
                        presentImpl?(textAlertController(context: context, title: nil, text: i18n("Ayu.Plugins.BadFile", locale), actions: [TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})]))
                        return
                    }
                    defer { try? FileManager.default.removeItem(at: target) }
                    ayuGramInstallPlugin(context: context, fileURL: target, present: { next in
                        presentImpl?(next)
                    })
                }
            }).resume()
        }))
    }
    openImpl = { info in
        ayuGramOpenPluginSheet(context: context, info: info, present: { next in
            presentImpl?(next)
        }, push: { next in
            pushImpl?(next)
        })
    }
    return controller
}
