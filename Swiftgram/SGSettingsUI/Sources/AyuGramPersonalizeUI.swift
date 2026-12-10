import Foundation
import UIKit
import CoreText
import UniformTypeIdentifiers
import PhotosUI
import AsyncDisplayKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import SGSimpleSettings
import SGStrings

private struct AyuGramFontOption {
    let id: String
    let title: String
}

private final class AyuGramFontTweakController: UIViewController {
    private let theme: PresentationTheme
    private let locale: String
    private let family: String
    private let fontTitle: String
    private let selected: Bool
    private let previewCard = UIView()
    private let previewTitle = UILabel()
    private let previewBody = UILabel()
    private let stack = UIStackView()
    private let weightSlider = UISlider()
    private let weightValue = UILabel()
    private let sizeSlider = UISlider()
    private let sizeValue = UILabel()
    private let italicSwitch = UISwitch()
    private let widthControl = UISegmentedControl()
    private var tweak: AyuGramFontTweak
    private let initial: AyuGramFontTweak
    var changed: (() -> Void)?

    init(theme: PresentationTheme, locale: String, family: String, title: String, selected: Bool) {
        self.theme = theme
        self.locale = locale
        self.family = family
        self.fontTitle = title
        self.selected = selected
        self.tweak = AyuGramPersonalization.shared.settings.tweak(for: family)
        self.initial = self.tweak
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private var resolvedFamily: String {
        return self.family == "custom" ? AyuGramPersonalization.shared.settings.customFontFamily : self.family
    }

    private var weightNames: [String] {
        return ["Ayu.FontWeightLightest", "Ayu.FontWeightLighter2", "Ayu.FontWeightLighter", "Ayu.FontWeightLight", "Ayu.FontWeightNormal", "Ayu.FontWeightBold", "Ayu.FontWeightBolder", "Ayu.FontWeightBolder2", "Ayu.FontWeightBoldest"].map { i18n($0, self.locale) }
    }

    private var weightRange: ClosedRange<Int> {
        if let bundled = AyuGramBundledFonts.font(id: self.family), !bundled.isVariable {
            return 0 ... 0
        }
        return -4 ... 4
    }

    override func viewDidLoad() {
        super.viewDidLoad()

        self.view.backgroundColor = self.theme.list.blocksBackgroundColor

        let header = UILabel()
        header.text = self.fontTitle
        header.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
        header.textColor = self.theme.list.itemPrimaryTextColor
        header.textAlignment = .center

        let reset = UIButton(type: .system)
        reset.setTitle(i18n("Ayu.FontTweakReset", self.locale), for: .normal)
        reset.tintColor = self.theme.list.itemDestructiveColor
        reset.addTarget(self, action: #selector(self.resetPressed), for: .touchUpInside)

        let done = UIButton(type: .system)
        done.setTitle(self.presentationDone, for: .normal)
        done.titleLabel?.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
        done.tintColor = self.theme.list.itemAccentColor
        done.addTarget(self, action: #selector(self.donePressed), for: .touchUpInside)

        let bar = UIView()
        for item in [reset, header, done] as [UIView] {
            item.translatesAutoresizingMaskIntoConstraints = false
            bar.addSubview(item)
        }
        NSLayoutConstraint.activate([
            reset.leadingAnchor.constraint(equalTo: bar.leadingAnchor),
            reset.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            done.trailingAnchor.constraint(equalTo: bar.trailingAnchor),
            done.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            header.centerXAnchor.constraint(equalTo: bar.centerXAnchor),
            header.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            header.leadingAnchor.constraint(greaterThanOrEqualTo: reset.trailingAnchor, constant: 8.0),
            header.trailingAnchor.constraint(lessThanOrEqualTo: done.leadingAnchor, constant: -8.0),
            bar.heightAnchor.constraint(equalToConstant: 44.0)
        ])

        self.previewCard.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        self.previewCard.layer.cornerRadius = 14.0
        self.previewCard.layer.cornerCurve = .continuous
        self.previewTitle.numberOfLines = 1
        self.previewTitle.adjustsFontSizeToFitWidth = true
        self.previewTitle.minimumScaleFactor = 0.6
        self.previewTitle.textColor = self.theme.list.itemPrimaryTextColor
        self.previewBody.numberOfLines = 3
        self.previewBody.textColor = self.theme.list.itemSecondaryTextColor
        for item in [self.previewTitle, self.previewBody] {
            item.translatesAutoresizingMaskIntoConstraints = false
            self.previewCard.addSubview(item)
        }
        NSLayoutConstraint.activate([
            self.previewTitle.topAnchor.constraint(equalTo: self.previewCard.topAnchor, constant: 14.0),
            self.previewTitle.leadingAnchor.constraint(equalTo: self.previewCard.leadingAnchor, constant: 16.0),
            self.previewTitle.trailingAnchor.constraint(equalTo: self.previewCard.trailingAnchor, constant: -16.0),
            self.previewBody.topAnchor.constraint(equalTo: self.previewTitle.bottomAnchor, constant: 6.0),
            self.previewBody.leadingAnchor.constraint(equalTo: self.previewCard.leadingAnchor, constant: 16.0),
            self.previewBody.trailingAnchor.constraint(equalTo: self.previewCard.trailingAnchor, constant: -16.0),
            self.previewBody.bottomAnchor.constraint(equalTo: self.previewCard.bottomAnchor, constant: -14.0),
            self.previewCard.heightAnchor.constraint(greaterThanOrEqualToConstant: 110.0)
        ])

        let range = self.weightRange
        self.weightSlider.minimumValue = Float(range.lowerBound)
        self.weightSlider.maximumValue = Float(range.upperBound)
        self.weightSlider.isEnabled = range.lowerBound != range.upperBound
        self.weightSlider.minimumTrackTintColor = self.theme.list.itemAccentColor
        self.weightSlider.addTarget(self, action: #selector(self.weightChanged), for: .valueChanged)

        self.sizeSlider.minimumValue = 80.0
        self.sizeSlider.maximumValue = 130.0
        self.sizeSlider.minimumTrackTintColor = self.theme.list.itemAccentColor
        self.sizeSlider.addTarget(self, action: #selector(self.sizeChanged), for: .valueChanged)

        self.italicSwitch.onTintColor = self.theme.list.itemSwitchColors.positiveColor
        self.italicSwitch.addTarget(self, action: #selector(self.italicChanged), for: .valueChanged)

        self.widthControl.insertSegment(withTitle: i18n("Ayu.FontWidthNarrow", self.locale), at: 0, animated: false)
        self.widthControl.insertSegment(withTitle: i18n("Ayu.FontWidthNormal", self.locale), at: 1, animated: false)
        self.widthControl.insertSegment(withTitle: i18n("Ayu.FontWidthWide", self.locale), at: 2, animated: false)
        self.widthControl.addTarget(self, action: #selector(self.widthChanged), for: .valueChanged)

        var rows: [UIView] = [bar, self.previewCard]
        rows.append(self.card([
            self.sliderRow(i18n("Ayu.FontWeight", self.locale), slider: self.weightSlider, value: self.weightValue),
            self.sliderRow(i18n("Ayu.FontSize", self.locale), slider: self.sizeSlider, value: self.sizeValue),
            self.switchRow(i18n("Ayu.FontItalic", self.locale), control: self.italicSwitch)
        ]))
        if self.family == "" {
            rows.append(self.card([self.segmentRow(i18n("Ayu.FontWidth", self.locale), control: self.widthControl)]))
        }
        let note = UILabel()
        note.numberOfLines = 0
        note.font = UIFont.systemFont(ofSize: 13.0)
        note.textColor = self.theme.list.freeTextColor
        var noteText = i18n("Ayu.FontTweakInfo", self.locale)
        if !self.weightSlider.isEnabled {
            noteText = i18n("Ayu.FontSingleWeight", self.locale) + "\n\n" + noteText
        }
        note.text = noteText
        rows.append(note)

        self.stack.axis = .vertical
        self.stack.spacing = 16.0
        for row in rows {
            self.stack.addArrangedSubview(row)
        }
        let scroll = UIScrollView()
        scroll.alwaysBounceVertical = true
        scroll.translatesAutoresizingMaskIntoConstraints = false
        self.stack.translatesAutoresizingMaskIntoConstraints = false
        self.view.addSubview(scroll)
        scroll.addSubview(self.stack)
        NSLayoutConstraint.activate([
            scroll.topAnchor.constraint(equalTo: self.view.topAnchor),
            scroll.leadingAnchor.constraint(equalTo: self.view.leadingAnchor),
            scroll.trailingAnchor.constraint(equalTo: self.view.trailingAnchor),
            scroll.bottomAnchor.constraint(equalTo: self.view.bottomAnchor),
            self.stack.topAnchor.constraint(equalTo: scroll.contentLayoutGuide.topAnchor, constant: 10.0),
            self.stack.leadingAnchor.constraint(equalTo: scroll.frameLayoutGuide.leadingAnchor, constant: 16.0),
            self.stack.trailingAnchor.constraint(equalTo: scroll.frameLayoutGuide.trailingAnchor, constant: -16.0),
            self.stack.bottomAnchor.constraint(equalTo: scroll.contentLayoutGuide.bottomAnchor, constant: -24.0)
        ])
        self.syncControls()
    }

    private var presentationDone: String {
        return i18n("Ayu.FontTweakDone", self.locale)
    }

    private func card(_ rows: [UIView]) -> UIView {
        let card = UIStackView(arrangedSubviews: rows)
        card.axis = .vertical
        card.spacing = 0.0
        card.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        card.layer.cornerRadius = 12.0
        card.layer.cornerCurve = .continuous
        card.clipsToBounds = true
        card.isLayoutMarginsRelativeArrangement = true
        card.layoutMargins = UIEdgeInsets(top: 4.0, left: 16.0, bottom: 4.0, right: 16.0)
        return card
    }

    private func titleLabel(_ text: String) -> UILabel {
        let label = UILabel()
        label.text = text
        label.font = UIFont.systemFont(ofSize: 17.0)
        label.textColor = self.theme.list.itemPrimaryTextColor
        return label
    }

    private func sliderRow(_ title: String, slider: UISlider, value: UILabel) -> UIView {
        value.font = UIFont.monospacedDigitSystemFont(ofSize: 15.0, weight: .regular)
        value.textColor = self.theme.list.itemSecondaryTextColor
        value.textAlignment = .right
        let top = UIStackView(arrangedSubviews: [self.titleLabel(title), value])
        top.axis = .horizontal
        let row = UIStackView(arrangedSubviews: [top, slider])
        row.axis = .vertical
        row.spacing = 6.0
        row.isLayoutMarginsRelativeArrangement = true
        row.layoutMargins = UIEdgeInsets(top: 10.0, left: 0.0, bottom: 10.0, right: 0.0)
        return row
    }

    private func switchRow(_ title: String, control: UISwitch) -> UIView {
        let row = UIStackView(arrangedSubviews: [self.titleLabel(title), control])
        row.axis = .horizontal
        row.alignment = .center
        row.isLayoutMarginsRelativeArrangement = true
        row.layoutMargins = UIEdgeInsets(top: 10.0, left: 0.0, bottom: 10.0, right: 0.0)
        return row
    }

    private func segmentRow(_ title: String, control: UISegmentedControl) -> UIView {
        let row = UIStackView(arrangedSubviews: [self.titleLabel(title), control])
        row.axis = .vertical
        row.spacing = 8.0
        row.isLayoutMarginsRelativeArrangement = true
        row.layoutMargins = UIEdgeInsets(top: 10.0, left: 0.0, bottom: 12.0, right: 0.0)
        return row
    }

    private func syncControls() {
        let range = self.weightRange
        self.tweak.weightShift = max(range.lowerBound, min(range.upperBound, self.tweak.weightShift))
        self.weightSlider.value = Float(self.tweak.weightShift)
        self.weightValue.text = self.weightNames[self.tweak.weightShift + 4]
        self.sizeSlider.value = Float(self.tweak.sizeScale * 100.0)
        self.sizeValue.text = "\(Int((self.tweak.sizeScale * 100.0).rounded()))%"
        self.italicSwitch.isOn = self.tweak.italic
        self.widthControl.selectedSegmentIndex = self.tweak.width + 1
        self.updatePreview()
    }

    private func updatePreview() {
        let family = self.resolvedFamily
        self.previewTitle.font = AyuGramFontOverride.make(family: family, size: 24.0, weight: .bold, tweak: self.tweak)
        self.previewTitle.text = "AyuGram 2027"
        self.previewBody.font = AyuGramFontOverride.make(family: family, size: 16.0, weight: .regular, tweak: self.tweak)
        self.previewBody.text = i18n("Ayu.FontSample", self.locale) + "\nThe quick brown fox jumps over the lazy dog"
    }

    private func store() {
        let family = self.family
        let tweak = self.tweak
        AyuGramPersonalization.shared.update { settings in
            if tweak.isDefault {
                settings.fontTweaks.removeValue(forKey: family)
            } else {
                settings.fontTweaks[family] = tweak
            }
        }
        self.updatePreview()
        self.changed?()
    }

    @objc private func weightChanged() {
        let step = Int(self.weightSlider.value.rounded())
        if step != self.tweak.weightShift {
            self.tweak.weightShift = step
            UISelectionFeedbackGenerator().selectionChanged()
            self.weightValue.text = self.weightNames[step + 4]
            self.store()
        }
    }

    @objc private func sizeChanged() {
        let percent = (Double(self.sizeSlider.value) / 5.0).rounded() * 5.0
        let scale = percent / 100.0
        if abs(scale - self.tweak.sizeScale) > 0.001 {
            self.tweak.sizeScale = scale
            UISelectionFeedbackGenerator().selectionChanged()
            self.sizeValue.text = "\(Int(percent))%"
            self.store()
        }
    }

    @objc private func italicChanged() {
        self.tweak.italic = self.italicSwitch.isOn
        self.store()
    }

    @objc private func widthChanged() {
        self.tweak.width = self.widthControl.selectedSegmentIndex - 1
        self.store()
    }

    @objc private func resetPressed() {
        self.tweak = AyuGramFontTweak()
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        self.store()
        self.syncControls()
    }

    @objc private func donePressed() {
        let needsRestart = self.selected && self.tweak != self.initial
        let presenter = self.presentingViewController
        let locale = self.locale
        self.dismiss(animated: true, completion: {
            if needsRestart {
                let alert = UIAlertController(title: nil, message: i18n("Ayu.FontRestart", locale), preferredStyle: .alert)
                alert.addAction(UIAlertAction(title: "OK", style: .default, handler: nil))
                presenter?.present(alert, animated: true)
            }
        })
    }
}

private final class AyuGramFontView: UIView, UITableViewDataSource, UITableViewDelegate, UIDocumentPickerDelegate {
    private let theme: PresentationTheme
    private let locale: String
    private let tableView = UITableView(frame: CGRect(), style: .insetGrouped)
    private var sections: [(String, [AyuGramFontOption])] = []
    var present: ((UIViewController) -> Void)?

    init(theme: PresentationTheme, locale: String) {
        self.theme = theme
        self.locale = locale
        super.init(frame: CGRect())

        self.tableView.backgroundColor = .clear
        self.tableView.dataSource = self
        self.tableView.delegate = self
        self.tableView.separatorColor = theme.list.itemBlocksSeparatorColor
        self.addSubview(self.tableView)
        self.rebuild()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func layoutSubviews() {
        super.layoutSubviews()

        self.tableView.frame = self.bounds
    }

    private func rebuild() {
        var custom: [AyuGramFontOption] = []
        let settings = AyuGramPersonalization.shared.settings
        if !settings.customFontFamily.isEmpty, let url = AyuGramPersonalization.shared.customFontURL {
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
            custom.append(AyuGramFontOption(id: "custom", title: settings.customFontFamily))
        }
        custom.append(AyuGramFontOption(id: "import", title: i18n("Ayu.FontImport", self.locale)))
        self.sections = [
            (i18n("Ayu.FontSystem", self.locale), [
                AyuGramFontOption(id: "", title: i18n("Ayu.FontDefault", self.locale)),
                AyuGramFontOption(id: "rounded", title: i18n("Ayu.FontRounded", self.locale)),
                AyuGramFontOption(id: "serif", title: i18n("Ayu.FontSerif", self.locale)),
                AyuGramFontOption(id: "mono", title: i18n("Ayu.FontMono", self.locale))
            ]),
            (i18n("Ayu.FontBundled", self.locale), AyuGramBundledFonts.all.map { AyuGramFontOption(id: $0.id, title: $0.title) } + [AyuGramFontOption(id: "licenses", title: i18n("Ayu.FontLicenses", self.locale))]),
            (i18n("Ayu.FontBuiltIn", self.locale), ["Avenir Next", "Futura", "Gill Sans", "Optima", "Georgia", "Baskerville", "Didot", "American Typewriter", "Menlo", "Chalkboard SE", "Noteworthy", "Marker Felt", "Copperplate", "Hoefler Text", "Palatino", "Rockwell", "Trebuchet MS", "Verdana", "Courier New", "Snell Roundhand"].filter { !UIFont.fontNames(forFamilyName: $0).isEmpty }.map { AyuGramFontOption(id: $0, title: $0) }),
            (i18n("Ayu.FontCustom", self.locale), custom)
        ]
        self.tableView.reloadData()
    }

    func numberOfSections(in tableView: UITableView) -> Int {
        return self.sections.count
    }

    func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? {
        return self.sections[section].0
    }

    func tableView(_ tableView: UITableView, titleForFooterInSection section: Int) -> String? {
        if section == 0 {
            return i18n("Ayu.FontTweakHint", self.locale)
        }
        if section == 1 {
            return AyuGramBundledFonts.licenseNotice
        }
        return section == self.sections.count - 1 ? i18n("Ayu.FontRestart", self.locale) : nil
    }

    func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int {
        return self.sections[section].1.count
    }

    private func checkImage(_ on: Bool) -> UIImage? {
        let configuration = UIImage.SymbolConfiguration(pointSize: 15.0, weight: .semibold)
        if on {
            return UIImage(systemName: "checkmark", withConfiguration: configuration)?.withTintColor(self.theme.list.itemAccentColor, renderingMode: .alwaysOriginal)
        }
        return UIImage(systemName: "checkmark", withConfiguration: configuration)?.withTintColor(.clear, renderingMode: .alwaysOriginal)
    }

    func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let option = self.sections[indexPath.section].1[indexPath.row]
        let cell = tableView.dequeueReusableCell(withIdentifier: "font") ?? UITableViewCell(style: .subtitle, reuseIdentifier: "font")
        cell.backgroundColor = self.theme.list.itemBlocksBackgroundColor
        cell.textLabel?.text = option.title
        cell.textLabel?.textColor = option.id == "import" || option.id == "licenses" ? self.theme.list.itemAccentColor : self.theme.list.itemPrimaryTextColor
        cell.detailTextLabel?.textColor = self.theme.list.itemSecondaryTextColor
        cell.tintColor = self.theme.list.itemAccentColor
        cell.accessoryType = .none
        cell.accessoryView = nil
        if option.id == "import" || option.id == "licenses" {
            cell.imageView?.image = nil
            cell.textLabel?.font = UIFont.systemFont(ofSize: 17.0)
            cell.detailTextLabel?.text = nil
        } else {
            let settings = AyuGramPersonalization.shared.settings
            let family = option.id == "custom" ? settings.customFontFamily : option.id
            let tweak = settings.tweak(for: option.id)
            cell.textLabel?.font = AyuGramFontOverride.make(family: family, size: 17.0, weight: .semibold, tweak: tweak)
            cell.detailTextLabel?.font = AyuGramFontOverride.make(family: family, size: 14.0, weight: .regular, tweak: tweak)
            var detail = i18n("Ayu.FontSample", self.locale)
            if !tweak.isDefault {
                detail = "⚙︎ " + detail
            }
            cell.detailTextLabel?.text = detail
            cell.imageView?.image = self.checkImage(settings.fontFamily == option.id)
            let button = UIButton(type: .system)
            button.setImage(UIImage(systemName: "slider.horizontal.3", withConfiguration: UIImage.SymbolConfiguration(pointSize: 17.0, weight: .regular)), for: .normal)
            button.tintColor = tweak.isDefault ? self.theme.list.itemSecondaryTextColor : self.theme.list.itemAccentColor
            button.frame = CGRect(x: 0.0, y: 0.0, width: 44.0, height: 44.0)
            button.tag = indexPath.section * 1000 + indexPath.row
            button.addTarget(self, action: #selector(self.tweakPressed(_:)), for: .touchUpInside)
            cell.accessoryView = button
        }
        return cell
    }

    @objc private func tweakPressed(_ sender: UIButton) {
        let section = sender.tag / 1000
        let row = sender.tag % 1000
        guard section < self.sections.count, row < self.sections[section].1.count else {
            return
        }
        let option = self.sections[section].1[row]
        let controller = AyuGramFontTweakController(theme: self.theme, locale: self.locale, family: option.id, title: option.title, selected: AyuGramPersonalization.shared.settings.fontFamily == option.id)
        controller.changed = { [weak self] in
            self?.tableView.reloadData()
        }
        if let sheet = controller.sheetPresentationController {
            sheet.detents = [.medium(), .large()]
            sheet.prefersGrabberVisible = true
        }
        self.present?(controller)
    }

    func tableView(_ tableView: UITableView, didSelectRowAt indexPath: IndexPath) {
        tableView.deselectRow(at: indexPath, animated: true)
        let option = self.sections[indexPath.section].1[indexPath.row]
        if option.id == "licenses" {
            let controller = UIViewController()
            controller.view.backgroundColor = self.theme.list.blocksBackgroundColor
            let text = UITextView()
            text.isEditable = false
            text.backgroundColor = .clear
            text.textColor = self.theme.list.itemPrimaryTextColor
            text.font = UIFont.monospacedSystemFont(ofSize: 12.0, weight: .regular)
            text.textContainerInset = UIEdgeInsets(top: 24.0, left: 16.0, bottom: 24.0, right: 16.0)
            text.text = AyuGramBundledFonts.licenseText
            text.frame = controller.view.bounds
            text.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            controller.view.addSubview(text)
            if let sheet = controller.sheetPresentationController {
                sheet.detents = [.large()]
                sheet.prefersGrabberVisible = true
            }
            self.present?(controller)
            return
        }
        if option.id == "import" {
            let picker = UIDocumentPickerViewController(forOpeningContentTypes: [UTType.font], asCopy: true)
            picker.delegate = self
            self.present?(picker)
            return
        }
        let previous = AyuGramPersonalization.shared.settings.fontFamily
        AyuGramPersonalization.shared.update { $0.fontFamily = option.id }
        UISelectionFeedbackGenerator().selectionChanged()
        tableView.reloadData()
        if previous != option.id {
            self.showRestart()
        }
    }

    private func showRestart() {
        let alert = UIAlertController(title: nil, message: i18n("Ayu.FontRestart", self.locale), preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default, handler: nil))
        self.present?(alert)
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        guard let source = urls.first, let directory = AyuGramPersonalization.fontsDirectory else {
            return
        }
        let accessing = source.startAccessingSecurityScopedResource()
        defer {
            if accessing {
                source.stopAccessingSecurityScopedResource()
            }
        }
        guard let descriptors = CTFontManagerCreateFontDescriptorsFromURL(source as CFURL) as? [CTFontDescriptor], let first = descriptors.first, let family = CTFontDescriptorCopyAttribute(first, kCTFontFamilyNameAttribute) as? String, !family.isEmpty else {
            let alert = UIAlertController(title: nil, message: i18n("Ayu.FontImportFailed", self.locale), preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "OK", style: .default, handler: nil))
            self.present?(alert)
            return
        }
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let name = "custom-" + String(UUID().uuidString.prefix(8)) + "." + (source.pathExtension.isEmpty ? "ttf" : source.pathExtension.lowercased())
        let target = directory.appendingPathComponent(name)
        do {
            try FileManager.default.copyItem(at: source, to: target)
        } catch {
            return
        }
        let old = AyuGramPersonalization.shared.customFontURL
        AyuGramPersonalization.shared.update { settings in
            settings.customFontFile = name
            settings.customFontFamily = family
            settings.fontFamily = "custom"
        }
        if let old, old != target {
            try? FileManager.default.removeItem(at: old)
        }
        CTFontManagerRegisterFontsForURL(target as CFURL, .process, nil)
        self.rebuild()
        self.showRestart()
    }
}

public func ayuGramFontController(context: AccountContext) -> ViewController {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let view = AyuGramFontView(theme: presentationData.theme, locale: locale)
    let controller = AyuGramHostController(context: context, title: i18n("Ayu.Font", locale), content: view)
    view.present = { [weak controller] next in
        controller?.present(next, animated: true)
    }
    return controller
}

private final class AyuGramAppBadgeView: UIView, UITextFieldDelegate, PHPickerViewControllerDelegate {
    private let theme: PresentationTheme
    private let locale: String
    private let scroll = UIScrollView()
    private let previewBack = UIView()
    private let preview = UIImageView()
    private let enabledLabel = UILabel()
    private let enabledSwitch = UISwitch()
    private let textField = UITextField()
    private let iconLabel = UILabel()
    private let iconSwitch = UISwitch()
    private let pickButton = UIButton(type: .system)
    private let removeButton = UIButton(type: .system)
    private let colorsTitle = UILabel()
    private var colorButtons: [UIButton] = []
    private let darkLabel = UILabel()
    private let darkSwitch = UISwitch()
    private let hint = UILabel()
    private let palettes: [(String, String)] = [("30264A", "30264A")] + ayuGramBadgePalettes
    var present: ((UIViewController) -> Void)?

    init(theme: PresentationTheme, locale: String) {
        self.theme = theme
        self.locale = locale
        super.init(frame: CGRect())

        self.scroll.alwaysBounceVertical = true
        self.scroll.keyboardDismissMode = .interactive
        self.addSubview(self.scroll)
        self.previewBack.backgroundColor = .black
        self.previewBack.layer.cornerRadius = 22.0
        self.previewBack.layer.cornerCurve = .continuous
        self.scroll.addSubview(self.previewBack)
        self.preview.contentMode = .center
        self.previewBack.addSubview(self.preview)

        for (label, key) in [(self.enabledLabel, "Ayu.AppBadgeCustom"), (self.iconLabel, "Ayu.AppBadgeIcon"), (self.darkLabel, "Ayu.AppBadgeDarkText")] {
            label.text = i18n(key, locale)
            label.textColor = theme.list.itemPrimaryTextColor
            self.scroll.addSubview(label)
        }
        for control in [self.enabledSwitch, self.iconSwitch, self.darkSwitch] {
            control.onTintColor = theme.list.itemAccentColor
            control.addTarget(self, action: #selector(self.switchChanged(_:)), for: .valueChanged)
            self.scroll.addSubview(control)
        }
        self.textField.placeholder = i18n("Ayu.AppBadgeText", locale)
        self.textField.backgroundColor = theme.list.itemBlocksBackgroundColor
        self.textField.textColor = theme.list.itemPrimaryTextColor
        self.textField.layer.cornerRadius = 12.0
        self.textField.layer.cornerCurve = .continuous
        self.textField.leftView = UIView(frame: CGRect(x: 0.0, y: 0.0, width: 14.0, height: 1.0))
        self.textField.leftViewMode = .always
        self.textField.returnKeyType = .done
        self.textField.autocorrectionType = .no
        self.textField.delegate = self
        self.textField.keyboardAppearance = theme.overallDarkAppearance ? .dark : .light
        self.textField.addTarget(self, action: #selector(self.textChanged), for: .editingChanged)
        self.scroll.addSubview(self.textField)

        for (button, key) in [(self.pickButton, "Ayu.AppBadgePick"), (self.removeButton, "Ayu.AppBadgeRemove")] {
            button.setTitle(i18n(key, locale), for: .normal)
            button.titleLabel?.font = UIFont.systemFont(ofSize: 16.0, weight: .medium)
            button.backgroundColor = theme.list.itemBlocksBackgroundColor
            button.layer.cornerRadius = 12.0
            button.layer.cornerCurve = .continuous
            self.scroll.addSubview(button)
        }
        self.pickButton.tintColor = theme.list.itemAccentColor
        self.removeButton.tintColor = theme.list.itemDestructiveColor
        self.pickButton.addTarget(self, action: #selector(self.pickPressed), for: .touchUpInside)
        self.removeButton.addTarget(self, action: #selector(self.removePressed), for: .touchUpInside)

        self.colorsTitle.font = UIFont.systemFont(ofSize: 13.0, weight: .semibold)
        self.colorsTitle.textColor = theme.list.sectionHeaderTextColor
        self.colorsTitle.text = i18n("Ayu.BadgeColor", locale).uppercased()
        self.scroll.addSubview(self.colorsTitle)
        for (index, palette) in self.palettes.enumerated() {
            let button = UIButton(type: .custom)
            button.tag = index
            var badge = AyuGramCustomBadge()
            badge.shape = 1
            badge.symbol = ""
            badge.top = palette.0
            badge.bottom = palette.1
            button.setImage(ayuGramCustomBadgeImage(badge, size: 36.0), for: .normal)
            button.layer.cornerRadius = 20.0
            button.layer.borderWidth = 2.0
            button.addTarget(self, action: #selector(self.colorPressed(_:)), for: .touchUpInside)
            self.colorButtons.append(button)
            self.scroll.addSubview(button)
        }
        self.hint.text = i18n("Ayu.AppBadgeHint", locale)
        self.hint.font = UIFont.systemFont(ofSize: 13.0)
        self.hint.textColor = theme.list.freeTextColor
        self.hint.numberOfLines = 0
        self.scroll.addSubview(self.hint)

        self.textField.text = AyuGramPersonalization.shared.settings.appBadgeText
        self.refresh()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func change(_ f: (inout AyuGramPersonalizationSettings) -> Void) {
        AyuGramPersonalization.shared.update(f)
        self.refresh()
    }

    private func refresh() {
        let settings = AyuGramPersonalization.shared.settings
        var shown = settings
        shown.appBadgeEnabled = true
        self.preview.image = ayuGramCustomAppBadgeImage(shown, scale: 3.0)
        self.enabledSwitch.isOn = settings.appBadgeEnabled
        self.iconSwitch.isOn = settings.appBadgeShowsIcon
        self.darkSwitch.isOn = settings.appBadgeDarkText
        self.removeButton.isEnabled = !settings.appBadgeImageFile.isEmpty
        self.removeButton.alpha = settings.appBadgeImageFile.isEmpty ? 0.4 : 1.0
        for (index, button) in self.colorButtons.enumerated() {
            let palette = self.palettes[index]
            button.layer.borderColor = (palette.0 == settings.appBadgeTop && palette.1 == settings.appBadgeBottom) ? self.theme.list.itemAccentColor.cgColor : UIColor.clear.cgColor
        }
    }

    override func layoutSubviews() {
        super.layoutSubviews()

        let width = self.bounds.width
        let side: CGFloat = 16.0
        let inner = width - side * 2.0
        self.scroll.frame = self.bounds
        var y: CGFloat = 16.0
        self.previewBack.frame = CGRect(x: side, y: y, width: inner, height: 90.0)
        self.preview.frame = self.previewBack.bounds
        y += 90.0 + 16.0
        func row(_ label: UILabel, _ control: UISwitch) {
            let size = control.sizeThatFits(.zero)
            control.frame = CGRect(x: width - side - size.width, y: y, width: size.width, height: size.height)
            label.frame = CGRect(x: side, y: y, width: inner - size.width - 8.0, height: size.height)
            y += size.height + 14.0
        }
        row(self.enabledLabel, self.enabledSwitch)
        self.textField.frame = CGRect(x: side, y: y, width: inner, height: 44.0)
        y += 44.0 + 14.0
        row(self.iconLabel, self.iconSwitch)
        let half = floor((inner - 10.0) / 2.0)
        self.pickButton.frame = CGRect(x: side, y: y, width: half, height: 44.0)
        self.removeButton.frame = CGRect(x: side + half + 10.0, y: y, width: half, height: 44.0)
        y += 44.0 + 22.0
        self.colorsTitle.frame = CGRect(x: side + 4.0, y: y, width: inner, height: 16.0)
        y += 24.0
        let columns = 6
        let cell: CGFloat = 40.0
        let spacing = floor((inner - cell * CGFloat(columns)) / CGFloat(columns - 1))
        for (index, button) in self.colorButtons.enumerated() {
            button.frame = CGRect(x: side + CGFloat(index % columns) * (cell + spacing), y: y + CGFloat(index / columns) * (cell + 10.0), width: cell, height: cell)
        }
        y += CGFloat((self.colorButtons.count + columns - 1) / columns) * (cell + 10.0) + 8.0
        row(self.darkLabel, self.darkSwitch)
        let hintHeight = ceil(self.hint.sizeThatFits(CGSize(width: inner - 8.0, height: .greatestFiniteMagnitude)).height)
        self.hint.frame = CGRect(x: side + 4.0, y: y, width: inner - 8.0, height: hintHeight)
        y += hintHeight + 30.0
        self.scroll.contentSize = CGSize(width: width, height: y)
    }

    @objc private func switchChanged(_ sender: UISwitch) {
        let value = sender.isOn
        if sender === self.enabledSwitch {
            self.change { $0.appBadgeEnabled = value }
        } else if sender === self.iconSwitch {
            self.change { settings in
                settings.appBadgeShowsIcon = value
                settings.appBadgeEnabled = true
            }
        } else {
            self.change { settings in
                settings.appBadgeDarkText = value
                settings.appBadgeEnabled = true
            }
        }
    }

    @objc private func textChanged() {
        let text = String((self.textField.text ?? "").prefix(18))
        self.change { settings in
            settings.appBadgeText = text
            settings.appBadgeEnabled = true
        }
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        textField.resignFirstResponder()
        return false
    }

    @objc private func colorPressed(_ sender: UIButton) {
        let palette = self.palettes[sender.tag]
        UISelectionFeedbackGenerator().selectionChanged()
        self.change { settings in
            settings.appBadgeTop = palette.0
            settings.appBadgeBottom = palette.1
            settings.appBadgeEnabled = true
        }
    }

    @objc private func pickPressed() {
        var configuration = PHPickerConfiguration()
        configuration.filter = .images
        configuration.selectionLimit = 1
        let picker = PHPickerViewController(configuration: configuration)
        picker.delegate = self
        self.present?(picker)
    }

    @objc private func removePressed() {
        let old = AyuGramPersonalization.shared.appBadgeImageURL
        self.change { $0.appBadgeImageFile = "" }
        if let old {
            try? FileManager.default.removeItem(at: old)
        }
    }

    func picker(_ picker: PHPickerViewController, didFinishPicking results: [PHPickerResult]) {
        picker.dismiss(animated: true)
        guard let provider = results.first?.itemProvider, provider.canLoadObject(ofClass: UIImage.self) else {
            return
        }
        let _ = provider.loadObject(ofClass: UIImage.self, completionHandler: { [weak self] object, _ in
            guard let image = object as? UIImage, let directory = AyuGramPersonalization.fontsDirectory else {
                return
            }
            let side: CGFloat = 96.0
            let scale = side / max(1.0, min(image.size.width, image.size.height))
            let size = CGSize(width: image.size.width * scale, height: image.size.height * scale)
            let format = UIGraphicsImageRendererFormat()
            format.scale = 1.0
            let resized = UIGraphicsImageRenderer(size: CGSize(width: side, height: side), format: format).image { _ in
                image.draw(in: CGRect(x: (side - size.width) / 2.0, y: (side - size.height) / 2.0, width: size.width, height: size.height))
            }
            guard let data = resized.pngData() else {
                return
            }
            try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            let name = "appbadge-" + String(UUID().uuidString.prefix(8)) + ".png"
            guard (try? data.write(to: directory.appendingPathComponent(name), options: .atomic)) != nil else {
                return
            }
            DispatchQueue.main.async {
                guard let self else {
                    return
                }
                let old = AyuGramPersonalization.shared.appBadgeImageURL
                self.change { settings in
                    settings.appBadgeImageFile = name
                    settings.appBadgeShowsIcon = true
                    settings.appBadgeEnabled = true
                }
                if let old {
                    try? FileManager.default.removeItem(at: old)
                }
            }
        })
    }
}

public func ayuGramAppBadgeEditorController(context: AccountContext) -> ViewController {
    let presentationData = context.sharedContext.currentPresentationData.with { $0 }
    let locale = presentationData.strings.baseLanguageCode
    let view = AyuGramAppBadgeView(theme: presentationData.theme, locale: locale)
    let controller = AyuGramHostController(context: context, title: i18n("Ayu.AppBadge", locale), content: view)
    view.present = { [weak controller] next in
        controller?.present(next, animated: true)
    }
    return controller
}
