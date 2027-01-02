import AppKit
import XCTest
@testable import Rinsewrite

final class ShortcutTests: XCTestCase {
    func testStandardIsOptionSpace() {
        XCTAssertEqual(Shortcut.standard.display, "⌥Space")
        XCTAssertEqual(Shortcut.standard.spoken, "Option Space")
    }

    func testAllowedCombinations() {
        XCTAssertTrue(Shortcut.isAllowed([.option], keyCode: 49))            // ⌥Space
        XCTAssertTrue(Shortcut.isAllowed([.control], keyCode: 15))           // ⌃R
        XCTAssertTrue(Shortcut.isAllowed([.command, .option], keyCode: 15))  // ⌥⌘R
    }

    func testRefusedCombinations() {
        XCTAssertFalse(Shortcut.isAllowed([], keyCode: 15))                  // R while typing
        XCTAssertFalse(Shortcut.isAllowed([.shift], keyCode: 15))            // ⇧R
        XCTAssertFalse(Shortcut.isAllowed([.option], keyCode: 14))           // ⌥E types é
        XCTAssertFalse(Shortcut.isAllowed([.command], keyCode: 8))           // ⌘C
        XCTAssertFalse(Shortcut.isAllowed([.command], keyCode: 49))          // ⌘Space (Spotlight)
        XCTAssertFalse(Shortcut.isAllowed([.shift], keyCode: 49))            // ⇧Space
        XCTAssertFalse(Shortcut.isAllowed([.option, .shift], keyCode: 15))   // ⌥⇧R
        XCTAssertTrue(Shortcut.isAllowed([.option, .shift], keyCode: 49))    // ⌥⇧Space
        XCTAssertTrue(Shortcut.isAllowed([.option, .command], keyCode: 49))  // ⌥⌘Space
        // Lock/function flags are stripped on init.
        let cleaned = Shortcut(keyCode: 15, flags: [.control, .capsLock, .numericPad, .function], key: "R")
        XCTAssertEqual(cleaned.flags, [.control])
    }

    /// Shift is part of the shortcut's name, so the key keeps its own: ⌃⇧1, not ⌃⇧!.
    /// Also for one an older version saved.
    func testKeyNames() {
        func saved(_ code: UInt16, _ key: String) -> Shortcut {
            Shortcut(keyCode: code, flags: [.control, .shift], key: key).renamed
        }
        XCTAssertEqual(saved(18, "!").display, "⌃⇧1") // "&" without Shift in French
        XCTAssertEqual(saved(29, ")").display, "⌃⇧0")
        XCTAssertEqual(saved(115, "\u{F729}").display, "⌃⇧↖")
        XCTAssertEqual(saved(115, "\u{F729}").spoken, "Control Shift Home")
        XCTAssertEqual(saved(105, "\u{F710}").display, "⌃⇧F13")
        XCTAssertEqual(saved(36, "\r").spoken, "Control Shift Return")
        // A key without a name isn't shown as an empty box.
        XCTAssertEqual(saved(200, "\u{F747}").key, "Key 200")
        XCTAssertEqual(Shortcut.standard.renamed, .standard)
        XCTAssertEqual(Shortcut.capital("ß"), "ß") // not "SS"
        XCTAssertEqual(Shortcut.capital("ñ"), "Ñ")
    }

    func testCodableRoundTrip() throws {
        let shortcut = Shortcut(keyCode: 15, flags: [.control, .shift], key: "R")
        let data = try JSONEncoder().encode(shortcut)
        XCTAssertEqual(try JSONDecoder().decode(Shortcut.self, from: data), shortcut)
        XCTAssertEqual(shortcut.display, "⌃⇧R")
    }
}

