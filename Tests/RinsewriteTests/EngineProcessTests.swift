import XCTest
@testable import Rinsewrite

/// Recovering from an engine that failed or got stuck, and engine/main.py
/// itself with stand-ins for the model. Everything lives in a temporary
/// folder; the real Application Support folder is never read or written.
final class EngineProcessTests: XCTestCase {
    private var directory: URL!
    private var client: EngineClient!
    private let variables = ["RINSEWRITE_PYTHON", "RINSEWRITE_ENGINE", "RINSEWRITE_LOG", "RINSEWRITE_SUPPORT"]

    override func setUpWithError() throws {
        directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        setenv("RINSEWRITE_PYTHON", "/bin/sh", 1)
        setenv("RINSEWRITE_ENGINE", file("engine.sh").path, 1)
        setenv("RINSEWRITE_LOG", file("log").path, 1)
        setenv("RINSEWRITE_SUPPORT", directory.path, 1)
        client = EngineClient()
    }

    override func tearDownWithError() throws {
        client.stop()
        for name in variables { unsetenv(name) }
        try FileManager.default.removeItem(at: directory)
    }

    private func file(_ name: String) -> URL { directory.appendingPathComponent(name) }

    private func write(_ text: String, to name: String) throws {
        try text.write(to: file(name), atomically: true, encoding: .utf8)
    }

    /// Fulfilled the first time the engine's state passes `test`.
    private func state(_ description: String, _ test: @escaping (EngineClient.State) -> Bool) -> XCTestExpectation {
        let reached = expectation(description: description)
        reached.assertForOverFulfill = false
        client.onStateChange = { if test($0) { reached.fulfill() } }
        return reached
    }

    private static func isFailed(_ state: EngineClient.State) -> Bool {
        if case .failed = state { return true }
        return false
    }

    func testTryAgainStartsAFailedEngine() throws {
        try write("""
        if [ -e "$(dirname "$0")/fixed" ]; then echo '{"event": "ready"}'; read line; exit; fi
        echo '{"event": "fatal", "error": "No model"}'
        exit 1
        """, to: "engine.sh")
        let failed = state("failed", Self.isFailed)
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [failed], timeout: 10)

