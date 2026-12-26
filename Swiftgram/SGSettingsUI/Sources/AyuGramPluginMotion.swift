import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

struct AyuGramPluginTrack {
    static let names = ["alpha", "scaleX", "scaleY", "rotation", "rotationX", "rotationY", "translationX", "translationY"]

    let id: Int64
    private let values: [CGFloat]
    private let start: Double
    private let duration: Double
    private let count: Double
    private let isReversing: Bool
    private let isHeld: Bool

    init?(_ data: [String: Any], now: Double) {
        guard let id = (data["id"] as? NSNumber)?.int64Value, let values = data["v"] as? [Any] else {
            return nil
        }
        let numbers = values.prefix(1000).compactMap { ($0 as? NSNumber)?.pluginLength }
        guard !numbers.isEmpty else {
            return nil
        }
        let number: (String) -> Double? = { (data[$0] as? NSNumber).map { Double($0.pluginLength) } }
        self.id = id
        self.values = numbers
        self.start = now + max(0.0, number("wait") ?? 0.0) / 1000.0
        self.duration = max(0.0, number("ms") ?? 0.0) / 1000.0
        let count = number("count") ?? 1.0
        self.count = count < 0.0 ? .infinity : max(1.0, count.rounded())
        self.isReversing = (data["back"] as? NSNumber)?.boolValue ?? false
        self.isHeld = (data["hold"] as? NSNumber)?.boolValue ?? false
    }

    private var end: Double {
        return self.start + (self.duration > 0.0 ? self.duration * self.count : 0.0)
    }

    func isMoving(at time: Double) -> Bool {
        return time < self.end
    }

    func isOver(at time: Double) -> Bool {
        return !self.isHeld && time >= self.end
    }

    func isEnding(at time: Double) -> Bool {
        return !self.isHeld && self.end - time < 0.1
    }

    func value(at time: Double) -> CGFloat {
        guard time < self.end, self.duration > 0.0 else {
            let isBack = self.isReversing && self.count.isFinite && self.count.truncatingRemainder(dividingBy: 2.0) == 0.0
            return isBack ? self.values[0] : self.values[self.values.count - 1]
        }
        let passed = max(0.0, time - self.start) / self.duration
        let cycle = passed.rounded(.down)
        var share = passed - cycle
        if self.isReversing, cycle.truncatingRemainder(dividingBy: 2.0) == 1.0 {
            share = 1.0 - share
        }
        let position = max(0.0, min(1.0, share)) * Double(self.values.count - 1)
        let index = min(self.values.count - 1, Int(position))
        let next = min(self.values.count - 1, index + 1)
        return self.values[index] + (self.values[next] - self.values[index]) * CGFloat(position - Double(index))
    }
}

struct AyuGramPluginMotion {
    private(set) var tracks: [String: AyuGramPluginTrack] = [:]
    private var known: [String: Int64] = [:]

    mutating func follow(_ value: [String: Any]?, now: Double) {
        for name in AyuGramPluginTrack.names {
            guard let data = value?[name] as? [String: Any], let track = AyuGramPluginTrack(data, now: now) else {
                self.known.removeValue(forKey: name)
                if let track = self.tracks[name], !track.isEnding(at: now) {
                    self.tracks.removeValue(forKey: name)
                }
                continue
            }
            if self.known[name] != track.id {
                self.known[name] = track.id
                self.tracks[name] = track
            }
        }
    }

    mutating func settle(at time: Double) {
        self.tracks = self.tracks.filter { !$0.value.isOver(at: time) }
    }

    func isMoving(at time: Double) -> Bool {
        return self.tracks.values.contains(where: { $0.isMoving(at: time) })
    }

    var isEmpty: Bool {
        return self.tracks.isEmpty
    }
}
