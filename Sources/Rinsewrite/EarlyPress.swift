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
        /// The same, but you had moved on already: no need to beep.
        case forgotten
    }

    /// A few seconds are normal. Longer, and you've stopped waiting for it.
    var limit: TimeInterval = 15
    /// Until macOS has counted the shortcut itself; repeats of a held key aren't counted.
    /// A click right after it has to be noticed: it may be in another field.
    var settleTime: TimeInterval = 0.03

    private var waiting: (app: pid_t?, presses: [UInt32]?, then: (Outcome) -> Void)?
    private var deadline: DispatchWorkItem?

    var isWaiting: Bool { waiting != nil }
    /// The shortcut itself has been counted.
    var isSettled: Bool { waiting?.presses != nil }

    /// Pressed again, it starts over.
    func wait(then: @escaping (Outcome) -> Void) {
        deadline?.cancel()
        waiting = (TextReplacer.frontApp, nil, then)
        let work = DispatchWorkItem { [weak self] in self?.giveUp() }
        deadline = work
        DispatchQueue.main.asyncAfter(deadline: .now() + limit, execute: work)
        DispatchQueue.main.asyncAfter(deadline: .now() + settleTime) { [weak self] in
            // Not for a later press, which has its own.
            if self?.deadline === work { self?.waiting?.presses = TextReplacer.presses() }
        }
    }

    func engineChanged(to state: EngineClient.State) {
        guard isWaiting else { return }
        switch state {
        case .starting: break
        case .ready, .unloaded:
            end(hasMovedOn ? .movedOn : .rinse)
        case .notInstalled, .failed: giveUp()
        }
    }

    private var hasMovedOn: Bool {
        guard let waiting else { return false }
        return waiting.app != TextReplacer.frontApp || waiting.presses.map { $0 != TextReplacer.presses() } ?? false
    }

    /// Drops any pending wait without firing its callback.
    func cancel() {
        deadline?.cancel()
        deadline = nil
        waiting = nil
    }

    private func giveUp() { end(hasMovedOn ? .forgotten : .gaveUp) }

    private func end(_ outcome: Outcome) {
        deadline?.cancel()
        deadline = nil
        let then = waiting?.then
        waiting = nil
        then?(outcome)
    }
}
