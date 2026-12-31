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
        press.settleTime = 0.05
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
        count += 1 // the shortcut held down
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

    func testNotInAnotherApp() {
        app = 2
        press.engineChanged(to: .ready)
        XCTAssertEqual(outcomes, [.movedOn])
    }

    func testAnEngineThatFailsEndsTheWait() {
        press.engineChanged(to: .failed("no"))
        XCTAssertEqual(outcomes, [.gaveUp])
    }

    /// Also after a second press, which starts over.
    func testItGivesUp() {
        press.limit = 0.2
        pause(0.1)
        count += 1
        var again: [EarlyPress.Outcome] = []
        press.wait { again.append($0) }
        pause(0.1)
        XCTAssertTrue(press.isWaiting)
        pause(0.3)
        XCTAssertEqual(again, [.gaveUp])
        XCTAssertEqual(outcomes, [])
        press.engineChanged(to: .ready)
        XCTAssertEqual(again, [.gaveUp])
    }
}
