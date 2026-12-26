import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

@main
enum AyuGramPluginMotionTests {
    static var checks = 0

    static func expect(_ condition: Bool, _ text: String) {
        checks += 1
        if !condition {
            print("FAILED: " + text)
            exit(1)
        }
    }

    static func same(_ value: CGFloat?, _ expected: CGFloat, _ text: String) {
        expect(value.map { abs($0 - expected) < 0.0001 } ?? false, text + ": " + String(describing: value) + " instead of " + String(describing: expected))
    }

    static func data(_ id: Int, _ values: [Double], _ extra: [String: Double] = [:]) -> [String: Any] {
        var result: [String: Any] = ["id": NSNumber(value: id), "v": values.map { NSNumber(value: $0) }]
        for (name, value) in extra {
            result[name] = NSNumber(value: value)
        }
        return result
    }

    static func track(_ values: [Double], _ extra: [String: Double]) -> AyuGramPluginTrack {
        return AyuGramPluginTrack(data(1, values, extra), now: 100.0)!
    }

    static func main() {
        var item = track([0.0, 10.0, 0.0], ["ms": 1000.0])
        same(item.value(at: 99.0), 0.0, "before the start")
        same(item.value(at: 100.25), 5.0, "between two samples")
        same(item.value(at: 100.5), 10.0, "at a sample")
        same(item.value(at: 105.0), 0.0, "after the end")
        expect(item.isMoving(at: 100.9) && !item.isMoving(at: 101.0) && item.isOver(at: 101.0) && !item.isOver(at: 100.9), "one run")
        expect(item.isEnding(at: 100.95) && !item.isEnding(at: 100.5), "the last moments")

        item = track([0.0, 4.0], ["ms": 200.0, "wait": 300.0, "count": 3.0, "back": 1.0])
        same(item.value(at: 100.2), 0.0, "waits")
        same(item.value(at: 100.35), 1.0, "goes forward")
        same(item.value(at: 100.55), 3.0, "goes back")
        same(item.value(at: 100.75), 1.0, "goes forward again")
        same(item.value(at: 101.0), 4.0, "ends at the far side")
        same(track([0.0, 4.0], ["ms": 200.0, "count": 2.0, "back": 1.0]).value(at: 200.0), 0.0, "ends where it began")

        item = track([0.0, 360.0], ["ms": 500.0, "count": -1.0])
        same(item.value(at: 100.0 + 0.5 * 7001.0 + 0.125), 90.0, "never ends")
        expect(item.isMoving(at: 1.0e9) && !item.isOver(at: 1.0e9) && !item.isEnding(at: 1.0e9), "an endless run")

        item = track([7.0], ["ms": 0.0, "hold": 1.0])
        same(item.value(at: 100.0), 7.0, "a held value")
        expect(!item.isMoving(at: 100.0) && !item.isOver(at: 1000.0), "is kept")

        expect(AyuGramPluginTrack(["id": NSNumber(value: 1), "v": []], now: 0.0) == nil && AyuGramPluginTrack(["v": [NSNumber(value: 1)]], now: 0.0) == nil, "broken data")
        item = track([.nan, .infinity, 1.0], ["ms": .infinity, "count": .nan, "wait": -5.0])
        for time in [0.0, 100.0, 1.0e12, .infinity] {
            expect(item.value(at: time).isFinite, "odd numbers stay finite")
        }

        var motion = AyuGramPluginMotion()
        motion.follow(["alpha": data(1, [0.0, 1.0], ["ms": 1000.0]), "strange": data(2, [0.0], [:])], now: 10.0)
        expect(motion.tracks.count == 1 && motion.isMoving(at: 10.5), "only known values move")
        motion.follow(["alpha": data(1, [0.0, 1.0], ["ms": 1000.0]), "rotation": data(3, [0.0, 90.0], ["ms": 100.0])], now: 10.5)
        same(motion.tracks["alpha"]?.value(at: 10.75), 0.75, "the same run is not restarted")
        motion.settle(at: 10.7)
        expect(motion.tracks["rotation"] == nil && motion.tracks["alpha"] != nil, "finished runs are dropped")
        motion.follow(["alpha": data(1, [0.0, 1.0], ["ms": 1000.0]), "rotation": data(3, [0.0, 90.0], ["ms": 100.0])], now: 10.8)
        expect(motion.tracks["rotation"] == nil, "a finished run is not repeated")
        motion.follow(["alpha": data(4, [1.0, 0.0], ["ms": 1000.0])], now: 10.8)
        same(motion.tracks["alpha"]?.value(at: 11.3), 0.5, "a new run replaces the old one")
        motion.follow(nil, now: 11.0)
        expect(motion.isEmpty, "cancelled runs stop at once")
        motion.follow(["alpha": data(5, [1.0, 0.0], ["ms": 1000.0])], now: 20.0)
        motion.follow(nil, now: 20.95)
        expect(motion.isMoving(at: 20.96), "a run that is about to end is finished")
        motion.settle(at: 21.0)
        expect(motion.isEmpty && !motion.isMoving(at: 21.0), "and then dropped")
        print("ok, " + String(checks) + " checks")
    }
}