final class LevelsTests: XCTestCase {
    func testStepsMapToNames() {
        XCTAssertEqual(Levels.name(0, in: Levels.grammar), "Minimal")
        XCTAssertEqual(Levels.name(0.5, in: Levels.grammar), "Standard")
        XCTAssertEqual(Levels.name(1, in: Levels.grammar), "Formal")
        XCTAssertEqual(Levels.name(0.5, in: Levels.humanize), "Natural")
        XCTAssertEqual(Levels.name(0.74, in: Levels.grammar), "Polished")
    }

    func testOutOfRangeValuesClamp() {
        XCTAssertEqual(Levels.index(-1, count: 5), 0)
        XCTAssertEqual(Levels.index(2, count: 5), 4)
    }

    func testValueForStep() {
        XCTAssertEqual(Levels.value(2, count: 5), 0.5)
        XCTAssertEqual(Levels.value(2, count: 3), 1)
    }
}

final class StatusTests: XCTestCase {
    func testOnlyReadyStatesCanRinse() {
        XCTAssertTrue(Status.ready(note: nil).canRinse)
        XCTAssertTrue(Status.unloaded.canRinse)
        XCTAssertFalse(Status.loading().canRinse)
        XCTAssertEqual(Status.loading(note: "Rinsing doesn't work in a terminal").title, "Rinsing doesn't work in a terminal")
        XCTAssertFalse(Status.needsAccess.canRinse)
        XCTAssertFalse(Status.rinsing.canRinse)
    }

    func testReadyNoteJoinsTitle() {
        XCTAssertEqual(Status.ready(note: "Nothing to change").title, "Nothing to change")
        XCTAssertEqual(Status.ready(note: nil).title, "Ready")
        XCTAssertEqual(Status.ready(note: "Nothing selected", isProblem: true).title, "Nothing selected")
    }

    func testTheTimeInTheNote() {
        let point = Locale.current.decimalSeparator ?? "."
        XCTAssertEqual(Status.rinsed(in: 0.38), "Rinsed in 0\(point)4 s")
        XCTAssertEqual(Status.rinsed(in: 0.01), "Rinsed in 0\(point)1 s")
        XCTAssertEqual(MemoryPage.inWords(1382), "1\(point)3 GB")
        XCTAssertEqual(MemoryPage.inWords(312), "312 MB")
    }

    func testEveryStepIsExplained() {
        XCTAssertEqual(Levels.grammarDetails.count, Levels.grammar.count)
        XCTAssertEqual(Levels.humanizeDetails.count, Levels.humanize.count)
        for (name, detail) in zip(Levels.grammar + Levels.humanize, Levels.grammarDetails + Levels.humanizeDetails) {
            XCTAssertTrue(detail.hasPrefix(name), detail)
        }
    }

    @MainActor func testTryIt() {
        XCTAssertEqual(TryIt.Outcome(.success("Hello."), of: "helo"), .rinsed("Hello."))
        XCTAssertEqual(TryIt.Outcome(.success("Hello."), of: "Hello."), .unchanged)
        XCTAssertEqual(TryIt.Outcome(.failure(EngineClient.EngineError(message: "Too bad")), of: "x"), .problem("Too bad."))
        XCTAssertEqual(TryIt.Outcome(.failure(EngineClient.EngineError(message: "Too bad.")), of: "x"), .problem("Too bad."))
    }

    func testCantCorrect() {
        XCTAssertEqual(AppState.cantCorrect("Catalan"), "This looks like Catalan. Rinsewrite corrects English, Spanish and French")
    }

