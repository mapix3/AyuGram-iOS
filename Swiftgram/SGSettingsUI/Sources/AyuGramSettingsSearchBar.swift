import Foundation
import UIKit
import AsyncDisplayKit
import Display
import SwiftSignalKit
import AccountContext
import TelegramPresentationData
import ItemListUI
import SearchBarNode
import SearchUI
import GlassBackgroundComponent
import ComponentFlow
import ComponentDisplayAdapters
import AppBundle
import SGStrings

final class AyuSettingsSearchCoordinator {
    static var initialScrollToItem: ListViewScrollToItem {
        return ListViewScrollToItem(index: 0, position: .top(-navigationBarSearchContentHeight), animated: false, curve: .Default(duration: nil), directionHint: .Up)
    }

    private weak var controller: ItemListController?
    private let context: AccountContext
    private let query: ValuePromise<String>
    private let prepare: () -> Void
    private let placeholderNode: NavigationBarSearchContentNode
    private var inputNode: AyuSettingsSearchNavigationContentNode?
    private var isActive = false

    private init(controller: ItemListController, context: AccountContext, query: ValuePromise<String>, prepare: @escaping () -> Void) {
        self.controller = controller
        self.context = context
        self.query = query
        self.prepare = prepare
        let data = context.sharedContext.currentPresentationData.with { $0 }
        self.placeholderNode = NavigationBarSearchContentNode(theme: data.theme, placeholder: AyuSettingsSearchCoordinator.placeholder(data), inline: true, activate: {})
        self.placeholderNode.updateExpansionProgress(0.0)
        self.placeholderNode.placeholderNode.activate = { [weak self] in
            self?.activate()
        }
    }

    private static func placeholder(_ data: PresentationData) -> String {
        return i18n("Ayu.Search.Placeholder", data.strings.baseLanguageCode)
    }

    static func attach(to controller: ItemListController, context: AccountContext, query: ValuePromise<String>, prepare: @escaping () -> Void) {
        let coordinator = AyuSettingsSearchCoordinator(controller: controller, context: context, query: query, prepare: prepare)
        controller.navigationBar?.setContentNode(coordinator.placeholderNode, animated: false)
        controller.keepMinimalScrollHeightWithTopInset = navigationBarSearchContentHeight
        controller.contentOffsetChanged = { offset, _ in
            coordinator.contentOffsetChanged(offset)
        }
        controller.contentScrollingEnded = { listView in
            return coordinator.scrollingEnded(listView)
        }
        controller.beganInteractiveDragging = { [weak controller] in
            if coordinator.isActive {
                controller?.view.endEditing(true)
            }
        }
    }

    private func contentOffsetChanged(_ offset: ListViewVisibleContentOffset) {
        if !self.isActive {
            self.placeholderNode.updateListVisibleContentOffset(offset)
        }
    }

    private func scrollingEnded(_ listView: ListView) -> Bool {
        if self.isActive {
            return false
        }
        return fixNavigationSearchableListNodeScrolling(listView, searchNode: self.placeholderNode)
    }

    private func activate() {
        guard let controller = self.controller, !self.isActive else {
            return
        }
        self.isActive = true
        controller.keepMinimalScrollHeightWithTopInset = nil
        self.prepare()
        let data = self.context.sharedContext.currentPresentationData.with { $0 }
        let inputNode: AyuSettingsSearchNavigationContentNode
        if let current = self.inputNode {
            inputNode = current
            inputNode.update(theme: data.theme, placeholder: AyuSettingsSearchCoordinator.placeholder(data))
        } else {
            inputNode = AyuSettingsSearchNavigationContentNode(theme: data.theme, strings: data.strings, placeholder: AyuSettingsSearchCoordinator.placeholder(data), queryUpdated: { [weak self] value in
                self?.query.set(value)
            }, cancel: { [weak self] in
                self?.deactivate()
            })
            self.inputNode = inputNode
        }
        inputNode.clear()
        self.query.set("")
        controller.navigationBar?.setContentNode(inputNode, animated: true)
        inputNode.activate()
    }

