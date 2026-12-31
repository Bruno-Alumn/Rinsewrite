import XCTest
@testable import Rinsewrite

/// Editing the text in Try It while it's being rinsed, with an engine that answers when told.
@MainActor
final class TryItTests: XCTestCase {
    private var asked: [(text: String, answer: (Result<String, Error>) -> Void)] = []

    private func tryIt() -> TryIt {
        let tryIt = TryIt(canRinse: { true }, rinse: { [unowned self] in asked.append(($0, $1)) })
        tryIt.quietTime = 1 // GitHub's Macs may take a while between two steps
        return tryIt
    }

    private func pause(_ time: TimeInterval) { RunLoop.main.run(until: Date().addingTimeInterval(time)) }

    func testAnEditRinsesAgainOnceYouStopTyping() {
        let tryIt = tryIt()
        tryIt.text = "a"
        tryIt.run()
        tryIt.text = "ab"
        asked[0].answer(.success("A"))
        XCTAssertNil(tryIt.outcome)
        for letter in "cdef" {
            pause(0.03)
            tryIt.text.append(letter)
        }
        XCTAssertEqual(asked.count, 1)
        XCTAssertTrue(tryIt.busy)
        pause(1.5)
        XCTAssertEqual(asked.map(\.text), ["a", "abcdef"])
        asked[1].answer(.success("Abcdef."))
        XCTAssertEqual(tryIt.outcome, .rinsed("Abcdef."))
        XCTAssertFalse(tryIt.busy)
        tryIt.text = "g" // the result goes, and nothing is rinsed until you ask
        XCTAssertNil(tryIt.outcome)
        pause(1.5)
        XCTAssertEqual(asked.count, 2)
    }

    func testNotForAnEmptyFieldOrAClosedWindow() {
        for isClosed in [false, true] {
            asked = []
            let tryIt = tryIt()
            tryIt.text = "closing"
            tryIt.run()
            tryIt.text = isClosed ? "x" : ""
            if isClosed { tryIt.disappeared() }
            asked[0].answer(.success("Closing"))
            pause(1.5)
            XCTAssertEqual(asked.count, 1)
            XCTAssertFalse(tryIt.busy)
            XCTAssertNil(tryIt.outcome)
        }
    }

    func testClosingTheWindowWhileYouType() {
        let tryIt = tryIt()
        tryIt.text = "a"
        tryIt.run()
        tryIt.text = "ab"
        asked[0].answer(.success("A"))
        tryIt.disappeared()
        pause(1.5)
        XCTAssertEqual(asked.count, 1)
        XCTAssertFalse(tryIt.busy)
    }
}
