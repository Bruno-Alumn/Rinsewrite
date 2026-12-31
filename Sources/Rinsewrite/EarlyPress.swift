import Foundation

/// The shortcut, pressed while the model is still loading: the rinse starts
/// once it's there. Nothing is copied before that, and if you've typed,
/// clicked or changed apps since, nothing is rinsed.
@MainActor
final class EarlyPress {
    enum Outcome {
        case rinse
        /// The model is ready, but you've moved on.
        case movedOn
        /// It took too long, or the engine failed.
        case gaveUp
    }

    /// A few seconds are normal. Longer, and you've stopped waiting for it.
    var limit: TimeInterval = 15
    /// Holding the shortcut down repeats it, and those presses are still part of it.
    var settleTime: TimeInterval = 0.5

    private var waiting: (app: pid_t?, presses: [UInt32]?, then: (Outcome) -> Void)?
    private var deadline: DispatchWorkItem?

    var isWaiting: Bool { waiting != nil }

    /// Pressed again, it starts over.
    func wait(then: @escaping (Outcome) -> Void) {
        deadline?.cancel()
        waiting = (TextReplacer.frontApp, nil, then)
        let work = DispatchWorkItem { [weak self] in self?.end(.gaveUp) }
        deadline = work
        DispatchQueue.main.asyncAfter(deadline: .now() + limit, execute: work)
        DispatchQueue.main.asyncAfter(deadline: .now() + settleTime) { [weak self] in
            // Not for a later press, which has its own.
            if self?.deadline === work { self?.waiting?.presses = TextReplacer.presses() }
        }
    }

    func engineChanged(to state: EngineClient.State) {
        guard let waiting else { return }
        switch state {
        case .starting: break
        case .ready, .unloaded:
            let isUntouched = waiting.presses.map { $0 == TextReplacer.presses() } ?? true
            end(isUntouched && waiting.app == TextReplacer.frontApp ? .rinse : .movedOn)
        case .notInstalled, .failed: end(.gaveUp)
        }
    }

    private func end(_ outcome: Outcome) {
        deadline?.cancel()
        deadline = nil
        let then = waiting?.then
        waiting = nil
        then?(outcome)
    }
}