    func testAttention() throws {
        XCTAssertTrue(Status.needsAccess.needsAttention)
        XCTAssertTrue(Status.notInstalled.needsAttention)
        XCTAssertTrue(Status.failed("boom").needsAttention)
        XCTAssertFalse(Status.ready(note: nil).needsAttention)
        XCTAssertFalse(Status.loading().needsAttention)
        XCTAssertFalse(Status.rinsing.needsAttention)
        XCTAssertFalse(Status.unloaded.needsAttention)

        for status in [Status.needsAccess, .notInstalled, .loading(), .ready(note: nil), .rinsing, .unloaded, .failed("boom")] {
            XCTAssertNotNil(NSImage(systemSymbolName: status.symbol, accessibilityDescription: nil), status.symbol)
        }

        // Outdated engine changes title, detail, and button label cleanly.
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let prevSupport = ProcessInfo.processInfo.environment["RINSEWRITE_SUPPORT"]
        let prevLog = ProcessInfo.processInfo.environment["RINSEWRITE_LOG"]
        let logFile = dir.appendingPathComponent("test.log")
        setenv("RINSEWRITE_SUPPORT", dir.path, 1)
        setenv("RINSEWRITE_LOG", logFile.path, 1)
        defer {
            if let prevSupport { setenv("RINSEWRITE_SUPPORT", prevSupport, 1) } else { unsetenv("RINSEWRITE_SUPPORT") }
            if let prevLog { setenv("RINSEWRITE_LOG", prevLog, 1) } else { unsetenv("RINSEWRITE_LOG") }
            try? FileManager.default.removeItem(at: dir)
        }
        XCTAssertEqual(Status.notInstalled.title, "Engine not installed")
        XCTAssertEqual(Status.installActionTitle, "Install Engine…")
        XCTAssertEqual(Status.notInstalled.detail?.contains("1 GB"), true)
        XCTAssertFalse(EngineClient.hasLog)

        try "outdated".write(to: dir.appendingPathComponent("installing"), atomically: true, encoding: .utf8)
        XCTAssertEqual(Status.notInstalled.title, "Engine needs an update")
        XCTAssertEqual(Status.installActionTitle, "Update Engine…")
        XCTAssertEqual(Status.notInstalled.detail?.contains("keeps the model"), true)

        try "log".write(to: logFile, atomically: true, encoding: .utf8)
        XCTAssertTrue(EngineClient.hasLog)
    }
}

/// Choosing between ⌘C and ⌘A, and putting the clipboard back, on a
/// clipboard of its own.
final class TextReplacerTests: XCTestCase {
    override func setUp() {
        TextReplacer.pasteboard = .forTests()
        write("yours")
    }

    override func tearDown() {
        TextReplacer.unrestored?.later?.cancel()
        TextReplacer.unrestored = nil
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .forTests()
    }

    private func write(_ text: String) {
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.setString(text, forType: .string)
    }

    private var text: String? { TextReplacer.pasteboard.string(forType: .string) }

    private func pause(_ seconds: TimeInterval) {
        RunLoop.main.run(until: Date().addingTimeInterval(seconds))
    }

    func testNothingSelectedCountsOnlyInATextFieldWithText() {
        XCTAssertEqual(TextReplacer.selection(length: 4, role: "AXWebArea", characters: nil), .text)
        XCTAssertEqual(TextReplacer.selection(length: 0, role: "AXTextArea", characters: 20), .nothing)
        XCTAssertEqual(TextReplacer.selection(length: 0, role: "AXTextArea", characters: 0), .unknown)
        XCTAssertEqual(TextReplacer.selection(length: 0, role: "AXWebArea", characters: 20), .unknown)
        XCTAssertEqual(TextReplacer.selection(length: 0, role: nil, characters: nil), .unknown)
        XCTAssertEqual(TextReplacer.selection(length: 0, role: "AXOutline", characters: nil), .list)
        XCTAssertEqual(TextReplacer.selection(length: 3, role: "AXList", characters: nil), .text)
    }

    func testClipboardIsPutBack() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(snapshot, after: 0.05)
        XCTAssertEqual(text, "rinsed")
        pause(0.2)
        XCTAssertEqual(text, "yours")
    }

    func testUntouchedClipboardIsNotRewritten() {
        let before = TextReplacer.pasteboard.changeCount
        TextReplacer.takeSnapshot().restore()
        XCTAssertEqual(TextReplacer.pasteboard.changeCount, before)
    }

    func testSomethingYouCopiedMeanwhileStays() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(snapshot, after: 0.05)
        write("newer")
        pause(0.2)
        XCTAssertEqual(text, "newer")
    }

    func testAnotherRinseRightAwayKeepsYourClipboard() {
        let first = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(first, after: 0.05)
        let second = TextReplacer.takeSnapshot()
        write("rinsed again")
        pause(0.2)
        XCTAssertEqual(text, "rinsed again") // the first one's restore is off
        TextReplacer.restoreLater(second, after: 0.05)
        pause(0.2)
        XCTAssertEqual(text, "yours")
    }
}

