import Foundation
import UIKit
import Display
import SGSimpleSettings

final class AyuProfileNowPlayingView: UIView {
    private static let coverSize: CGFloat = 64.0
    private static let discSize: CGFloat = 60.0
    private static let discPeek: CGFloat = 24.0
    private static let inset: CGFloat = 16.0
    private static let imageCache = NSCache<NSString, UIImage>()
    private static let session: URLSession = {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 15.0
        return URLSession(configuration: config)
    }()

    private let discView = UIImageView()
    private let discLabelView = UIImageView()
    private let coverView = UIImageView()
    private let labelLabel = UILabel()
    private let titleLabel = UILabel()
    private let artistLabel = UILabel()
    private let viaLabel = UILabel()
    private let barsView = UIView()
    private var bars: [CALayer] = []
    private var coverURL: String?
    private var task: URLSessionDataTask?
    private var rawPeerId: Int64?
    private var refreshTimer: Foundation.Timer?

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false

        self.discView.image = AyuProfileNowPlayingView.discImage
        self.addSubview(self.discView)
        self.discLabelView.clipsToBounds = true
        self.discLabelView.contentMode = .scaleAspectFill
        self.discLabelView.layer.cornerRadius = 11.0
        self.discView.addSubview(self.discLabelView)

        self.coverView.clipsToBounds = true
        self.coverView.contentMode = .scaleAspectFill
        self.coverView.layer.cornerRadius = 6.0
        self.coverView.layer.cornerCurve = .continuous
        self.coverView.backgroundColor = UIColor(white: 0.12, alpha: 1.0)
        self.coverView.image = AyuProfileNowPlayingView.placeholderImage
        self.discLabelView.image = AyuProfileNowPlayingView.placeholderImage
        self.addSubview(self.coverView)

        for label in [self.labelLabel, self.titleLabel, self.artistLabel, self.viaLabel] {
            label.lineBreakMode = .byTruncatingTail
            label.numberOfLines = 1
            self.addSubview(label)
        }
        self.labelLabel.font = Font.semibold(11.0)
        self.titleLabel.font = Font.semibold(16.0)
        self.artistLabel.font = Font.regular(14.0)
        self.viaLabel.font = Font.regular(12.0)

