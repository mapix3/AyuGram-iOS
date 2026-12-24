import Foundation
import UIKit
import UserNotifications
import Display
import Postbox
import TelegramCore
import SwiftSignalKit
import AccountContext
import DeviceModel
import TelegramPresentationData
import PresentationDataUtils
import PromptUI
import UndoUI
import SGSimpleSettings
import SGStrings

extension AyuGramPluginManager {
    public static let settingsDidChange = Notification.Name("AyuGramPluginSettingsDidChange")

    func settingsChanged(_ id: String) {
        DispatchQueue.main.async {
            NotificationCenter.default.post(name: AyuGramPluginManager.settingsDidChange, object: nil, userInfo: ["id": id])
        }
    }

    func hostInfo() -> [String: Any] {
        guard let context = self.context else {
            return [:]
        }
        let info = Bundle.main.infoDictionary ?? [:]
        let screen = self.screen
        let system = ProcessInfo.processInfo.operatingSystemVersion
        return [
            "language": self.languageCode,
            "region": Locale.current.regionCode ?? "",
            "layer": Int(Serialization().currentLayer()),
            "zone": TimeZone.current.identifier,
            "me": context.account.peerId.id._internalGetInt64Value(),
            "version": info["CFBundleShortVersionString"] as? String ?? "1.0",
            "build": info["CFBundleVersion"] as? String ?? "1",
            "bundle": Bundle.main.bundleIdentifier ?? "",
            "system": "\(system.majorVersion).\(system.minorVersion)" + (system.patchVersion > 0 ? ".\(system.patchVersion)" : ""),
            "screen": [Double(screen.width), Double(screen.height)],
            "timeOffset": context.account.network.globalTimeDifference,
            "dc": context.account.network.datacenterId,
            "model": DeviceModel.current.modelName,
            "clock24": context.sharedContext.currentPresentationData.with { $0.dateTimeFormat.timeFormat == .military },
            "frames": self.display.frames,
            "insets": self.display.insets,
            "tablet": UIDevice.current.userInterfaceIdiom == .pad,
            "tl": true,
            "views": true,
            "screens": true,
            "rows": true,
            "bulletin": true,
            "fileHooks": true,
            "links": true
        ]
    }

    func themeInfo() -> [String: Any] {
        guard let context = self.context else {
            return [:]
        }
        let theme = context.sharedContext.currentPresentationData.with { $0.theme }
        let color: (UIColor) -> Int64 = { Int64($0.argb) }
        return [
            "dark": theme.overallDarkAppearance,
            "text": color(theme.list.itemPrimaryTextColor),
            "background": color(theme.list.itemBlocksBackgroundColor),
            "grouped": color(theme.list.blocksBackgroundColor),
            "secondary": color(theme.list.itemSecondaryTextColor),
            "placeholder": color(theme.list.itemPlaceholderTextColor),
            "accent": color(theme.list.itemAccentColor),
            "onAccent": color(theme.list.itemCheckColors.foregroundColor),
            "destructive": color(theme.list.itemDestructiveColor),
            "positive": color(theme.list.freeTextSuccessColor),
            "separator": color(theme.list.itemBlocksSeparatorColor),
            "icon": color(theme.list.itemSecondaryTextColor),
            "dialog": color(theme.actionSheet.opaqueItemBackgroundColor),
            "bar": color(theme.rootController.navigationBar.opaqueBackgroundColor),
            "selection": color(theme.list.itemHighlightedBackgroundColor),
            "incoming": color(theme.chat.message.incoming.bubble.withWallpaper.fill.first ?? theme.list.itemBlocksBackgroundColor),
            "outgoing": color(theme.chat.message.outgoing.bubble.withWallpaper.fill.first ?? theme.list.itemAccentColor),
            "toast": 0xee1c1c1e as Int64,
            "onDark": 0xffffffff as Int64
        ]
    }

    func localized(_ name: String) -> String? {
        guard let strings = self.context?.sharedContext.currentPresentationData.with({ $0.strings }) else {
            return nil
        }
        switch name {
        case "OK":
            return strings.Common_OK
        case "Cancel":
            return strings.Common_Cancel
        case "Done":
            return strings.Common_Done
        case "Close":
            return strings.Common_Close
        case "Delete":
            return strings.Common_Delete
        case "Edit":
            return strings.Common_Edit
        case "Save":
            return strings.Common_Save
        case "Next":
            return strings.Common_Next
        case "Back":
            return strings.Common_Back
        case "Search":
            return strings.Common_Search
        case "Yes":
            return strings.Common_Yes
        case "No":
            return strings.Common_No
        case "Copy":
            return strings.Conversation_ContextMenuCopy
        case "Reply":
            return strings.Conversation_ContextMenuReply
        case "Forward":
            return strings.Conversation_ContextMenuForward
        case "Settings":
            return strings.Settings_Title
        case "SavedMessages":
            return strings.DialogList_SavedMessages
        default:
            return nil
        }
    }