/// EngineClient against a stand-in engine: a shell script instead of Python.
final class EngineClientTests: XCTestCase {
    private var directory: URL!
    private var client: EngineClient!

    override func setUpWithError() throws {
        directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        setenv("RINSEWRITE_PYTHON", "/bin/sh", 1)
        setenv("RINSEWRITE_ENGINE", directory.appendingPathComponent("engine.sh").path, 1)
        setenv("RINSEWRITE_LOG", directory.appendingPathComponent("log").path, 1)
        client = EngineClient()
    }

    override func tearDownWithError() throws {
        client.stop()
        for name in ["RINSEWRITE_PYTHON", "RINSEWRITE_ENGINE", "RINSEWRITE_LOG"] { unsetenv(name) }
        try FileManager.default.removeItem(at: directory)
    }

    private func start(_ script: String, readyTimes: Int = 1) throws -> XCTestExpectation {
        try script.write(to: directory.appendingPathComponent("engine.sh"), atomically: true, encoding: .utf8)
        let ready = expectation(description: "engine ready")
        ready.expectedFulfillmentCount = readyTimes
        client.onStateChange = { if $0 == .ready { ready.fulfill() } }
        client.start(grammar: 0.5, humanize: 0.5)
        return ready
    }

    func testAnswers() throws {
        let ready = try start("""
        echo '{"event": "ready"}'
        read line
        echo '{"id": 1, "text": "Hello."}'
        read line
        """)
        wait(for: [ready], timeout: 10)
        let answered = expectation(description: "answered")
        client.rinse("helo", grammar: 0.5, humanize: 0.5) { result in
            XCTAssertEqual(try? result.get(), EngineClient.Rinsed(text: "Hello."))
            answered.fulfill()
        }
        wait(for: [answered], timeout: 10)
    }

    func testAnswersInAnotherLanguage() throws {
        let ready = try start("""
        echo '{"event": "ready"}'
        read line
        echo '{"id": 1, "text": "Bon dia", "other": "Catalan"}'
        read line
        """)
        wait(for: [ready], timeout: 10)
        let answered = expectation(description: "answered")
        client.rinse("Bon dia", grammar: 0.5, humanize: 0.5) { result in
            XCTAssertEqual(try? result.get(), EngineClient.Rinsed(text: "Bon dia", otherLanguage: "Catalan"))
            answered.fulfill()
        }
        wait(for: [answered], timeout: 10)
    }

    /// Only the installer downloads the model.
    func testEngineStaysOffline() throws {
        let ready = try start("""
        [ "$HF_HUB_OFFLINE" = 1 ] && echo '{"event": "ready"}'
        read line
        """)
        wait(for: [ready], timeout: 10)
    }

    /// Python must not write __pycache__ into the signed app.
    func testEngineWritesNoBytecode() throws {
        unsetenv("PYTHONDONTWRITEBYTECODE")
        let ready = try start("""
        [ "$PYTHONDONTWRITEBYTECODE" = 1 ] && echo '{"event": "ready"}'
        read line
        """)
        wait(for: [ready], timeout: 10)
    }

    func testStuckEngineFailsTheRinseAndRestarts() throws {
        client.timeout = { _ in 0.3 }
        let ready = expectation(description: "ready the first time")
        let restarted = try start("""
        echo '{"event": "ready"}'
        read line
        exec sleep 60
        """, readyTimes: 2)
        let watch = client.onStateChange
        var seen = false
        client.onStateChange = { state in
            watch?(state)
            if state == .ready, !seen { seen = true; ready.fulfill() }
        }
        wait(for: [ready], timeout: 10)
        let failed = expectation(description: "failed")
        client.rinse("helo", grammar: 0.5, humanize: 0.5) { result in
            if case .failure = result { failed.fulfill() }
        }
        wait(for: [failed, restarted], timeout: 10)
    }

