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
        press.limit = 0.2
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.1)
        count += 1
        pause(0.2)
        XCTAssertEqual(outcomes, [.forgotten])
    }

    /// Pressed again, only the second one counts, with its own time and presses.
    func testPressingAgainStartsOver() {
        press.limit = 0.3
        press.settleTime = 0.15
        press.wait { [unowned self] _ in outcomes.append(.gaveUp) }
        pause(0.1)
        count += 1
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.1) // the first one's settle time has passed
        count += 1 // still the shortcut
        pause(0.15) // and its limit
        XCTAssertEqual(outcomes, [])
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.rinse])
    }

    /// An earlier wait's limit doesn't end the next one.
    func testALimitEndsWithItsWait() {
        press.limit = 0.2
        press.wait { _ in }
        press.engineChanged(to: .ready)
        press.limit = 5
        press.wait { [unowned self] in outcomes.append($0) }
        pause(0.3)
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
}