    func canPresent(for runtime: AyuGramPluginRuntime) -> Bool {
        return UIApplication.shared.applicationState == .active && self.context?.sharedContext.mainWindow != nil && runtime.isRunning
    }

    func toast(_ text: String, title: String? = nil) {
        guard let context = self.context else {
            return
        }
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        context.sharedContext.mainWindow?.present(UndoOverlayController(presentationData: presentationData, content: .info(title: title, text: text, timeout: nil, customUndoText: nil), elevatedLayout: false, action: { _ in return true }), on: .root)
    }

    func openChat(peerId: EnginePeer.Id) {
        guard let context = self.context else {
            return
        }
        context.sharedContext.navigateToChat(accountId: context.account.id, peerId: peerId, messageId: nil)
    }

    func openURL(_ url: URL) {
        guard let context = self.context else {
            return
        }
        let host = url.host?.lowercased() ?? ""
        guard ["tg", "ayugram"].contains(url.scheme?.lowercased() ?? "") || ["t.me", "telegram.me", "telegram.dog"].contains(host) || host.hasSuffix(".t.me") else {
            context.sharedContext.applicationBindings.openUrl(url.absoluteString)
            return
        }
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        context.sharedContext.openExternalUrl(context: context, urlContext: .generic, url: url.absoluteString, forceExternal: false, presentationData: presentationData, navigationController: AyuGramPluginNavigation.root(of: context), dismissInput: {})
    }

