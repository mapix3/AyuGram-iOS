import Foundation
import UIKit
import SwiftSignalKit

public protocol AyuGramListRowsContent: AnyObject {
    var view: UIView { get }

    func height(_ width: CGFloat) -> CGFloat
    func place(_ frame: CGRect)
}

public final class AyuGramListRows {
    private struct State: Equatable {
        var account: Int64
        var revision: Int
    }

    public static let shared = AyuGramListRows()

    public private(set) var content: AyuGramListRowsContent?
    private let state = ValuePromise<State>(State(account: 0, revision: 0), ignoreRepeated: true)
    private var counter = 0

    public func revision(account: Int64) -> Signal<Int, NoError> {
        return self.state.get()
        |> map { state -> Int in
            return state.account == account ? state.revision : 0
        }
        |> distinctUntilChanged
    }

    public func update(_ content: AyuGramListRowsContent?, account: Int64) {
        self.content = content
        if content == nil {
            self.state.set(State(account: account, revision: 0))
        } else {
            self.counter += 1
            self.state.set(State(account: account, revision: self.counter))
        }
    }
}