        try write("", to: "fixed")
        try write("why it failed\n", to: "log")
        let ready = state("ready") { $0 == .ready }
        client.restart()
        wait(for: [ready], timeout: 10)
        XCTAssertEqual(try String(contentsOf: file("log")), "why it failed\n")
    }

    /// These may be read once the engine runs again, so they say what happened, not what is.
    func testWhyARinseFailed() throws {
        try write("""
        echo '{"event": "ready"}'
        read line
        """, to: "engine.sh") // stops at the first rinse
        client.restartDelay = { _ in 60 }
        func reason() -> String? {
            let failed = expectation(description: "failed")
            var reason: String?
            client.rinse("teh", grammar: 0.5, humanize: 0.5) {
                if case .failure(let error) = $0 { reason = error.localizedDescription }
                failed.fulfill()
            }
            wait(for: [failed], timeout: 10)
            return reason
        }
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)

        let loading = state("loading") { $0 == .starting }
        XCTAssertEqual(reason(), "The engine stopped, so nothing was changed. Try again")
        wait(for: [loading], timeout: 10)

        try write("exec sleep 60", to: "engine.sh")
        client.restart()
        XCTAssertEqual(reason(), "The engine was still loading, so nothing was changed. Try again")
    }

    /// A crash moves straight to `.starting` during backoff so early presses queue instead of failing.
    func testCrashMovesToStartingImmediatelyDuringBackoff() throws {
        try write("""
        echo '{"event": "ready"}'
        read line
        exit 1
        """, to: "engine.sh")
        client.restartDelay = { _ in 60 }
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)

        let starting = state("starting during backoff") { $0 == .starting }
        let failed = expectation(description: "rinse failed")
        client.rinse("teh", grammar: 0.5, humanize: 0.5) { _ in failed.fulfill() }
        wait(for: [failed, starting], timeout: 10)
        XCTAssertEqual(client.state, .starting)
    }

    /// A `warmed` event when already `.ready` must not republish `.ready` and close an open menu.
    func testWarmedEventDoesNotRepublishReadyState() throws {
        try write("""
        echo '{"event": "ready"}'
        read line
        echo '{"event": "warmed"}'
        read line
        echo '{"id": 1, "text": "ok"}'
        read line
        """, to: "engine.sh")
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)

        var changes: [EngineClient.State] = []
        client.onStateChange = { changes.append($0) }
        client.warm(grammar: 0.25, humanize: 0.5)
        let answered = expectation(description: "answered")
        client.rinse("x", grammar: 0.25, humanize: 0.5) {
            XCTAssertEqual(try? $0.get().text, "ok")
            answered.fulfill()
        }
        wait(for: [answered], timeout: 10)
        XCTAssertEqual(changes, [])
    }

    func testAnEngineThatNeverFinishesLoadingFails() throws {
        try write("exec sleep 60", to: "engine.sh")
        client.loadTimeout = 0.5
        let failed = state("failed", Self.isFailed)
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [failed], timeout: 5)
        let restarted = state("starting again") { $0 == .starting }
        restarted.isInverted = true
        wait(for: [restarted], timeout: 1.5)
    }

    /// The first engine answers its end with an error, after the second has started.
    func testAnEngineThatWasReplacedIsIgnored() throws {
        try write("""
        if [ -e "$(dirname "$0")/second" ]; then echo '{"event": "ready"}'; read line; exit; fi
        touch "$(dirname "$0")/second"
        trap 'sleep 0.3; echo "{\\"event\\": \\"fatal\\"}"; touch "$(dirname "$0")/ended"; exit' TERM
        echo '{"event": "ready"}'
        while :; do sleep 0.05; done
        """, to: "engine.sh")
        let first = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [first], timeout: 10)

        let failed = state("failed", Self.isFailed)
        failed.isInverted = true
        client.restart()
        wait(for: [failed], timeout: 1.5)
        let endedEnd = Date().addingTimeInterval(5)
        while !FileManager.default.fileExists(atPath: file("ended").path), Date() < endedEnd {
            RunLoop.main.run(until: Date().addingTimeInterval(0.05))
        }
        XCTAssertTrue(FileManager.default.fileExists(atPath: file("ended").path))
        XCTAssertEqual(client.state, .ready)
    }

    /// An engine that stops reading: the pipe fills and the write waits, which
    /// used to hold up everything else the client does, `pid` on the main
    /// thread included, for good.
    func testFullPipeHoldsNothingUp() throws {
        try write("""
        echo '{"event": "ready"}'
        exec sleep 60
        """, to: "engine.sh")
        client.timeout = { _ in 0.5 }
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)

        let failed = expectation(description: "the rinse failed")
        let restarted = state("ready again") { $0 == .ready }
        // Far more than a pipe holds.
        client.rinse(String(repeating: "word ", count: 200_000), grammar: 0.5, humanize: 0.5) { result in
            if case .failure = result { failed.fulfill() }
        }
        let asked = Date()
        XCTAssertNotNil(client.pid)
        XCTAssertLessThan(Date().timeIntervalSince(asked), 0.3)
        wait(for: [failed, restarted], timeout: 10)
    }

    /// One that's stuck may not hear the request to end, as Python doesn't while the model's code
    /// waits for the graphics chip. A full pipe to it would hold up the next one too.
    func testAnEngineThatWontEndIsMadeTo() throws {
        try write("""
        if [ -e "$(dirname "$0")/second" ]; then echo '{"event": "ready"}'; read line; echo '{"id": 2, "text": "ok"}'; read line; exit; fi
        touch "$(dirname "$0")/second"
        trap '' TERM
        echo '{"event": "ready"}'
        exec sleep 60
        """, to: "engine.sh")
        client.timeout = { _ in 0.5 }
        client.endTime = 0.3
        client.restartDelay = { _ in 0.05 }
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)
        let stuck = try XCTUnwrap(client.pid)

        let failed = expectation(description: "the rinse failed"), again = state("ready again") { $0 == .ready }
        client.rinse(String(repeating: "word ", count: 200_000), grammar: 0.5, humanize: 0.5) { result in
            if case .failure = result { failed.fulfill() }
        }
        wait(for: [failed, again], timeout: 10)
        XCTAssertNotEqual(client.pid, stuck)
        client.timeout = { _ in 10 }
        XCTAssertEqual(rinse(), "ok")
    }

    /// Try Again came first, and its engine failed for good: the restart that was still to come
    /// would hide why.
    func testARestartThatCameTooLateIsLeftOut() throws {
        try write("""
        echo x >> "$(dirname "$0")/starts"
        if [ $(grep -c x "$(dirname "$0")/starts") = 1 ]; then exit 1; fi
        echo '{"event": "fatal", "error": "No model"}'; exit 1
        """, to: "engine.sh")
        let crashed = expectation(description: "crashed")
        client.restartDelay = { _ in crashed.fulfill(); return 1 }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [crashed], timeout: 10)
        let failed = state("failed", Self.isFailed)
        client.restart()
        wait(for: [failed], timeout: 10)
        let waited = expectation(description: "a moment")
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { waited.fulfill() }
        wait(for: [waited], timeout: 10)
        XCTAssertEqual(client.state, .failed("No model"))
        XCTAssertEqual(starts, 2)
    }

    /// How often engine.sh was started, if it notes that down.
    private var starts: Int { ((try? String(contentsOf: file("starts"))) ?? "").split(separator: "\n").count }

    /// It loads and crashes, again and again.
    func testAnEngineThatKeepsCrashingIsGivenUp() throws {
        try write("""
        echo x >> "$(dirname "$0")/starts"
        echo '{"event": "ready"}'
        exit 1
        """, to: "engine.sh")
        client.restartDelay = { _ in 0.05 }
        let failed = state("failed", Self.isFailed)
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [failed], timeout: 10)
        XCTAssertEqual(starts, 6)
    }

    private func rinse() -> String? {
        let answered = expectation(description: "answered")
        var text: String?
        client.rinse("x", grammar: 0.5, humanize: 0.5) {
            text = try? $0.get().text
            answered.fulfill()
        }
        wait(for: [answered], timeout: 10)
        return text
    }

    /// One that crashes now and then, but works in between.
    func testAnEngineThatWorksInBetweenIsKept() throws {
        try write("""
        echo x >> "$(dirname "$0")/starts"; n=$(grep -c x "$(dirname "$0")/starts")
        echo '{"event": "ready"}'; read line
        echo "{\\"id\\": $n, \\"text\\": \\"ok\\"}"; exit 1
        """, to: "engine.sh")
        client.restartDelay = { _ in 0.05 }
        for round in 1...8 {
            let ready = state("ready") { $0 == .ready }
            if round == 1 { client.start(grammar: 0.5, humanize: 0.5) }
            wait(for: [ready], timeout: 10)
            XCTAssertEqual(rinse(), "ok")
        }
    }

    func testQuittingBeforeARestartEndsIt() throws {
        try write("""
        echo x >> "$(dirname "$0")/starts"
        exit 1
        """, to: "engine.sh")
        client.restartDelay = { [unowned self] _ in
            DispatchQueue.main.async { self.client.stop() }
            return 1.5
        }
        client.start(grammar: 0.5, humanize: 0.5)
        let waited = expectation(description: "a moment")
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { waited.fulfill() }
        wait(for: [waited], timeout: 10)
        XCTAssertEqual(starts, 1)
    }

    /// Something it started keeps its output open: the rinse fails soon, and one engine takes over.
    func testAnEngineThatLeavesAHelperBehind() throws {
        try write("""
        echo x >> "$(dirname "$0")/starts"; echo '{"event": "ready"}'
        if [ $(grep -c x "$(dirname "$0")/starts") = 2 ]; then read line; echo '{"id": 2, "text": "ok"}'; read line; exit; fi
        sleep 3 & read line; exit 1
        """, to: "engine.sh")
        client.restartDelay = { _ in 0.05 }
        let ready = state("ready") { $0 == .ready }
        client.start(grammar: 0.5, humanize: 0.5)
        wait(for: [ready], timeout: 10)
        let again = state("ready again") { $0 == .ready }
        XCTAssertNil(rinse())
        wait(for: [again], timeout: 10)
        XCTAssertEqual(rinse(), "ok")
        XCTAssertEqual(starts, 2)
    }

    /// What an engine writes just before its end may be read after it.
    func testLastWordsCount() throws {
        client.restartDelay = { _ in 0.05 }
        for round in 1...20 {
            try write("""
            echo x >> "$(dirname "$0")/starts"
            echo '{"event": "ready"}'; read line
            echo '{"id": \(round), "text": "ok"}'; echo '{"event": "fatal", "error": "No model"}'; exit 1
            """, to: "engine.sh")
            let ready = state("ready") { $0 == .ready }
            if round == 1 { client.start(grammar: 0.5, humanize: 0.5) } else { client.restart() }
            wait(for: [ready], timeout: 10)
            let answered = expectation(description: "answered"), failed = state("failed", Self.isFailed)
            client.rinse("x", grammar: 0.5, humanize: 0.5) {
                XCTAssertEqual(try? $0.get().text, "ok")
                answered.fulfill()
            }
            wait(for: [answered, failed], timeout: 10)
        }
        let restarted = state("starting again") { $0 == .starting }
        restarted.isInverted = true
        wait(for: [restarted], timeout: 0.3)
        XCTAssertEqual(starts, 20)
    }

    // MARK: main.py

    /// Runs the real engine/main.py with these files next to it, on the Python
    /// that comes with Apple's developer tools.
    private func startMain(requirements: String, engine: String) throws {
        let python = "/usr/bin/python3"
        try XCTSkipUnless(FileManager.default.isExecutableFile(atPath: python), "no \(python)")
        let main = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("engine/main.py")
        try FileManager.default.copyItem(at: main, to: file("main.py"))
        try write(requirements, to: "requirements.txt")
        try write(engine, to: "engine.py")
        try write("def forget(): pass\n", to: "prompts.py")
        setenv("RINSEWRITE_PYTHON", python, 1)
        setenv("RINSEWRITE_ENGINE", file("main.py").path, 1)
        client.start(grammar: 0.5, humanize: 0.5)
    }

    private let standIn = """
    class Engine:
        loaded = True
        def warm(self, g, h): pass
        def correct(self, text, g, h, words=()):
            if text != "warm up": raise ValueError("bad input: " + text)
            return {"text": text}
    """

    func testOutdatedPackagesAskForTheInstaller() throws {
        XCTAssertFalse(EngineClient.isOutdated)
        let asked = state("not installed") { $0 == .notInstalled }
        try startMain(requirements: "rinsewrite-no-such-package==1.0\n", engine: standIn)
        wait(for: [asked], timeout: 20)
        XCTAssertTrue(EngineClient.isOutdated)
        XCTAssertFalse(EngineClient.isInstalled)
        XCTAssertEqual(Status.notInstalled.title, "Engine needs an update")
    }

    func testAMissingModelAsksForTheInstaller() throws {
        let asked = state("not installed") { $0 == .notInstalled }
        try startMain(requirements: "", engine: """
        class ModelMissing(Exception): pass
        def Engine(): raise ModelMissing("the model isn't on this Mac")
        """)
        wait(for: [asked], timeout: 20)
        XCTAssertFalse(EngineClient.isInstalled)
    }

    func testUnpinnedPackagesAreNotChecked() throws {
        let ready = state("ready") { $0 == .ready }
        try startMain(requirements: "rinsewrite-no-such-package\n", engine: standIn)
        wait(for: [ready], timeout: 20)
    }

    /// The README says typed text isn't kept, and the log is a file.
    func testAnErrorsMessageStaysOutOfTheLog() throws {
        let ready = state("ready") { $0 == .ready }
        try startMain(requirements: "", engine: standIn)
        wait(for: [ready], timeout: 20)

        let failed = expectation(description: "the rinse failed")
        client.rinse("my secret", grammar: 0.5, humanize: 0.5) { result in
            if case .failure = result { failed.fulfill() }
        }
        wait(for: [failed], timeout: 10)
        let log = try String(contentsOf: file("log"))
        XCTAssertTrue(log.contains("ValueError"), log)
        XCTAssertTrue(log.contains("engine.py"), log)
        XCTAssertFalse(log.contains("secret"), log)
    }
}
