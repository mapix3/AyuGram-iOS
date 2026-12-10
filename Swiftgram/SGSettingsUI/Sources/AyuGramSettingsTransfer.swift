import Foundation
import UIKit
import UniformTypeIdentifiers
import Display
import AccountContext
import TelegramPresentationData
import PresentationDataUtils
import OverlayStatusController
import SGStrings
import SGSimpleSettings

private final class AyuSettingsDocumentPicker: UIDocumentPickerViewController, UIDocumentPickerDelegate {
    var picked: ((URL) -> Void)?

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        let picked = self.picked
        self.picked = nil
        if let url = urls.first {
            picked?(url)
        }
    }

    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        self.picked = nil
    }
}

private func ayuSettingsBuild() -> String {
    let info = Bundle.main.infoDictionary
    let version = info?["CFBundleShortVersionString"] as? String ?? ""
    let build = info?["CFBundleVersion"] as? String ?? ""
    return "\(version) (\(build))"
}

private func ayuSettingsAlert(context: AccountContext, title: String?, text: String, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    present(textAlertController(context: context, title: title, text: text, actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})]))
}

func ayuGramExportSettings(context: AccountContext, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    let sheet = ActionSheetController(presentationData: data)
    let run: (Bool) -> Void = { includeFiles in
        let progress = OverlayStatusController(theme: data.theme, type: .loading(cancelled: nil))
        present(progress)
        DispatchQueue.global(qos: .userInitiated).async {
            let result = try? AyuGramSettingsBackup.export(includeFiles: includeFiles, build: ayuSettingsBuild())
            DispatchQueue.main.async {
                progress.dismiss()
                guard let (url, summary) = result, let window = context.sharedContext.mainWindow else {
                    ayuSettingsAlert(context: context, title: nil, text: i18n("Ayu.Settings.ExportFailed", locale), present: present)
                    return
                }
                let activity = UIActivityViewController(activityItems: [url], applicationActivities: nil)
                if let view = window.viewController?.view {
                    activity.popoverPresentationController?.sourceView = view
                    activity.popoverPresentationController?.sourceRect = CGRect(origin: CGPoint(x: view.bounds.midX, y: view.bounds.midY), size: CGSize(width: 1.0, height: 1.0))
                }
                activity.completionWithItemsHandler = { _, completed, _, _ in
                    if completed && summary.skippedFiles > 0 {
                        ayuSettingsAlert(context: context, title: nil, text: i18n("Ayu.Settings.ExportSkipped", locale, "\(summary.skippedFiles)"), present: present)
                    }
                }
                window.presentNative(activity)
            }
        }
    }
    sheet.setItemGroups([
        ActionSheetItemGroup(items: [
            ActionSheetTextItem(title: i18n("Ayu.Settings.ExportInfo", locale)),
            ActionSheetButtonItem(title: i18n("Ayu.Settings.ExportAll", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                run(true)
            }),
            ActionSheetButtonItem(title: i18n("Ayu.Settings.ExportOnly", locale), action: { [weak sheet] in
                sheet?.dismissAnimated()
                run(false)
            })
        ]),
        ActionSheetItemGroup(items: [
            ActionSheetButtonItem(title: data.strings.Common_Cancel, action: { [weak sheet] in
                sheet?.dismissAnimated()
            })
        ])
    ])
    present(sheet)
}

func ayuGramImportSettings(context: AccountContext, present: @escaping (ViewController) -> Void) {
    let data = context.sharedContext.currentPresentationData.with { $0 }
    let locale = data.strings.baseLanguageCode
    var types: [UTType] = [.propertyList, .data]
    if let custom = UTType(filenameExtension: AyuGramSettingsBackup.fileExtension) {
        types.insert(custom, at: 0)
    }
    let picker = AyuSettingsDocumentPicker(forOpeningContentTypes: types, asCopy: true)
    picker.delegate = picker
    if data.theme.overallDarkAppearance {
        picker.overrideUserInterfaceStyle = .dark
    }
    picker.picked = { url in
        let payload: [String: Any]
        do {
            payload = try AyuGramSettingsBackup.read(url)
        } catch AyuGramSettingsBackupError.newerVersion {
            ayuSettingsAlert(context: context, title: nil, text: i18n("Ayu.Settings.ImportNewer", locale), present: present)
            return
        } catch {
            ayuSettingsAlert(context: context, title: nil, text: i18n("Ayu.Settings.ImportWrong", locale), present: present)
            return
        }
        let summary = AyuGramSettingsBackup.describe(payload)
        var text = i18n("Ayu.Settings.ImportConfirm", locale, "\(summary.settings)", "\(summary.files)")
        if let build = payload["build"] as? String, !build.isEmpty {
            text += "\n\n" + i18n("Ayu.Settings.ImportFrom", locale, build)
        }
        present(textAlertController(context: context, title: i18n("Ayu.Settings.Import", locale), text: text, actions: [
            TextAlertAction(type: .genericAction, title: data.strings.Common_Cancel, action: {}),
            TextAlertAction(type: .destructiveAction, title: i18n("Ayu.Settings.ImportApply", locale), action: {
                let applied = AyuGramSettingsBackup.apply(payload)
                var done = i18n("Ayu.Settings.ImportDone", locale, "\(applied.settings)", "\(applied.files)")
                if applied.skippedFiles > 0 {
                    done += "\n" + i18n("Ayu.Settings.ExportSkipped", locale, "\(applied.skippedFiles)")
                }
                present(textAlertController(context: context, title: i18n("Common.RestartRequired", locale), text: done, actions: [
                    TextAlertAction(type: .genericAction, title: i18n("Ayu.Later", locale), action: {}),
                    TextAlertAction(type: .defaultAction, title: i18n("Common.RestartNow", locale), action: {
                        exit(0)
                    })
                ]))
            })
        ]))
    }
    context.sharedContext.mainWindow?.presentNative(picker)
}