        for _ in 0 ..< 4 {
            let bar = CALayer()
            bar.cornerRadius = 1.0
            bar.anchorPoint = CGPoint(x: 0.5, y: 1.0)
            self.barsView.layer.addSublayer(bar)
            self.bars.append(bar)
        }
        self.addSubview(self.barsView)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.refreshTimer?.invalidate()
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        self.updateAnimations()
        self.updateRefresh()
    }

    private func updateRefresh() {
        guard self.window != nil, let rawPeerId = self.rawPeerId else {
            self.refreshTimer?.invalidate()
            self.refreshTimer = nil
            return
        }
        if self.refreshTimer != nil {
            return
        }
        AyuGramProfileRelay.shared.request(rawIds: [rawPeerId], force: true)
        self.refreshTimer = Foundation.Timer.scheduledTimer(withTimeInterval: 15.0, repeats: true, block: { [weak self] _ in
            guard let self, self.window != nil, let rawPeerId = self.rawPeerId else {
                return
            }
            AyuGramProfileRelay.shared.request(rawIds: [rawPeerId], force: true)
        })
    }

    private func updateAnimations() {
        if self.window == nil {
            self.discView.layer.removeAnimation(forKey: "spin")
            for bar in self.bars {
                bar.removeAnimation(forKey: "bounce")
            }
            return
        }
        let reduceMotion = UIAccessibility.isReduceMotionEnabled
        if !reduceMotion && self.discView.layer.animation(forKey: "spin") == nil {
            let spin = CABasicAnimation(keyPath: "transform.rotation.z")
            spin.fromValue = 0.0
            spin.toValue = Double.pi * 2.0
            spin.duration = 3.6
            spin.repeatCount = .infinity
            spin.isRemovedOnCompletion = false
            self.discView.layer.add(spin, forKey: "spin")
        }
        if !reduceMotion {
            for (index, bar) in self.bars.enumerated() where bar.animation(forKey: "bounce") == nil {
                let bounce = CABasicAnimation(keyPath: "transform.scale.y")
                bounce.fromValue = 0.3
                bounce.toValue = 1.0
                bounce.duration = 0.38 + Double(index) * 0.09
                bounce.autoreverses = true
                bounce.repeatCount = .infinity
                bounce.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
                bounce.timeOffset = Double(index) * 0.17
                bounce.isRemovedOnCompletion = false
                bar.add(bounce, forKey: "bounce")
            }
        }
    }

    func update(label: String, title: String, artist: String, via: String, cover: String?, rawPeerId: Int64, width: CGFloat, textColor: UIColor, labelColor: UIColor) -> CGFloat {
        let inset = AyuProfileNowPlayingView.inset
        let coverSize = AyuProfileNowPlayingView.coverSize
        let discSize = AyuProfileNowPlayingView.discSize
        let height: CGFloat = coverSize + 24.0

        let coverFrame = CGRect(x: inset, y: 12.0, width: coverSize, height: coverSize)
        self.coverView.frame = coverFrame
        self.discView.bounds = CGRect(origin: CGPoint(), size: CGSize(width: discSize, height: discSize))
        self.discView.center = CGPoint(x: coverFrame.maxX - discSize / 2.0 + AyuProfileNowPlayingView.discPeek, y: coverFrame.midY)
        self.discLabelView.frame = CGRect(x: (discSize - 22.0) / 2.0, y: (discSize - 22.0) / 2.0, width: 22.0, height: 22.0)

        let textX = coverFrame.maxX + AyuProfileNowPlayingView.discPeek + 14.0
        let textWidth = max(1.0, width - textX - inset)

        self.labelLabel.text = label.uppercased()
        self.labelLabel.textColor = labelColor
        self.titleLabel.text = title
        self.titleLabel.textColor = textColor
        self.artistLabel.text = artist
        self.artistLabel.textColor = labelColor
        self.artistLabel.isHidden = artist.isEmpty
        self.viaLabel.text = via
        self.viaLabel.textColor = labelColor.withAlphaComponent(0.8)

        let barsWidth: CGFloat = 4.0 * 3.0 + 3.0 * 2.0
        let labelSize = self.labelLabel.sizeThatFits(CGSize(width: textWidth - barsWidth - 6.0, height: 20.0))
        let titleHeight = ceil(self.titleLabel.font.lineHeight)
        let artistHeight = artist.isEmpty ? 0.0 : ceil(self.artistLabel.font.lineHeight)
        let viaHeight = ceil(self.viaLabel.font.lineHeight)
        let total = ceil(labelSize.height) + 3.0 + titleHeight + (artist.isEmpty ? 0.0 : 1.0 + artistHeight) + 2.0 + viaHeight
        var y = floor((height - total) / 2.0)
        self.barsView.frame = CGRect(x: textX, y: y + 1.0, width: barsWidth, height: ceil(labelSize.height) - 2.0)
        for (index, bar) in self.bars.enumerated() {
            bar.backgroundColor = textColor.cgColor
            bar.bounds = CGRect(x: 0.0, y: 0.0, width: 3.0, height: self.barsView.bounds.height)
            bar.position = CGPoint(x: 1.5 + CGFloat(index) * 5.0, y: self.barsView.bounds.height)
        }
        self.labelLabel.frame = CGRect(x: textX + barsWidth + 6.0, y: y, width: min(textWidth - barsWidth - 6.0, ceil(labelSize.width)), height: ceil(labelSize.height))
        y += ceil(labelSize.height) + 3.0
        self.titleLabel.frame = CGRect(x: textX, y: y, width: textWidth, height: titleHeight)
        y += titleHeight
        if !artist.isEmpty {
            y += 1.0
            self.artistLabel.frame = CGRect(x: textX, y: y, width: textWidth, height: artistHeight)
            y += artistHeight
        }
        y += 2.0
        self.viaLabel.frame = CGRect(x: textX, y: y, width: textWidth, height: viaHeight)

        self.loadCover(cover)
        self.updateAnimations()
        if self.rawPeerId != rawPeerId {
            self.rawPeerId = rawPeerId
            self.refreshTimer?.invalidate()
            self.refreshTimer = nil
        }
        self.updateRefresh()
        return height
    }

    private static let coverHosts = ["scdn.co", "spotifycdn.com", "mzstatic.com"]

    private static func isTrustedCover(_ url: URL) -> Bool {
        guard url.scheme == "https", url.user == nil, url.password == nil, url.port == nil, let host = url.host?.lowercased() else {
            return false
        }
        return AyuProfileNowPlayingView.coverHosts.contains(where: { host.hasSuffix("." + $0) })
    }

    private func loadCover(_ cover: String?) {
        if self.coverURL == cover {
            return
        }
        self.coverURL = cover
        self.task?.cancel()
        self.task = nil
        self.coverView.image = AyuProfileNowPlayingView.placeholderImage
        self.discLabelView.image = AyuProfileNowPlayingView.placeholderImage
        guard let cover, let url = URL(string: cover), AyuProfileNowPlayingView.isTrustedCover(url) else {
            return
        }
        if let cached = AyuProfileNowPlayingView.imageCache.object(forKey: cover as NSString) {
            self.coverView.image = cached
            self.discLabelView.image = cached
            return
        }
        let task = AyuProfileNowPlayingView.session.dataTask(with: url, completionHandler: { [weak self] data, _, _ in
            guard let data, let image = UIImage(data: data) else {
                return
            }
            DispatchQueue.main.async {
                AyuProfileNowPlayingView.imageCache.setObject(image, forKey: cover as NSString)
                guard let self, self.coverURL == cover else {
                    return
                }
                self.coverView.image = image
                self.discLabelView.image = image
                self.coverView.alpha = 0.0
                UIView.animate(withDuration: 0.25, animations: {
                    self.coverView.alpha = 1.0
                })
            }
        })
        self.task = task
        task.resume()
    }

    private static let placeholderImage: UIImage? = {
        let side = AyuProfileNowPlayingView.coverSize
        let size = CGSize(width: side, height: side)
        let renderer = UIGraphicsImageRenderer(size: size)
        return renderer.image { rendererContext in
            let context = rendererContext.cgContext
            let colors = [UIColor(red: 0.36, green: 0.27, blue: 0.78, alpha: 1.0).cgColor, UIColor(red: 0.12, green: 0.09, blue: 0.24, alpha: 1.0).cgColor] as CFArray
            if let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [0.0, 1.0]) {
                context.drawLinearGradient(gradient, start: CGPoint(x: 0.0, y: 0.0), end: CGPoint(x: size.width, y: size.height), options: [])
            }
            let configuration = UIImage.SymbolConfiguration(pointSize: side * 0.42, weight: .semibold)
            if let symbol = UIImage(systemName: "music.note", withConfiguration: configuration)?.withTintColor(UIColor(white: 1.0, alpha: 0.85), renderingMode: .alwaysOriginal) {
                let symbolSize = symbol.size
                symbol.draw(in: CGRect(x: (size.width - symbolSize.width) / 2.0, y: (size.height - symbolSize.height) / 2.0, width: symbolSize.width, height: symbolSize.height))
            }
        }
    }()

    private static let discImage: UIImage? = {
        let size = CGSize(width: AyuProfileNowPlayingView.discSize, height: AyuProfileNowPlayingView.discSize)
        return generateImage(size, rotatedContext: { size, context in
            let bounds = CGRect(origin: CGPoint(), size: size)
            context.clear(bounds)
            context.setFillColor(UIColor(white: 0.06, alpha: 1.0).cgColor)
            context.fillEllipse(in: bounds)
            context.setLineWidth(0.6)
            var radius = size.width / 2.0 - 2.0
            var index = 0
            while radius > 13.0 {
                context.setStrokeColor(UIColor(white: index % 2 == 0 ? 0.22 : 0.14, alpha: 1.0).cgColor)
                context.strokeEllipse(in: CGRect(x: size.width / 2.0 - radius, y: size.height / 2.0 - radius, width: radius * 2.0, height: radius * 2.0))
                radius -= 2.4
                index += 1
            }
            context.setFillColor(UIColor(white: 0.5, alpha: 0.6).cgColor)
            context.fillEllipse(in: CGRect(x: size.width / 2.0 - 11.0, y: size.height / 2.0 - 11.0, width: 22.0, height: 22.0))
        })
    }()
}
