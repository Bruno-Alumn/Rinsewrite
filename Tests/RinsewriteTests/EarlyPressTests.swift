import AppKit
import XCTest
@testable import Rinsewrite

/// The shortcut pressed while the model loads, with made-up apps and presses.
@MainActor
final class EarlyPressTests: XCTestCase {
    private var press: EarlyPress!
    private var outcomes: [EarlyPress.Outcome] = []
    private var count: UInt32 = 0
    private var app: pid_t = 1
    private var real: (() -> [UInt32], () -> pid_t?)!

    override func setUp() async throws {
        real = (TextReplacer.presses, TextReplacer.frontProcess)
        press = EarlyPress()
        outcomes = []
        TextReplacer.presses = { [unowned self] in [count] }
        TextReplacer.frontProcess = { [unowned self] in app }
        press.wait { [unowned self] in outcomes.append($0) }
    }

    override func tearDown() async throws {
        press = nil
        (TextReplacer.presses, TextReplacer.frontProcess) = real
    }

    private func pause(_ time: TimeInterval) { RunLoop.main.run(until: Date().addingTimeInterval(time)) }

    func testItRinsesOnceTheModelIsReady() {
        count += 1 // the shortcut itself, counted a moment later
        pause(0.1)
        press.engineChanged(to: .starting) // a crash, and another start
        XCTAssertTrue(press.isWaiting)
        press.engineChanged(to: .ready)
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.rinse])
        XCTAssertFalse(press.isWaiting)
    }

    func testNotAfterYouTyped() {
        pause(0.1)
        count += 1
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.movedOn])
    }

    /// A click that soon may be in another field of the same app.
    func testNotAfterAClickRightAway() {
        press = EarlyPress() // with its own times
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.2)
        count += 1
        pause(0.2)
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.movedOn])
    }

    func testNotInAnotherApp() {
        app = 2
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.movedOn])
    }

    func testAnEngineThatFailsEndsTheWait() {
        for state in [EngineClient.State.failed("no"), .notInstalled] {
            outcomes = []
            press.wait { [unowned self] in outcomes.append($0) }
            press.engineChanged(to: state)
            XCTAssertEqual(outcomes, [.gaveUp])
        }
    }

    func testAModelWhoseMemoryWasFreedIsReady() {
        press.engineChanged(to: .unloaded)
        XCTAssertEqual(outcomes, [.rinse])
    }

    /// No beep for a rinse you've stopped waiting for.
    func testItEndsQuietlyAfterYouMovedOn() {
        press.limit = 1
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.2)
        count += 1
        pause(1.5)
        XCTAssertEqual(outcomes, [.forgotten])
    }

    /// Pressed again, only the second one counts, with its own time and presses.
    func testPressingAgainStartsOver() {
        press.limit = 1.5
        press.settleTime = 0.6
        press.wait { [unowned self] _ in outcomes.append(.gaveUp) }
        pause(0.8)
        count += 1
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.1)
        count += 1 // still the shortcut
        pause(0.9) // the first one's limit has passed
        XCTAssertEqual(outcomes, [])
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.rinse])
    }

    /// An earlier wait's limit doesn't end the next one.
    func testALimitEndsWithItsWait() {
        press.limit = 0.5
        press.wait { _ in }
        press.engineChanged(to: .ready)
        press.limit = 10
        press.wait { [unowned self] in outcomes.append($0) }
        pause(1)
        XCTAssertTrue(press.isWaiting)
        XCTAssertEqual(outcomes, [])
    }

    func testItGivesUp() {
        press.limit = 0.1
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.2)
        XCTAssertEqual(outcomes, [.gaveUp])
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.gaveUp])
    }

    func testCancelDropsPendingWaitWithoutCallback() {
        press.limit = 0.15
        press.wait { [unowned self] in outcomes.append($0) }
        XCTAssertTrue(press.isWaiting)
        press.cancel()
        XCTAssertFalse(press.isWaiting)
        pause(0.25)
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [])
    }

    func testEngineFailureAfterMovingOnEndsAsForgotten() {
        for failure in [EngineClient.State.failed("no"), .notInstalled] {
            outcomes = []
            press.wait { [unowned self] in outcomes.append($0) }
            app = 2
            press.engineChanged(to: failure)
            XCTAssertEqual(outcomes, [.forgotten])
            app = 1
        }
    }

    /// After a crash the engine starts again, and only what says so stays.
    func testANoteEndsWhenTheEngineStartsAgain() throws {
        let suite = FileManager.default.temporaryDirectory.appendingPathComponent("EarlyPressTests-\(UUID().uuidString)").path
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defaults.set(true, forKey: "migratedFromTextFix")
        let state = AppState(defaults: defaults, engine: EngineClient(), beep: {})
        defer {
            state.shutDown()
            defaults.removePersistentDomain(forName: suite)
            try? FileManager.default.removeItem(atPath: suite + ".plist")
        }
        state.showForSnapshot(.ready, isTrusted: true)
        state.show("Rinsed")
        state.showForSnapshot(.starting, isTrusted: true)
        XCTAssertEqual(state.status, .loading())
        state.showForSnapshot(.ready, isTrusted: true)
        XCTAssertEqual(state.status, .ready(note: nil))
        // Another problem is old news, and would hide that the model loads.
        state.show("Nothing selected", isProblem: true)
        state.showForSnapshot(.starting, isTrusted: true)
        XCTAssertEqual(state.status, .loading())
        XCTAssertFalse(state.noteIsProblem)
        // Why the rinse failed stays after a crash, for as long as any note.
        for before in [EngineClient.State.ready, .unloaded] {
            state.showForSnapshot(before, isTrusted: true)
            state.show("The engine stopped", isProblem: true, isAboutEngine: true)
            state.showForSnapshot(.starting, isTrusted: true)
            XCTAssertEqual(state.status, .loading(note: "The engine stopped"))
            state.showForSnapshot(.ready, isTrusted: true)
            XCTAssertEqual(state.status, .ready(note: "The engine stopped", isProblem: true))
        }
        // Nor does another problem stay that came after that one.
        state.show("The engine stopped", isProblem: true, isAboutEngine: true)
        state.show("Nothing selected", isProblem: true)
        state.showForSnapshot(.starting, isTrusted: true)
        XCTAssertEqual(state.status, .loading())
        // Not after Try Again.
        state.showForSnapshot(.failed("The engine keeps stopping."), isTrusted: true)
        state.show("The engine stopped", isProblem: true, isAboutEngine: true)
        state.showForSnapshot(.starting, isTrusted: true)
        XCTAssertEqual(state.status, .loading())
        XCTAssertFalse(state.noteIsProblem) // the "!" in the menu bar
        // "The model is ready now" would be wrong while it loads.
        state.show("ready now")
        XCTAssertEqual(state.status, .loading())
        // Why an early press can't wait stays, also once the model is ready.
        state.showForSnapshot(.starting, isTrusted: true)
        state.show("early", isProblem: true)
        XCTAssertEqual(state.status, .loading(note: "early"))
        state.showForSnapshot(.ready, isTrusted: true)
        XCTAssertEqual(state.status, .ready(note: "early", isProblem: true))
    }
}
