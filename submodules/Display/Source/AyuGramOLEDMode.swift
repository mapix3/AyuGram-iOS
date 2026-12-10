import Foundation
import UIKit
import SwiftSignalKit

public enum AyuGramOLEDMode {
    private static let enabledKey = "ayugram.oledMode.enabled"
    private static let promise = ValuePromise<Bool>(UserDefaults.standard.bool(forKey: "ayugram.oledMode.enabled"), ignoreRepeated: true)

    public static var isEnabled: Bool {
        get {
            return UserDefaults.standard.bool(forKey: enabledKey)
        }
        set {
            UserDefaults.standard.set(newValue, forKey: enabledKey)
            promise.set(newValue)
        }
    }

    public static var enabledSignal: Signal<Bool, NoError> {
        return promise.get()
    }
}
