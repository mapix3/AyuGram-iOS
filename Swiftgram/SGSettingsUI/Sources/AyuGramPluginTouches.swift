import Foundation
import UIKit
import UIKit.UIGestureRecognizerSubclass

final class AyuGramPluginTouches: UIGestureRecognizer {
    private struct Pointer {
        let id: Int
        let touch: UITouch
    }

    private static let interval = 0.016

    private weak var element: AyuGramPluginElement?
    private var pointers: [Pointer] = []
    private var isOwn = true
    private var isBusy = false
    private var isScheduled = false
    private var down = 0.0
    private var moved = 0.0
    private var sequence = 0
    private var pending: [String: Any]?

    init(element: AyuGramPluginElement) {
        self.element = element
        super.init(target: nil, action: nil)
        self.cancelsTouchesInView = false
        self.delaysTouchesBegan = false
        self.delaysTouchesEnded = false
    }

    private func describe(_ action: Int, index: Int = 0, time: TimeInterval) -> [String: Any] {
        let points = self.pointers.map { pointer -> [Any] in
            let point = self.element?.position(of: pointer.touch) ?? CGPoint()
            return [pointer.id, Double(point.x), Double(point.y)]
        }
        let raw = self.pointers.first?.touch.location(in: nil) ?? CGPoint()
        return ["action": action, "index": index, "points": points, "raw": [Double(raw.x), Double(raw.y)], "down": Int64(self.down * 1000.0), "time": Int64(time * 1000.0), "own": self.isOwn]
    }

    private func deliver(_ data: [String: Any]) {
        self.element?.send("touch", data)
    }

    private func flush() {
        guard let data = self.pending else {
            return
        }
        self.pending = nil
        self.moved = CACurrentMediaTime()
        guard let element = self.element, let canvas = element.canvas else {
            return
        }
        self.isBusy = true
        let sequence = self.sequence
        canvas.send(element.node.id, "touch", data, completion: { [weak self] in
            guard let self, self.sequence == sequence else {
                return
            }
            self.isBusy = false
            self.plan()
        })
    }

    private func plan() {
        guard self.pending != nil, !self.isBusy, !self.isScheduled else {
            return
        }
        let rest = AyuGramPluginTouches.interval - (CACurrentMediaTime() - self.moved)
        guard rest > 0.001 else {
            self.flush()
            return
        }
        self.isScheduled = true
        let sequence = self.sequence
        DispatchQueue.main.asyncAfter(deadline: .now() + rest, execute: { [weak self] in
            guard let self, self.sequence == sequence else {
                return
            }
            self.isScheduled = false
            self.plan()
        })
    }

    private func settle() {
        if let data = self.pending {
            self.pending = nil
            self.deliver(data)
        }
    }

    private func finish() {
        self.pointers.removeAll()
        self.pending = nil
        self.isBusy = false
        self.isScheduled = false
        self.sequence += 1
    }

    func stop() {
        guard let first = self.pointers.first else {
            return
        }
        self.settle()
        self.deliver(self.describe(3, time: first.touch.timestamp))
        self.finish()
    }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        super.touchesBegan(touches, with: event)
        for touch in touches.sorted(by: { $0.timestamp < $1.timestamp }) {
            guard !self.pointers.isEmpty else {
                guard let element = self.element, element.isActive else {
                    self.state = .failed
                    return
                }
                let taker = AyuGramPluginElement.taker(of: touch.view)
                self.isOwn = taker === element || (element.isIdle && taker == nil && element.bounds.contains(element.position(of: touch)))
                guard self.isOwn || element.isIntercepting else {
                    self.state = .failed
                    return
                }
                self.down = touch.timestamp
                self.pointers = [Pointer(id: 0, touch: touch)]
                self.deliver(self.describe(0, time: touch.timestamp))
                continue
            }
            guard self.pointers.count < 10, !self.pointers.contains(where: { $0.touch === touch }) else {
                continue
            }
            self.settle()
            let id = (0 ... 10).first(where: { id in !self.pointers.contains(where: { $0.id == id }) }) ?? self.pointers.count
            let index = self.pointers.firstIndex(where: { $0.id > id }) ?? self.pointers.count
            self.pointers.insert(Pointer(id: id, touch: touch), at: index)
            self.deliver(self.describe(5, index: index, time: touch.timestamp))
        }
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {
        super.touchesMoved(touches, with: event)
        let own = touches.filter { touch in self.pointers.contains(where: { $0.touch === touch }) }
        guard let time = own.map({ $0.timestamp }).max() else {
            return
        }
        self.pending = self.describe(2, time: time)
        self.plan()
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        super.touchesEnded(touches, with: event)
        for touch in touches.sorted(by: { $0.timestamp < $1.timestamp }) {
            guard let index = self.pointers.firstIndex(where: { $0.touch === touch }) else {
                continue
            }
            self.settle()
            if self.pointers.count > 1 {
                self.deliver(self.describe(6, index: index, time: touch.timestamp))
                self.pointers.remove(at: index)
            } else {
                self.deliver(self.describe(1, time: touch.timestamp))
                self.finish()
            }
        }
        if self.pointers.isEmpty {
            self.state = .failed
        }
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent) {
        super.touchesCancelled(touches, with: event)
        self.stop()
        self.state = .failed
    }

    override func reset() {
        super.reset()
        self.stop()
    }

    override func canPrevent(_ preventedGestureRecognizer: UIGestureRecognizer) -> Bool {
        return false
    }

    override func canBePrevented(by preventingGestureRecognizer: UIGestureRecognizer) -> Bool {
        guard preventingGestureRecognizer is UIPanGestureRecognizer, let element = self.element, !element.isIdle, let owner = preventingGestureRecognizer.view, !owner.isDescendant(of: element) else {
            return false
        }
        DispatchQueue.main.async { [weak self] in
            self?.stop()
        }
        return true
    }
}