    func testTimeoutGrowsWithTheText() {
        XCTAssertGreaterThanOrEqual(client.timeout(0), 30)
        XCTAssertGreaterThan(client.timeout(AppState.maxCharacters), client.timeout(100))
    }
}

final class UpdaterTests: XCTestCase {
    func testVersionComparison() {
        XCTAssertTrue(AppVersion.isNewer("1.10", than: "1.9"))
        XCTAssertTrue(AppVersion.isNewer("1.0.1", than: "1.0"))
        XCTAssertFalse(AppVersion.isNewer("1.0", than: "1.0.0"))
        XCTAssertFalse(AppVersion.isNewer("1.0.0-beta", than: "1.0.0"))
        XCTAssertFalse(AppVersion.isNewer("0.9", than: "1.0"))
    }

    func testReleaseParsing() throws {
        let json = """
        {"tag_name": "v1.1.0", "html_url": "https://github.com/Bruno-Alumn/Rinsewrite/releases/tag/v1.1.0",
         "body": "- **Faster.** Rinses start sooner\\n  on long messages.\\n- Fixed a crash.",
         "assets": [{"name": "Rinsewrite-1.1.0.dmg", "browser_download_url": "https://example.com/a.dmg"},
                    {"name": "notes.txt", "browser_download_url": "https://example.com/n.txt"}]}
        """
        let release = try JSONDecoder().decode(Release.self, from: Data(json.utf8))
        XCTAssertEqual(release.version, "1.1.0")
        XCTAssertEqual(release.appArchive?.name, "Rinsewrite-1.1.0.dmg")
        XCTAssertEqual(release.changes, ["Faster. Rinses start sooner on long messages.", "Fixed a crash."])
    }

    private func release(_ notes: String?) -> Release {
        Release(tagName: "v9.0.0", pageURL: URL(string: "https://example.com")!, notes: notes, assets: [])
    }

    func testChangesLeaveOutHeadingsAndKeepParagraphsApart() {
        XCTAssertEqual(release("### Menu\n\n- One\n  goes on.\n\n### Settings\n\nA paragraph\nof two lines.\n\nAnother.\n- Two by @someone in #3\n\n**Full Changelog**: a...b").changes,
                       ["One goes on.", "A paragraph of two lines.", "Another.", "Two"])
        XCTAssertEqual(release("### Spanish\r\n\r\n- One\r\n  goes on.\r\n- \r\n- Two").changes, ["One goes on.", "Two"])
        XCTAssertEqual(release("***\n- **\n  One\n-\tTwo\n- by @someone\n\n1. Three\n   goes on\n2. Four\n3. \n___").changes,
                       ["One", "Two", "Three goes on", "Four"])
        XCTAssertEqual(release("Updated to macOS\n15. Now faster.").changes, ["Updated to macOS 15. Now faster."])
        XCTAssertEqual(release("- Fixed a bug from\n  2025. It broke saving.").changes, ["Fixed a bug from 2025. It broke saving."])
        XCTAssertEqual(release("- Fixed `<img>` tags and `⌘Z` copy.").changes, ["Fixed <img> tags and ⌘Z copy."])
        XCTAssertEqual(release(nil).changes, [])
        XCTAssertEqual(release("").changes, [])
    }

    func testLongNotesStartWithAFewWholeChanges() {
        func shown(_ count: Int) -> Int { UpdateChangesView.first(of: (0..<count).map(String.init)).count }
        XCTAssertEqual([0, 1, 3, 4, 5, 13].map(shown), [0, 1, 3, 4, 3, 3])
    }
}