    func alert(title: String, text: String, confirm: Bool, completion: @escaping (Bool) -> Void) {
        guard let context = self.context else {
            completion(false)
            return
        }
        let presentationData = context.sharedContext.currentPresentationData.with { $0 }
        var actions: [TextAlertAction] = []
        if confirm {
            actions.append(TextAlertAction(type: .genericAction, title: presentationData.strings.Common_Cancel, action: {
                completion(false)
            }))
        }
        actions.append(TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {
            completion(true)
        }))
        context.sharedContext.mainWindow?.present(textAlertController(context: context, title: title, text: String(text.prefix(2000)), actions: actions), on: .root)
    }

    func prompt(title: String, value: String?, placeholder: String?, completion: @escaping (String?) -> Void) {
        guard let context = self.context else {
            completion(nil)
            return
        }
        context.sharedContext.mainWindow?.present(promptController(context: context, text: title, value: value, placeholder: placeholder, characterLimit: 4000, apply: { value in
            completion(value)
        }, dismissed: {
            completion(nil)
        }), on: .root)
    }

    func send(peerId: EnginePeer.Id, text: String, silent: Bool, completion: @escaping (Int?) -> Void) {
        guard let context = self.context else {
            completion(nil)
            return
        }
        var attributes: [MessageAttribute] = []
        if silent {
            attributes.append(NotificationInfoMessageAttribute(flags: .muted))
        }
        let _ = (enqueueMessages(account: context.account, peerId: peerId, messages: [.message(text: text, attributes: attributes, inlineStickers: [:], mediaReference: nil, threadId: nil, replyToMessageId: nil, replyToStoryId: nil, localGroupingKey: nil, correlationId: nil, bubbleUpEmojiOrStickersets: [])])
        |> deliverOnMainQueue).startStandalone(next: { ids in
            completion(ids.first.flatMap { $0 }.map { Int($0.id) })
        })
    }

    func messages(peerId: EnginePeer.Id, limit: Int, completion: @escaping ([[String: Any]]) -> Void) {
        guard let context = self.context else {
            completion([])
            return
        }
        let accountPeerId = context.account.peerId
        let _ = (context.engine.ayuGramRecentMessages(peerId: peerId, limit: limit)
        |> take(1)).startStandalone(next: { list in
            completion(list.map { message -> [String: Any] in
                return ["id": Int(message.id.id), "peerId": String(peerId.toInt64()), "text": message.text, "date": Int(message.timestamp), "isOutgoing": !message.flags.contains(.Incoming) || message.author?.id == accountPeerId, "authorId": message.author.map { String($0.id.toInt64()) } ?? ""]
            })
        })
    }

    func me(completion: @escaping ([String: Any]?) -> Void) {
        guard let context = self.context else {
            completion(nil)
            return
        }
        let _ = (context.engine.data.get(TelegramEngine.EngineData.Item.Peer.Peer(id: context.account.peerId))
        |> take(1)).startStandalone(next: { peer in
            guard let peer, case let .user(user) = peer else {
                completion(nil)
                return
            }
            completion(["id": String(user.id.toInt64()), "firstName": user.firstName ?? "", "lastName": user.lastName ?? "", "username": user.addressName ?? "", "isPremium": peer.isPremium])
        })
    }

    private func notificationId(_ runtime: AyuGramPluginRuntime, _ id: String) -> String {
        return "ayugram.plugin." + runtime.info.id + "." + id
    }

    func notify(_ runtime: AyuGramPluginRuntime, _ options: [String: Any]) {
        let content = UNMutableNotificationContent()
        let title = options.text("title") ?? ""
        content.title = String((title.isEmpty || title == runtime.info.name ? runtime.info.name : runtime.info.name + " · " + title).prefix(120))
        content.body = String((options.text("text") ?? "").prefix(600))
        content.sound = .default
        let request = UNNotificationRequest(identifier: self.notificationId(runtime, options.text("id") ?? UUID().uuidString), content: content, trigger: UNTimeIntervalNotificationTrigger(timeInterval: 1.0, repeats: false))
        UNUserNotificationCenter.current().add(request, withCompletionHandler: { error in
            if let error {
                runtime.log("warn", "The notification was not shown: " + error.localizedDescription)
            }
        })
    }

    func cancelNotification(_ runtime: AyuGramPluginRuntime, _ id: String) {
        let identifier = self.notificationId(runtime, id)
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [identifier])
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: [identifier])
    }

    func pythonPlugins() -> [[String: Any]] {
        return self.plugins.filter { $0.isPython }.map { plugin -> [String: Any] in
            return ["id": AyuGramPythonRuntime.name(of: plugin.id), "name": plugin.name, "version": plugin.version, "author": plugin.author, "description": plugin.description, "enabled": plugin.enabled]
        }
    }

    private func installed(_ name: String) -> AyuGramPluginInfo? {
        let plugins = self.plugins
        return plugins.first(where: { $0.id == AyuGramPythonRuntime.prefix + name }) ?? plugins.first(where: { $0.isPython && $0.id == name })
    }

    func pythonPlugin(_ name: String) -> [String: Any]? {
        guard let plugin = self.installed(name) else {
            return nil
        }
        return ["settings": self.pluginHasSettings(plugin.id), "enabled": plugin.enabled]
    }

    func openSettings(_ name: String) {
        guard let context = self.context, let root = AyuGramPluginNavigation.root(of: context) else {
            return
        }
        guard !name.isEmpty, let plugin = self.installed(name) else {
            root.pushViewController(ayuGramPluginsController(context: context))
            return
        }
        if self.pluginHasSettings(plugin.id) {
            root.pushViewController(ayuGramPythonSettingsController(context: context, pluginId: plugin.id, title: plugin.name))
        } else {
            ayuGramOpenPluginSheet(context: context, info: plugin, present: { controller in
                context.sharedContext.mainWindow?.present(controller, on: .root)
            }, push: { controller in
                root.pushViewController(controller)
            })
        }
    }

    func managePlugins(_ runtime: AyuGramPluginRuntime, _ method: String, _ arguments: AyuGramPluginArguments, completion: @escaping AyuGramPluginCompletion) {
        DispatchQueue.main.async {
            guard runtime.isCurrent, let context = self.context else {
                completion(.unloaded)
                return
            }
            let locale = self.languageCode
            if method == "plugins.install" {
                guard let path = arguments.string(0), AyuGramPythonHost.Configuration.shares(path) else {
                    completion(.failure("the file is outside of the plugin folders"))
                    return
                }
                ayuGramInstallPlugin(context: context, fileURL: URL(fileURLWithPath: path), present: { controller in
                    context.sharedContext.mainWindow?.present(controller, on: .root)
                }, completion: { installed in
                    completion(installed ? .value(true) : .failure("the plugin was not installed"))
                })
                return
            }
            guard let plugin = self.installed(arguments.string(0) ?? "") else {
                completion(.failure("the plugin is not installed"))
                return
            }
            let isEnabling = arguments.bool(1)
            let perform: () -> Void = {
                if method == "plugins.remove" {
                    self.remove(plugin.id)
                } else {
                    self.setEnabled(plugin.id, isEnabling)
                }
            }
            if plugin.id == runtime.info.id {
                completion(.value(true))
                perform()
                return
            }
            let key = method == "plugins.remove" ? "Ayu.Plugins.Ask.Remove" : (isEnabling ? "Ayu.Plugins.Ask.Enable" : "Ayu.Plugins.Ask.Disable")
            self.consents.ask(key: runtime.info.id + method + plugin.id, runtime: runtime, text: i18n(key, locale, plugin.name), allow: i18n("Ayu.Plugins.AllowOnce", locale), isDangerous: method == "plugins.remove", completion: { allowed in
                if allowed {
                    perform()
                    completion(.value(true))
                } else {
                    completion(.failure("the user did not allow it"))
                }
            })
        }
    }
}
