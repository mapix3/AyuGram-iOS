import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

@main
enum AyuGramPluginStageTests {
    static var count = 0

    static func check(_ condition: Bool, _ name: String) {
        self.count += 1
        guard condition else {
            print("failed: \(name)")
            exit(1)
        }
    }

    static func main() {
        let size = CGSize(width: 390.0, height: 844.0)
        var chat = AyuGramPluginStage(kind: .chat, size: size)
        chat.status = 47.0
        chat.bar = 91.0
        chat.covered = 34.0
        chat.panel = 747.0
        check(chat.frame == CGRect(x: 0.0, y: 0.0, width: 390.0, height: 798.0), "a chat ends one Android panel below the top of the input")
        chat.panel = 411.0
        chat.keyboard = 336.0
        chat.covered = 336.0
        check(chat.frame.height == 462.0, "the area follows the input above the keyboard")
        chat.panel = 820.0
        check(chat.frame.height == 844.0, "the area never leaves the screen")
        chat.panel = -90.0
        check(chat.frame.height == 0.0, "the area is never negative")
        chat.panel = nil
        chat.keyboard = 0.0
        chat.covered = 34.0
        check(chat.frame.height == 810.0, "a chat without an input ends above the home indicator")
        check(chat.payload["panel"] == nil, "no panel is reported without an input")

        var dialogs = AyuGramPluginStage(kind: .dialogs, size: size)
        dialogs.covered = 83.0
        check(dialogs.frame.height == 761.0, "the chat list ends above the tab bar")
        dialogs.covered = 900.0
        check(dialogs.frame.height == 0.0, "a covered screen has no area")

        var profile = AyuGramPluginStage(kind: .profile, size: size)
        profile.status = 47.0
        profile.bar = 103.0
        profile.covered = 34.0
        let payload = profile.payload
        check(payload["size"] as? [Double] == [390.0, 844.0] && payload["area"] as? [Double] == [390.0, 810.0], "sizes are plain numbers")
        check(payload["status"] as? Double == 47.0 && payload["bar"] as? Double == 103.0 && payload["covered"] as? Double == 34.0 && payload["keyboard"] as? Double == 0.0, "insets are plain numbers")
        check(JSONSerialization.isValidJSONObject(payload), "the payload is valid JSON")

        var same = profile
        check(same == profile, "equal stages are equal")
        same.keyboard = 1.0
        check(same != profile, "a keyboard makes a new stage")
        check(profile.payload["rows"] == nil, "rows are reported only once they are known")

        var settings = AyuGramPluginStage(kind: .settings, size: size)
        let before = settings
        settings.rows = [[["ayuGramRow", "AyuGram"]], [["savedMessagesRow", "Saved Messages"], ["devicesRow", "Devices"]]]
        check(settings != before, "other rows make a new stage")
        check((settings.payload["rows"] as? [[[String]]])?.last?.first == ["savedMessagesRow", "Saved Messages"], "rows are reported in their sections")
        check(JSONSerialization.isValidJSONObject(settings.payload), "a payload with rows is valid JSON")
        check(AyuGramPluginStage.Kind(rawValue: "settings") == .settings, "the settings are a stage")
        check(AyuGramPluginStage.Kind(rawValue: "wallet") == nil, "other screens are not stages")
        print("ok, \(self.count) checks")
    }
}
