import XCTest
@testable import Rinsewrite

/// Editing the text in Try It while it's being rinsed, with an engine that answers when told.
@MainActor
final class TryItTests: XCTestCase {
    private var asked: [(text: String, answer: (Result<String, Error>) -> Void)] = []

    /// What VoiceOver says.
    private var said: [String] = []

    private func tryIt() -> TryIt {
        let tryIt = TryIt(canRinse: { true }, rinse: { [unowned self] in asked.append(($0, $1)) })
        tryIt.announce = { [unowned self] in said.append($0) }
        return tryIt
    }

    func testVoiceOverSaysTheResult() {
        let tryIt = tryIt()
        let answers: [Result<String, Error>] = [.success("Helo"), .success("helo"), .failure(EngineClient.EngineError(message: "It stopped"))]
        for answer in answers {
            tryIt.text = "helo"
            tryIt.run()
            asked.last?.answer(answer)
        }
        XCTAssertEqual(said, ["Helo", "Nothing to change", "It stopped."])
    }

    func testARinse() {
        let tryIt = tryIt()
        tryIt.run()
        tryIt.text = "  "
        tryIt.run()
        XCTAssertEqual(asked.count, 0)
        tryIt.text = "helo"
        tryIt.run()
        tryIt.run() // one at a time
        XCTAssertEqual(asked.map(\.text), ["helo"])
        XCTAssertTrue(tryIt.busy)
        asked[0].answer(.success("Hello."))
        XCTAssertFalse(tryIt.busy)
        XCTAssertEqual(tryIt.outcome, .rinsed("Hello."))
        tryIt.changed() // a slider
        XCTAssertNil(tryIt.outcome)
        XCTAssertEqual(asked.count, 1)
    }

    /// It ends the rinse, and nothing half typed is sent: you press Return when you're done.
    func testAnEditEndsTheRinse() {
        let tryIt = tryIt()
        tryIt.text = "a"
        tryIt.run()
        tryIt.text = "ab"
        XCTAssertFalse(tryIt.busy)
        XCTAssertTrue(tryIt.canRun)
        tryIt.text = "abc"
        tryIt.run()
        asked[0].answer(.success("A")) // for a text that's gone
        XCTAssertNil(tryIt.outcome)
        XCTAssertEqual(said, [])
        XCTAssertTrue(tryIt.busy)
        XCTAssertEqual(asked.map(\.text), ["a", "abc"])
        asked[1].answer(.success("Abc."))
        XCTAssertEqual(tryIt.outcome, .rinsed("Abc."))
    }
}
