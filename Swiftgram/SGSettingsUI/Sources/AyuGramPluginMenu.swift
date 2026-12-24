import Foundation
import UIKit

public func ayuGramPluginMenuImage(_ item: AyuGramPluginMenuItem) -> UIImage? {
    return item.icon.flatMap { UIImage(systemName: AyuGramPluginIcons.symbol(for: $0)) } ?? UIImage(systemName: "puzzlepiece.extension")
}

final class AyuGramPluginMenu {
    weak var manager: AyuGramPluginManager?
    private var entries: [AyuGramPluginMenuItem] = []

    func set(_ item: AyuGramPluginMenuItem, from runtime: AyuGramPluginRuntime) {
        DispatchQueue.main.async {
            guard runtime.isRunning else {
                return
            }
            self.change {
                if let index = $0.firstIndex(where: { $0.pluginId == item.pluginId && $0.itemId == item.itemId }) {
                    $0[index] = item
                } else if $0.filter({ $0.pluginId == item.pluginId }).count < 24 {
                    $0.append(item)
                }
            }
        }
    }

    func remove(_ itemId: String, from runtime: AyuGramPluginRuntime) {
        DispatchQueue.main.async {
            self.change {
                $0.removeAll(where: { $0.runtimeToken == runtime.menuToken && $0.itemId == itemId })
            }
        }
    }

    func removeAll(of runtime: AyuGramPluginRuntime) {
        self.change {
            $0.removeAll(where: { $0.runtimeToken == runtime.menuToken })
        }
    }

    private func change(_ body: (inout [AyuGramPluginMenuItem]) -> Void) {
        let before = self.entries.filter { $0.locations.contains("settings") }
        body(&self.entries)
        if before != self.entries.filter({ $0.locations.contains("settings") }) {
            AyuGramPluginRows.shared.menuChanged()
        }
    }

    private func enriched(_ payload: [String: Any], for runtime: AyuGramPluginRuntime) -> [String: Any]? {
        guard var result = runtime.policy.menuContext(payload) else {
            return nil
        }
        if result["dialogId"] == nil, let peerId = result["peerId"] {
            result["dialogId"] = ayuGramDialogId(raw: peerId)
        }
        return result
    }

    func items(location: String, payload: [String: Any]) -> [AyuGramPluginMenuItem] {
        guard let manager = self.manager else {
            return []
        }
        let candidates = self.entries.filter { $0.locations.contains(location) && manager.runtime($0.pluginId)?.menuToken == $0.runtimeToken }
        let ordered = candidates.enumerated().sorted(by: { ($1.element.priority, $0.offset) < ($0.element.priority, $1.offset) }).map { $0.element }
        guard !payload.isEmpty, ordered.contains(where: { $0.isConditional }) else {
            return ordered.filter { !$0.isDynamic }
        }
        let known = AyuGramPluginBox<[String: Any]>([:])
        let group = DispatchGroup()
        for (pluginId, items) in Dictionary(grouping: ordered.filter { $0.isConditional }, by: { $0.pluginId }) {
            guard let runtime = manager.runtime(pluginId) as? AyuGramPythonRuntime, var data = self.enriched(payload, for: runtime) else {
                continue
            }
            if runtime.has("messages.read") {
                data["current"] = AyuGramPluginNavigation.state(manager.context)
            }
            group.enter()
            runtime.visible(items.map { $0.itemId }, payload: data, completion: { answers in
                known.change { value in
                    for (itemId, answer) in answers {
                        value?[pluginId + "\n" + itemId] = answer
                    }
                }
                group.leave()
            })
        }
        let _ = group.wait(timeout: .now() + 0.25)
        let answers = known.value ?? [:]
        return ordered.flatMap { item -> [AyuGramPluginMenuItem] in
            let answer = answers[item.pluginId + "\n" + item.itemId]
            if item.isDynamic {
                return (answer as? [[String: Any]] ?? []).prefix(12).compactMap { item.option($0) }
            }
            return (answer as? NSNumber)?.boolValue == false ? [] : [item]
        }
    }

    func tapped(_ item: AyuGramPluginMenuItem, payload: [String: Any]) {
        guard let runtime = self.manager?.runtime(item.pluginId), runtime.menuToken == item.runtimeToken, let data = self.enriched(payload, for: runtime) else {
            return
        }
        runtime.tapped(item, payload: data, held: false)
    }
}
