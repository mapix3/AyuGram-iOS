import Foundation
import SGSimpleSettings

public enum AyuAndroidUI {
    public static let isAvailable = false

    @inline(__always)
    public static var isEnabled: Bool {
        return AyuAndroidUI.isAvailable && AyuLegacyUI.isEnabled && AyuAndroidUILaunch.isEnabled
    }
}
