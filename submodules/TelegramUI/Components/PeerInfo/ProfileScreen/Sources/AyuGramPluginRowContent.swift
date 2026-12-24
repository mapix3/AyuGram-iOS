import Foundation
import UIKit
import Display
import ComponentFlow
import SGSettingsUI

final class AyuGramPluginRowContent: ProfileInfoRowCustomContent {
    fileprivate(set) var part: AyuGramPluginRowPart {
        didSet {
            if oldValue !== self.part, oldValue.view.superview === self.view {
                oldValue.view.removeFromSuperview()
            }
        }
    }

    init(_ part: AyuGramPluginRowPart) {
        self.part = part
    }

    override var takesTouches: Bool {
        return true
    }

    override var holdsControls: Bool {
        return true
    }

    override func measure(width: CGFloat, transition: ComponentTransition) -> CGFloat {
        let height = self.part.height(width)
        if self.part.view.superview !== self.view {
            self.view.addSubview(self.part.view)
        }
        self.part.place(CGRect(x: 0.0, y: 0.0, width: width, height: height))
        return height
    }
}

final class AyuGramPluginRowCards {
    private static let customTitles: Set<String> = ["businessHours", "location"]

    private var contents: [String: AyuGramPluginRowContent] = [:]

    private func content(_ part: AyuGramPluginRowPart, _ contents: inout [String: AyuGramPluginRowContent]) -> AyuGramPluginRowContent {
        let content = self.contents[part.id] ?? AyuGramPluginRowContent(part)
        content.part = part
        contents[part.id] = content
        return content
    }

    private static func native(_ row: ProfileInfoCardView.Row) -> AyuGramPluginNativeRow {
        if row.isAction {
            return AyuGramPluginNativeRow(row.id, row.value.string)
        }
        if !row.label.isEmpty {
            return AyuGramPluginNativeRow(row.id, row.label)
        }
        if row.custom is ProfileDisclosureRowContent || row.custom is ProfileSwitchRowContent || AyuGramPluginRowCards.customTitles.contains(row.id) {
            return AyuGramPluginNativeRow(row.id, row.accessibilityLabel)
        }
        return AyuGramPluginNativeRow(row.id, "")
    }

    func merge(_ host: AyuGramPluginRowsHost?, isSettings: Bool, info: [ProfileInfoCardView.Row], sections: [ProfileSectionStackView.Section], width: CGFloat, colors: ProfileInfoCardView.Colors?) -> (info: [ProfileInfoCardView.Row], sections: [ProfileSectionStackView.Section]) {
        guard let host else {
            return (info, sections)
        }
        let tint = colors.map { AyuGramPluginRowColors(text: $0.value, secondary: $0.label, accent: $0.accentAction, destructive: $0.destructiveAction, separator: $0.separator) }
        let merged = AyuGramPluginRows.merged(host, isSettings: isSettings, width: width, colors: tint) {
            return [info.map(AyuGramPluginRowCards.native)] + sections.map { $0.rows.map(AyuGramPluginRowCards.native) }
        }
        guard let merged else {
            self.contents = [:]
            return (info, sections)
        }
        var contents: [String: AyuGramPluginRowContent] = [:]
        var resultInfo: [ProfileInfoCardView.Row] = []
        var resultSections: [ProfileSectionStackView.Section] = []
        for section in merged {
            let source = section.source.map { $0 == 0 ? info : sections[$0 - 1].rows } ?? []
            let rows = section.pieces.map { piece -> ProfileInfoCardView.Row in
                switch piece {
                case let .native(index):
                    return source[index]
                case let .part(part):
                    return ProfileInfoCardView.Row(id: part.id, label: "", value: NSAttributedString(string: ""), hasTap: false, hasMenu: false, accessibilityLabel: "", custom: self.content(part, &contents), separatorInset: part.separatorInset)
                }
            }
            let notes = section.notes.map { self.content($0, &contents) }
            switch section.source {
            case 0:
                resultInfo = rows
                if !notes.isEmpty {
                    resultSections.insert(ProfileSectionStackView.Section(id: "ayu.notes", header: nil, rows: [], footer: nil, notes: notes), at: 0)
                }
            case let .some(index):
                var result = sections[index - 1]
                result.rows = rows
                result.notes = notes
                resultSections.append(result)
            case .none:
                resultSections.append(ProfileSectionStackView.Section(id: section.id, header: nil, rows: rows, footer: nil, notes: notes))
            }
        }
        if let index = resultSections.firstIndex(where: { $0.id == "infoFooter" }) {
            resultSections.insert(resultSections.remove(at: index), at: 0)
        }
        self.contents = contents
        return (resultInfo, resultSections)
    }
}

extension ProfileScreen: AyuGramPluginRowsHost {
    public func ayuPluginRowsChanged() {
        self.pageView?.state?.updated(transition: .immediate)
    }
}

extension SettingsScreen: AyuGramPluginRowsHost {
    public func ayuPluginRowsChanged() {
        self.pageView?.state?.updated(transition: .immediate)
    }
}
