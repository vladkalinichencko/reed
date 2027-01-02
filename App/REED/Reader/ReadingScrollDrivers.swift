import REEDCore
import SwiftUI
import UIKit

@MainActor
final class ReleaseOffsetLocker: NSObject {
    var canAdvance = false
    var hasUpcoming = false
    var isPullArmed = false
    var nextItem: LibraryItem?
    private weak var scrollView: UIScrollView?
    private weak var panRecognizer: UIPanGestureRecognizer?
    private var displayLink: CADisplayLink?
    private var onReleasedArmed: ((CGFloat) -> Void)?
    private(set) var lockedOffsetY: CGFloat?

    var isLocked: Bool {
        lockedOffsetY != nil
    }

    func attach(
        to scrollView: UIScrollView,
        onReleasedArmed: @escaping (CGFloat) -> Void
    ) {
        self.onReleasedArmed = onReleasedArmed
        guard self.scrollView !== scrollView else {
            return
        }
        detachRecognizer()
        self.scrollView = scrollView
        let recognizer = scrollView.panGestureRecognizer
        recognizer.addTarget(self, action: #selector(handlePan(_:)))
        panRecognizer = recognizer
    }

    func lock(scrollView: UIScrollView, at offsetY: CGFloat) {
        self.scrollView = scrollView
        lockedOffsetY = offsetY
        scrollView.setContentOffset(
            CGPoint(x: scrollView.contentOffset.x, y: offsetY),
            animated: false
        )
        if displayLink == nil {
            let link = CADisplayLink(target: self, selector: #selector(holdOffset))
            link.preferredFrameRateRange = CAFrameRateRange(minimum: 60, maximum: 120, preferred: 120)
            link.add(to: .main, forMode: .common)
            displayLink = link
        }
    }

    func unlock() {
        displayLink?.invalidate()
        displayLink = nil
        lockedOffsetY = nil
    }

    func detach() {
        unlock()
        detachRecognizer()
        onReleasedArmed = nil
        scrollView = nil
    }

    private func detachRecognizer() {
        panRecognizer?.removeTarget(self, action: #selector(handlePan(_:)))
        panRecognizer = nil
    }

    @objc private func handlePan(_ recognizer: UIPanGestureRecognizer) {
        guard recognizer.state == .ended || recognizer.state == .cancelled,
              let scrollView,
              canAdvance,
              !hasUpcoming,
              isPullArmed else {
            return
        }
        let releaseY = scrollView.contentOffset.y
        lock(scrollView: scrollView, at: releaseY)
        onReleasedArmed?(releaseY)
    }

    @objc private func holdOffset() {
        guard let scrollView, let lockedOffsetY else {
            unlock()
            return
        }
        if abs(scrollView.contentOffset.y - lockedOffsetY) > 0.25 {
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            scrollView.setContentOffset(
                CGPoint(x: scrollView.contentOffset.x, y: lockedOffsetY),
                animated: false
            )
            CATransaction.commit()
        }
    }
}

@MainActor
final class TapAdvanceScrollDriver {
    private var displayLink: CADisplayLink?
    private weak var scrollView: UIScrollView?
    private weak var reader: ReaderCoordinator?
    private var startTime: CFTimeInterval = 0
    private var duration: CFTimeInterval = 0.14
    private var startOffsetY: CGFloat = 0
    private var targetOffsetY: CGFloat = 0
    private var startLineY: CGFloat?
    private var targetLineY: CGFloat?
    private var targetLine: ReadingLine?
    private var viewportFraction: CGFloat?
    private var usesEaseInOut = false
    private var onComplete: (() -> Void)?

    func animate(
        scrollView: UIScrollView,
        reader: ReaderCoordinator,
        targetOffsetY: CGFloat,
        fromLineY: CGFloat?,
        toLineY: CGFloat?,
        targetLine: ReadingLine? = nil,
        viewportFraction: CGFloat? = nil,
        duration: TimeInterval,
        easeInOut: Bool = false,
        onComplete: (() -> Void)? = nil
    ) {
        cancel()
        self.scrollView = scrollView
        self.reader = reader
        self.startTime = CACurrentMediaTime()
        self.duration = max(duration, 0.01)
        self.startOffsetY = scrollView.contentOffset.y
        self.targetOffsetY = targetOffsetY
        self.startLineY = fromLineY
        self.targetLineY = toLineY
        self.targetLine = targetLine
        self.viewportFraction = viewportFraction
        self.usesEaseInOut = easeInOut
        self.onComplete = onComplete

        if let fromLineY {
            reader.setDirectLineY?(fromLineY, true)
        }

        let link = CADisplayLink(target: self, selector: #selector(step))
        link.preferredFrameRateRange = CAFrameRateRange(minimum: 60, maximum: 120, preferred: 120)
        link.add(to: .main, forMode: .common)
        displayLink = link
    }

    func cancel() {
        displayLink?.invalidate()
        displayLink = nil
        reader?.setDirectLineY?(nil, false)
        scrollView = nil
        reader = nil
        targetLine = nil
        viewportFraction = nil
        onComplete = nil
    }

    @objc private func step() {
        guard let scrollView, let reader else {
            cancel()
            return
        }
        if let targetLine, let liveLineY = reader.y(of: targetLine) {
            targetLineY = liveLineY
            if let viewportFraction {
                let targetY = ReaderCoordinator.scrollTargetY(
                    forLineY: liveLineY,
                    viewportHeight: reader.viewportHeight(),
                    viewportFraction: viewportFraction
                )
                targetOffsetY = ReaderCoordinator.clampedContentOffsetY(
                    forTargetY: targetY,
                    contentHeight: scrollView.contentSize.height,
                    viewportHeight: scrollView.bounds.height,
                    topInset: scrollView.adjustedContentInset.top,
                    bottomInset: scrollView.adjustedContentInset.bottom
                )
            }
        }
        let elapsed = CACurrentMediaTime() - startTime
        let progress = min(max(elapsed / duration, 0), 1)
        let easedValue: Double
        if usesEaseInOut {
            easedValue = progress < 0.5
                ? 4 * progress * progress * progress
                : 1 - pow(-2 * progress + 2, 3) / 2
        } else {
            easedValue = 1 - pow(1 - progress, 3)
        }
        let eased = CGFloat(easedValue)
        let nextOffsetY = startOffsetY + (targetOffsetY - startOffsetY) * eased
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        scrollView.setContentOffset(
            CGPoint(x: scrollView.contentOffset.x, y: nextOffsetY),
            animated: false
        )
        if let startLineY, let targetLineY {
            if progress < 1 {
                let nextLineY = startLineY + (targetLineY - startLineY) * eased
                reader.setDirectLineY?(nextLineY, true)
            } else {
                reader.setDirectLineY?(nil, false)
            }
        }
        CATransaction.commit()
        if progress >= 1 {
            let completion = onComplete
            displayLink?.invalidate()
            displayLink = nil
            self.scrollView = nil
            self.reader = nil
            self.targetLine = nil
            self.viewportFraction = nil
            self.onComplete = nil
            completion?()
        }
    }
}
