import Foundation
import UIKit
import AsyncDisplayKit
import ComponentFlow
import AccountContext
import ChatInterfaceState
import ChatPresentationInterfaceState
import SGSimpleSettings

extension ChatControllerImpl: AyuGramPluginChat {
    public var ayuPluginInput: String {
        return self.presentationInterfaceState.interfaceState.effectiveInputState.inputText.string
    }

    public func ayuPluginSetInput(_ text: String) {
        self.updateChatPresentationInterfaceState(interactive: true, { state in
            return state.updatedInterfaceState({ $0.withUpdatedEffectiveInputState(ChatTextInputState(inputText: NSAttributedString(string: text))) })
        })
    }

    public func ayuPluginFocusInput(_ isFocused: Bool) {
        if isFocused {
            self.activateInput(type: .text)
        } else {
            self.chatDisplayNode.dismissInput()
        }
    }

    public var ayuPluginPanelTop: CGFloat? {
        return self.isNodeLoaded ? self.chatDisplayNode.ayuPluginPanelTop : nil
    }

    public var ayuPluginHeaderBottom: CGFloat {
        return self.isNodeLoaded ? self.chatDisplayNode.ayuPluginHeaderBottom : 0.0
    }
}

extension ChatControllerNode {
    var ayuPluginPanelTop: CGFloat? {
        let panels: [ASDisplayNode?] = [self.inputPanelNode, self.secondaryInputPanelNode, self.accessoryPanelNode]
        return panels.compactMap { panel -> CGFloat? in
            guard let panel, panel.isNodeLoaded, panel.view.superview != nil, !panel.isHidden, panel.bounds.height > 0.0 else {
                return nil
            }
            return panel.view.convert(CGPoint(), to: self.view).y
        }.min()
    }

    var ayuPluginHeaderBottom: CGFloat {
        guard let panels = self.headerPanelsView?.view, panels.superview != nil, panels.bounds.height > 0.0 else {
            return 0.0
        }
        return panels.convert(panels.bounds, to: self.view).maxY
    }
}
