import Foundation
import UIKit
import Display
import TelegramPresentationData
import AppBundle
import SGSimpleSettings
import SGStrings

private final class AyuArrowIconPickerController: UIViewController {
    private let presentationData: PresentationData
    private let current: String?
    private let select: (String) -> Void
    private let names: [String]

    init(presentationData: PresentationData, current: String?, select: @escaping (String) -> Void) {
        self.presentationData = presentationData
        self.current = current
        self.select = select
        self.names = [AyuGramIconSettings.arrowColorBase] + AyuGramIconSettings.arrowColors
        super.init(nibName: nil, bundle: nil)
        self.modalPresentationStyle = .pageSheet
        if let sheet = self.sheetPresentationController {
            sheet.detents = [.medium(), .large()]
            sheet.prefersGrabberVisible = true
            sheet.preferredCornerRadius = 24.0
        }
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        let theme = self.presentationData.theme
        let locale = self.presentationData.strings.baseLanguageCode
        self.view.backgroundColor = theme.list.blocksBackgroundColor

        let title = UILabel()
        title.text = i18n("Ayu.ArrowIcon.Title", locale)
        title.font = UIFont.systemFont(ofSize: 17.0, weight: .semibold)
        title.textColor = theme.list.itemPrimaryTextColor
        title.textAlignment = .center

        let subtitle = UILabel()
        subtitle.text = i18n("Ayu.ArrowIcon.Subtitle", locale)
        subtitle.font = UIFont.systemFont(ofSize: 13.0)
        subtitle.textColor = theme.list.freeTextColor
        subtitle.textAlignment = .center
        subtitle.numberOfLines = 0

        let grid = UIStackView()
        grid.axis = .vertical
        grid.spacing = 14.0
        let perRow = 5
        var index = 0
        while index < self.names.count {
            let row = UIStackView()
            row.axis = .horizontal
            row.distribution = .fillEqually
            row.alignment = .top
            row.spacing = 6.0
            for column in 0 ..< perRow {
                let position = index + column
                if position < self.names.count {
                    row.addArrangedSubview(self.tile(name: self.names[position], theme: theme))
                } else {
                    row.addArrangedSubview(UIView())
                }
            }
            grid.addArrangedSubview(row)
            index += perRow
        }

        let stack = UIStackView(arrangedSubviews: [title, subtitle, grid])
        stack.axis = .vertical
        stack.spacing = 8.0
        stack.setCustomSpacing(20.0, after: subtitle)
        stack.translatesAutoresizingMaskIntoConstraints = false

        let scroll = UIScrollView()
        scroll.translatesAutoresizingMaskIntoConstraints = false
        scroll.alwaysBounceVertical = true
        scroll.addSubview(stack)
        self.view.addSubview(scroll)
        NSLayoutConstraint.activate([
            scroll.leadingAnchor.constraint(equalTo: self.view.leadingAnchor),
            scroll.trailingAnchor.constraint(equalTo: self.view.trailingAnchor),
            scroll.topAnchor.constraint(equalTo: self.view.topAnchor),
            scroll.bottomAnchor.constraint(equalTo: self.view.bottomAnchor),
            stack.leadingAnchor.constraint(equalTo: scroll.contentLayoutGuide.leadingAnchor, constant: 16.0),
            stack.trailingAnchor.constraint(equalTo: scroll.contentLayoutGuide.trailingAnchor, constant: -16.0),
            stack.topAnchor.constraint(equalTo: scroll.contentLayoutGuide.topAnchor, constant: 26.0),
            stack.bottomAnchor.constraint(equalTo: scroll.contentLayoutGuide.bottomAnchor, constant: -24.0),
            stack.widthAnchor.constraint(equalTo: scroll.frameLayoutGuide.widthAnchor, constant: -32.0)
        ])
    }

    private func tile(name: String, theme: PresentationTheme) -> UIView {
        let selected = name == self.current
        let button = UIButton(type: .custom)
        button.accessibilityLabel = AyuGramIconSettings.title(for: name) ?? name
        if selected {
            button.accessibilityTraits.insert(.selected)
        }
        button.addAction(UIAction { [weak self] _ in
            guard let self else {
                return
            }
            UISelectionFeedbackGenerator().selectionChanged()
            self.select(name)
            self.dismiss(animated: true, completion: nil)
        }, for: .touchUpInside)

        let ring = UIView()
        ring.isUserInteractionEnabled = false
        ring.translatesAutoresizingMaskIntoConstraints = false
        ring.layer.cornerRadius = 17.0
        ring.layer.cornerCurve = .continuous
        ring.layer.borderWidth = selected ? 2.5 : 0.0
        ring.layer.borderColor = theme.list.itemAccentColor.cgColor

        let image = UIImageView(image: UIImage(named: name, in: getAppBundle(), compatibleWith: nil))
        image.isUserInteractionEnabled = false
        image.translatesAutoresizingMaskIntoConstraints = false
        image.contentMode = .scaleAspectFill
        image.clipsToBounds = true
        image.layer.cornerRadius = 13.0
        image.layer.cornerCurve = .continuous

        let label = UILabel()
        label.isUserInteractionEnabled = false
        label.translatesAutoresizingMaskIntoConstraints = false
        label.text = AyuGramIconSettings.title(for: name) ?? name
        label.font = selected ? UIFont.systemFont(ofSize: 12.0, weight: .semibold) : UIFont.systemFont(ofSize: 12.0)
        label.textColor = selected ? theme.list.itemAccentColor : theme.list.itemPrimaryTextColor
        label.textAlignment = .center
        label.adjustsFontSizeToFitWidth = true
        label.minimumScaleFactor = 0.8

        button.addSubview(ring)
        button.addSubview(image)
        button.addSubview(label)
        NSLayoutConstraint.activate([
            ring.widthAnchor.constraint(equalToConstant: 64.0),
            ring.heightAnchor.constraint(equalToConstant: 64.0),
            ring.centerXAnchor.constraint(equalTo: button.centerXAnchor),
            ring.topAnchor.constraint(equalTo: button.topAnchor),
            image.widthAnchor.constraint(equalToConstant: 56.0),
            image.heightAnchor.constraint(equalToConstant: 56.0),
            image.centerXAnchor.constraint(equalTo: ring.centerXAnchor),
            image.centerYAnchor.constraint(equalTo: ring.centerYAnchor),
            label.topAnchor.constraint(equalTo: ring.bottomAnchor, constant: 5.0),
            label.leadingAnchor.constraint(equalTo: button.leadingAnchor),
            label.trailingAnchor.constraint(equalTo: button.trailingAnchor),
            label.bottomAnchor.constraint(equalTo: button.bottomAnchor)
        ])
        return button
    }
}

public func ayuGramArrowColorPicker(presentationData: PresentationData, current: String?, select: @escaping (String) -> Void) -> UIViewController {
    return AyuArrowIconPickerController(presentationData: presentationData, current: current, select: select)
}
