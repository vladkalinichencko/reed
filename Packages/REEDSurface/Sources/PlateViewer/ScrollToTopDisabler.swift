#if canImport(UIKit)
import SwiftUI
import UIKit

public struct ScrollToTopDisabler: UIViewRepresentable {
    public let disablesScrollToTop: Bool
    public let onScrollViewReady: ((UIScrollView) -> Void)?
    public let onBottomOverscrollChange: ((CGFloat) -> Void)?

    public init(
        disablesScrollToTop: Bool,
        onScrollViewReady: ((UIScrollView) -> Void)?,
        onBottomOverscrollChange: ((CGFloat) -> Void)?
    ) {
        self.disablesScrollToTop = disablesScrollToTop
        self.onScrollViewReady = onScrollViewReady
        self.onBottomOverscrollChange = onBottomOverscrollChange
    }

    public func makeUIView(context: Context) -> DisablerView {
        DisablerView()
    }

    public func updateUIView(_ uiView: DisablerView, context: Context) {
        uiView.disablesScrollToTop = disablesScrollToTop
        uiView.onScrollViewReady = onScrollViewReady
        uiView.onBottomOverscrollChange = onBottomOverscrollChange
        uiView.configureScrollView()
    }

    public final class DisablerView: UIView {
        var disablesScrollToTop = false
        var onScrollViewReady: ((UIScrollView) -> Void)?
        var onBottomOverscrollChange: ((CGFloat) -> Void)? {
            didSet {
                updateOverscrollObservation()
            }
        }
        private weak var configuredScrollView: UIScrollView?
        private var offsetObservation: NSKeyValueObservation?
        private var contentSizeObservation: NSKeyValueObservation?
        private var lastOverscroll: CGFloat = 0

        public override func didMoveToWindow() {
            super.didMoveToWindow()
            configureScrollView()
        }

        public override func didMoveToSuperview() {
            super.didMoveToSuperview()
            configureScrollView()
        }

        public override func layoutSubviews() {
            super.layoutSubviews()
            configureScrollView()
        }

        func configureScrollView() {
            var ancestor = superview
            while let current = ancestor {
                if let scrollView = current as? UIScrollView {
                    if disablesScrollToTop {
                        scrollView.scrollsToTop = false
                    }
                    if configuredScrollView !== scrollView {
                        configuredScrollView = scrollView
                        offsetObservation?.invalidate()
                        offsetObservation = nil
                        contentSizeObservation?.invalidate()
                        contentSizeObservation = nil
                        lastOverscroll = 0
                        onScrollViewReady?(scrollView)
                        updateOverscrollObservation()
                    }
                    return
                }
                ancestor = current.superview
            }
        }

        private func updateOverscrollObservation() {
            guard onBottomOverscrollChange != nil, let scrollView = configuredScrollView else {
                offsetObservation?.invalidate()
                offsetObservation = nil
                contentSizeObservation?.invalidate()
                contentSizeObservation = nil
                return
            }
            guard offsetObservation == nil else {
                return
            }
            offsetObservation = scrollView.observe(\.contentOffset, options: [.new]) { [weak self] activeScroll, _ in
                MainActor.assumeIsolated {
                    self?.emitOverscroll(for: activeScroll)
                }
            }
            contentSizeObservation = scrollView.observe(\.contentSize, options: [.new]) { [weak self] activeScroll, _ in
                MainActor.assumeIsolated {
                    self?.emitOverscroll(for: activeScroll)
                }
            }
        }

        private func emitOverscroll(for activeScroll: UIScrollView) {
            guard let callback = onBottomOverscrollChange else {
                return
            }
            let overscroll = scrollViewBottomOverscroll(
                contentOffsetY: activeScroll.contentOffset.y,
                contentHeight: activeScroll.contentSize.height,
                boundsHeight: activeScroll.bounds.height,
                topInset: activeScroll.adjustedContentInset.top,
                bottomInset: activeScroll.adjustedContentInset.bottom
            )
            if abs(overscroll - lastOverscroll) >= 0.25 || (overscroll == 0 && lastOverscroll != 0) {
                lastOverscroll = overscroll
                callback(overscroll)
            }
        }
    }
}
#endif