    private func deactivate() {
        guard let controller = self.controller, self.isActive else {
            return
        }
        self.isActive = false
        controller.keepMinimalScrollHeightWithTopInset = navigationBarSearchContentHeight
        self.inputNode?.deactivate()
        self.inputNode?.clear()
        self.query.set("")
        let data = self.context.sharedContext.currentPresentationData.with { $0 }
        self.placeholderNode.updateThemeAndPlaceholder(theme: data.theme, placeholder: AyuSettingsSearchCoordinator.placeholder(data))
        self.placeholderNode.updateExpansionProgress(1.0)
        controller.navigationBar?.setContentNode(self.placeholderNode, animated: true)
    }
}

final class AyuSettingsSearchNavigationContentNode: NavigationBarContentNode {
    private struct Params: Equatable {
        let size: CGSize
        let leftInset: CGFloat
        let rightInset: CGFloat
    }

    private var theme: PresentationTheme
    private var placeholder: String
    private let cancel: () -> Void
    private let queryUpdated: (String) -> Void

    private let backgroundContainer: GlassBackgroundContainerView
    private let backgroundView: GlassBackgroundView
    private let iconView: UIImageView
    private let searchBar: SearchBarNode
    private let close: (background: GlassBackgroundView, icon: UIImageView)

    private var params: Params?

