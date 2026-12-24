import Foundation

public enum AyuGramServer {
    public static let address = "https://relay.mapixdev.com"
    public static let didChange = Notification.Name("AyuGram.Server.didChange")

    private static let offKey = "ayuGram.server.off"
    private static let isExtension = Bundle.main.bundlePath.hasSuffix(".appex")
    private static let lock = NSLock()
    private static var running: [Running] = []

    private final class Running {
        weak var task: URLSessionTask?

        init(_ task: URLSessionTask) {
            self.task = task
        }
    }

    public static var isEnabled: Bool {
        return !AyuGramServer.isExtension && !UserDefaults.standard.bool(forKey: AyuGramServer.offKey)
    }

    public static func setEnabled(_ value: Bool) {
        guard value != AyuGramServer.isEnabled else {
            return
        }
        if value {
            UserDefaults.standard.removeObject(forKey: AyuGramServer.offKey)
        } else {
            UserDefaults.standard.set(true, forKey: AyuGramServer.offKey)
            AyuGramServer.lock.lock()
            let tasks = AyuGramServer.running.compactMap { $0.task }
            AyuGramServer.running = []
            AyuGramServer.lock.unlock()
            for task in tasks {
                task.cancel()
            }
        }
        NotificationCenter.default.post(name: AyuGramServer.didChange, object: nil)
    }

    public static func start(_ task: URLSessionTask) {
        guard task.originalRequest?.url?.absoluteString.hasPrefix(AyuGramServer.address + "/") == true else {
            task.resume()
            return
        }
        AyuGramServer.lock.lock()
        AyuGramServer.running.removeAll(where: { $0.task == nil })
        AyuGramServer.running.append(Running(task))
        AyuGramServer.lock.unlock()
        if AyuGramServer.isEnabled {
            task.resume()
        } else {
            task.cancel()
        }
    }

    public static func url(_ path: String) -> URL? {
        guard AyuGramServer.isEnabled else {
            return nil
        }
        return URL(string: AyuGramServer.address + path)
    }
}