    init(theme: PresentationTheme, strings: PresentationStrings, placeholder: String, queryUpdated: @escaping (String) -> Void, cancel: @escaping () -> Void) {
        self.theme = theme
        self.placeholder = placeholder
        self.cancel = cancel
        self.queryUpdated = queryUpdated

        self.backgroundContainer = GlassBackgroundContainerView()
        self.backgroundView = GlassBackgroundView()
        self.backgroundContainer.contentView.addSubview(self.backgroundView)
        self.iconView = UIImageView()
        self.backgroundView.contentView.addSubview(self.iconView)

        self.close = (GlassBackgroundView(), UIImageView())
        self.close.background.contentView.addSubview(self.close.icon)

        self.searchBar = SearchBarNode(
            theme: SearchBarNodeTheme(
                background: .clear,
                separator: .clear,
                inputFill: .clear,
                primaryText: theme.chat.inputPanel.panelControlColor,
                placeholder: theme.chat.inputPanel.inputPlaceholderColor,
                inputIcon: theme.chat.inputPanel.inputControlColor,
                inputClear: theme.chat.inputPanel.panelControlColor,
                accent: theme.chat.inputPanel.panelControlAccentColor,
                keyboard: theme.rootController.keyboardColor
            ),
            presentationTheme: theme,
            strings: strings,
            fieldStyle: .inlineNavigation,
            forceSeparator: false,
            displayBackground: false,
            cancelText: nil
        )

        super.init()

        self.view.addSubview(self.backgroundContainer)
        self.backgroundView.contentView.addSubview(self.searchBar.view)

        self.backgroundContainer.contentView.addSubview(self.close.background)
        self.close.background.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.onCloseTapGesture(_:))))

        self.searchBar.cancel = { [weak self] in
            self?.searchBar.deactivate(clear: false)
            self?.cancel()
        }

        self.searchBar.textUpdated = { [weak self] query, _ in
            self?.queryUpdated(query)
        }

        self.updatePlaceholder()
    }

    @objc private func onCloseTapGesture(_ recognizer: UITapGestureRecognizer) {
        if case .ended = recognizer.state {
            self.searchBar.cancel?()
        }
    }

    func update(theme: PresentationTheme, placeholder: String) {
        self.theme = theme
        self.placeholder = placeholder
        if let params = self.params {
            let _ = self.updateLayout(size: params.size, leftInset: params.leftInset, rightInset: params.rightInset, transition: .immediate)
        }
        self.updatePlaceholder()
    }

    private func updatePlaceholder() {
        self.searchBar.placeholderString = NSAttributedString(string: self.placeholder, font: Font.regular(17.0), textColor: self.theme.rootController.navigationSearchBar.inputPlaceholderTextColor)
    }

    func clear() {
        self.searchBar.text = ""
    }

    override var nominalHeight: CGFloat {
        return 60.0
    }

    override func updateLayout(size: CGSize, leftInset: CGFloat, rightInset: CGFloat, transition: ContainedViewLayoutTransition) -> CGSize {
        self.params = Params(size: size, leftInset: leftInset, rightInset: rightInset)

        let transition = ComponentTransition(transition)

        let backgroundFrame = CGRect(origin: CGPoint(x: leftInset + 16.0, y: 6.0), size: CGSize(width: size.width - 16.0 * 2.0 - leftInset - rightInset - 44.0 - 8.0, height: 44.0))
        let closeFrame = CGRect(origin: CGPoint(x: size.width - 16.0 - rightInset - 44.0, y: backgroundFrame.minY), size: CGSize(width: 44.0, height: 44.0))

        transition.setFrame(view: self.backgroundContainer, frame: CGRect(origin: CGPoint(), size: size))
        self.backgroundContainer.update(size: size, isDark: self.theme.overallDarkAppearance, transition: transition)

        transition.setFrame(view: self.backgroundView, frame: backgroundFrame)
        self.backgroundView.update(size: backgroundFrame.size, cornerRadius: backgroundFrame.height * 0.5, isDark: self.theme.overallDarkAppearance, tintColor: .init(kind: .panel), isInteractive: true, transition: transition)

        if self.iconView.image == nil {
            self.iconView.image = UIImage(bundleImageName: "Navigation/Search")?.withRenderingMode(.alwaysTemplate)
        }
        transition.setTintColor(view: self.iconView, color: self.theme.rootController.navigationSearchBar.inputIconColor)

        if let image = self.iconView.image {
            let imageSize = CGSize(width: image.size.width * 0.8, height: image.size.height * 0.8)
            let iconFrame = CGRect(origin: CGPoint(x: 12.0, y: floor((backgroundFrame.height - imageSize.height) * 0.5)), size: imageSize)
            transition.setPosition(view: self.iconView, position: iconFrame.center)
            transition.setBounds(view: self.iconView, bounds: CGRect(origin: CGPoint(), size: iconFrame.size))
        }

        let searchBarFrame = CGRect(origin: CGPoint(x: 36.0, y: 0.0), size: CGSize(width: backgroundFrame.width - 36.0 - 4.0, height: 44.0))
        transition.setFrame(view: self.searchBar.view, frame: searchBarFrame)
        self.searchBar.updateLayout(boundingSize: searchBarFrame.size, leftInset: 0.0, rightInset: 0.0, transition: transition.containedViewLayoutTransition)

        if self.close.icon.image == nil {
            self.close.icon.image = generateImage(CGSize(width: 40.0, height: 40.0), contextGenerator: { size, context in
                context.clear(CGRect(origin: CGPoint(), size: size))
                context.setLineWidth(2.0)
                context.setLineCap(.round)
                context.setStrokeColor(UIColor.white.cgColor)
                context.beginPath()
                context.move(to: CGPoint(x: 12.0, y: 12.0))
                context.addLine(to: CGPoint(x: size.width - 12.0, y: size.height - 12.0))
                context.move(to: CGPoint(x: size.width - 12.0, y: 12.0))
                context.addLine(to: CGPoint(x: 12.0, y: size.height - 12.0))
                context.strokePath()
            })?.withRenderingMode(.alwaysTemplate)
        }

        if let image = self.close.icon.image {
            self.close.icon.frame = image.size.centered(in: CGRect(origin: CGPoint(), size: closeFrame.size))
        }
        self.close.icon.tintColor = self.theme.chat.inputPanel.panelControlColor

        transition.setFrame(view: self.close.background, frame: closeFrame)
        self.close.background.update(size: closeFrame.size, cornerRadius: closeFrame.height * 0.5, isDark: self.theme.overallDarkAppearance, tintColor: .init(kind: .panel), isInteractive: true, transition: transition)

        return size
    }

    func activate() {
        self.searchBar.activate()
    }

    func deactivate() {
        self.searchBar.deactivate(clear: false)
    }
}
