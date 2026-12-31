import AppKit
import XCTest
@testable import Rinsewrite

/// A whole rinse, from the shortcut to the paste, in a made-up app with a
/// made-up engine. No key is pressed, and your clipboard and settings aren't used.
@MainActor
final class RinseTests: XCTestCase {
    /// Answers when the test says so.
    private final class FakeEngine: EngineClient, @unchecked Sendable {
        var asked: [(text: String, grammar: Double, humanize: Double, words: [String])] = []
        var answer: ((String) -> Result<Rinsed, Error>)?
        /// Runs before the answer, while the model would be at work.
        var meanwhile: () -> Void = {}

        override func rinse(_ text: String, grammar: Double, humanize: Double, words: [String] = [],
                            completion: @escaping (Result<Rinsed, Error>) -> Void) {
            asked.append((text, grammar, humanize, words))
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
                self.meanwhile()
                if let answer = self.answer { completion(answer(text)) }
            }
        }
        override func warm(grammar: Double, humanize: Double) {}
        override func unload() {}
    }

    private let suite = "RinseTests"
    private var engine: FakeEngine!
    private var state: AppState!
    private var beeps = 0
    // The app in front.
    private var field = "", selection = ""
    /// How long it takes to get to a key.
    private var delay: TimeInterval = 0
    private var pressed = ""
    private var touched: UInt32 = 0
    private var app: pid_t = 1
    private var id = "com.example.app"
    private var real: (() -> Void)!

    override func setUp() async throws {
        let (press, focused, frontID, front, right, presses) = (TextReplacer.pressCommand, TextReplacer.focusedField, TextReplacer.frontID,
                                                                TextReplacer.frontProcess, TextReplacer.pressRight, TextReplacer.presses)
        real = {
            (TextReplacer.pressCommand, TextReplacer.focusedField, TextReplacer.frontID) = (press, focused, frontID)
            (TextReplacer.frontProcess, TextReplacer.pressRight, TextReplacer.presses) = (front, right, presses)
        }
        TextReplacer.pasteboard = .forTests()
        TextReplacer.slowApps = []
        write("yours")
        TextReplacer.focusedField = { nil } // it doesn't say what's selected
        TextReplacer.frontID = { [unowned self] in id }
        TextReplacer.frontProcess = { [unowned self] in app }
        TextReplacer.presses = { [unowned self] in [touched] }
        TextReplacer.pressRight = { [unowned self] in pressed += "→"; touched += 1 }
        TextReplacer.pressCommand = { [unowned self] key, _ in
            pressed += key
            touched += 1
            guard delay > 0 else { return handle(key) }
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { self.handle(key) }
        }
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defaults.set(true, forKey: "migratedFromTextFix")
        engine = FakeEngine()
        engine.answer = { .success(.init(text: $0.replacingOccurrences(of: "teh", with: "the"))) }
        state = AppState(defaults: defaults, engine: engine) { [unowned self] in beeps += 1 }
        state.showForSnapshot(.ready, isTrusted: true)
    }

    override func tearDown() async throws {
        TextReplacer.unrestored?.later?.cancel()
        TextReplacer.unrestored = nil
        TextReplacer.unconfirmed = nil
        TextReplacer.forgetCopy()
        (TextReplacer.place, TextReplacer.written) = ({ _ in nil }, { _, _ in nil })
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .forTests()
        real()
        UserDefaults(suiteName: suite)?.removePersistentDomain(forName: suite)
    }

    private func handle(_ key: String) {
        switch key {
        case "a": selection = field
        case "v":
            field = field.replacingOccurrences(of: selection, with: text ?? "")
            selection = ""
        default: if !selection.isEmpty { write(selection) }
        }
    }

    private var text: String? { TextReplacer.pasteboard.string(forType: .string) }

    private func write(_ text: String) {
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.setString(text, forType: .string)
    }

    private func wait(for what: String, _ isDone: () -> Bool) {
        let end = Date().addingTimeInterval(10)
        while !isDone(), Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.01)) }
        XCTAssertTrue(isDone(), what)
    }

    /// Presses the shortcut and waits for the rinse to end.
    private func rinse() {
        state.rinse()
        wait(for: "the end of the rinse") { !state.rinsing }
    }

    /// Nothing was pasted, the clipboard is yours again, and the status line says why.
    private func assertUntouched(_ note: String?, field: String, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(state.note, note, file: file, line: line)
        XCTAssertEqual(self.field, field, file: file, line: line)
        XCTAssertFalse(pressed.contains("v"), pressed, file: file, line: line)
        XCTAssertEqual(text, "yours", file: file, line: line)
        XCTAssertNil(TextReplacer.unrestored, file: file, line: line)
    }

    func testSelectedText() {
        (field, selection) = ("It is teh end, teh.", "teh end")
        state.addWord("Siobhan")
        rinse()
        XCTAssertEqual(field, "It is the end, teh.")
        XCTAssertEqual(pressed, "cv")
        XCTAssertEqual(state.note?.hasPrefix("Rinsed in "), true)
        XCTAssertFalse(state.noteIsProblem)
        XCTAssertEqual(beeps, 0)
        XCTAssertEqual(engine.asked.map(\.text), ["teh end"])
        XCTAssertEqual(engine.asked.first?.words, ["Siobhan"])
        XCTAssertEqual(engine.asked.first?.grammar, state.grammar)
        XCTAssertEqual(engine.asked.first?.humanize, state.humanize)
        wait(for: "your clipboard") { text == "yours" }
    }

    func testTheWholeField() {
        field = "teh end"
        rinse()
        XCTAssertEqual(field, "the end")
        XCTAssertEqual(pressed, "cacv")
        wait(for: "your clipboard") { text == "yours" }
    }

    func testNothingSelected() {
        field = "teh end"
        state.wholeField = false
        rinse()
        assertUntouched("Nothing selected", field: "teh end")
        XCTAssertEqual(beeps, 1)
        XCTAssertTrue(engine.asked.isEmpty)
    }

    func testAnEmptyField() {
        rinse()
        assertUntouched("No text found here", field: "")
        XCTAssertTrue(engine.asked.isEmpty)
    }

    /// Not a problem, so no beep.
    func testNothingToChange() {
        (field, selection) = ("the end", "the end")
        rinse()
        assertUntouched("Nothing to change", field: "the end")
        XCTAssertEqual(beeps, 0)
    }

    func testAnotherLanguage() {
        (field, selection) = ("bon dia", "bon dia")
        engine.answer = { .success(.init(text: $0, otherLanguage: "Catalan")) }
        rinse()
        assertUntouched(AppState.cantCorrect("Catalan"), field: "bon dia")
        XCTAssertEqual(beeps, 1)
    }

    func testAnEngineThatFails() {
        (field, selection) = ("teh end", "teh end")
        engine.answer = { _ in .failure(EngineClient.EngineError(message: "The engine stopped")) }
        rinse()
        assertUntouched("The engine stopped", field: "teh end")
        XCTAssertTrue(state.noteIsProblem)
    }

    /// ⌘V would land in the other app.
    func testYouSwitchApps() {
        (field, selection) = ("teh end", "teh end")
        engine.meanwhile = { [unowned self] in app = 2 }
        rinse()
        assertUntouched("You switched apps, so nothing was pasted", field: "teh end")
    }

    func testYouCopySomethingElse() {
        (field, selection) = ("teh end", "teh end")
        engine.meanwhile = { [unowned self] in
            touched += 1
            write("newer")
        }
        rinse()
        XCTAssertEqual(state.note, "You copied something else, so nothing was pasted")
        XCTAssertEqual(field, "teh end")
        XCTAssertEqual(pressed, "c")
        XCTAssertEqual(text, "newer")
    }

    /// Its answer to the first ⌘C comes after ⌘A, so it looks like the whole field.
    func testAnAppThatCopiesLate() {
        (field, selection, delay) = ("teh end", "teh", 0.25)
        rinse()
        wait(for: "your clipboard") { text == "yours" }
        RunLoop.main.run(until: Date().addingTimeInterval(0.5))
        // On a slow Mac it may get the whole field after all. Never "the" alone, over everything.
        XCTAssertTrue(["teh end", "the end"].contains(field), field)
        XCTAssertEqual(text, "yours")
    }

    /// The corrected text would go somewhere else.
    func testYouSelectSomethingElse() {
        (field, selection) = ("teh end", "teh")
        let element = AXUIElementCreateApplication(-1)
        var place = TextReplacer.Place(location: 0, length: 3, characters: 7)
        TextReplacer.focusedField = { element }
        TextReplacer.place = { _ in place }
        engine.meanwhile = { place.location = 4 }
        rinse()
        assertUntouched("The selection changed, so nothing was pasted", field: "teh end")
    }

    func testTooLong() {
        field = String(repeating: "teh ", count: AppState.maxCharacters / 4) + "end"
        selection = field
        let before = field
        rinse()
        assertUntouched("Too long to rinse: 6003 characters, 6000 at most", field: before)
        XCTAssertTrue(engine.asked.isEmpty)
    }

    /// There ⌘A selects everything, and ⌘V may run a command.
    func testATerminal() {
        (field, selection, id) = ("teh end", "teh end", "com.apple.Terminal")
        rinse()
        assertUntouched("Rinsing doesn't work in a terminal", field: "teh end")
        XCTAssertEqual(pressed, "")
    }

    func testASecondPressDoesNothing() {
        (field, selection) = ("teh end", "teh end")
        engine.meanwhile = { [unowned self] in
            state.rinse()
            XCTAssertTrue(state.rinsing) // still the first one
        }
        rinse()
        XCTAssertEqual(field, "the end")
        XCTAssertEqual(pressed, "cv")
        XCTAssertEqual(engine.asked.count, 1)
        XCTAssertEqual(beeps, 0)
    }

    func testNotWhileAShortcutIsRecorded() {
        (field, selection) = ("teh end", "teh end")
        state.pauseHotKey(true)
        state.rinse()
        XCTAssertFalse(state.rinsing)
        assertUntouched(nil, field: "teh end")
        XCTAssertEqual(pressed, "")
    }

    func testAnEngineThatIsNotThere() {
        (field, selection) = ("teh end", "teh end")
        for engine in [EngineClient.State.failed("Out of memory"), .notInstalled] {
            state.showForSnapshot(engine, isTrusted: true)
            state.rinse()
            assertUntouched(nil, field: "teh end")
        }
        XCTAssertEqual(pressed, "")
        XCTAssertEqual(beeps, 2)
    }

    func testAPressWhileTheModelLoads() {
        (field, selection) = ("teh end", "teh end")
        state.showForSnapshot(.starting, isTrusted: true)
        state.rinse()
        XCTAssertTrue(state.isWaitingToRinse)
        XCTAssertEqual(pressed, "") // nothing yet
        state.engineChanged(to: .ready)
        XCTAssertFalse(state.isWaitingToRinse)
        wait(for: "the end of the rinse") { !state.rinsing }
        XCTAssertEqual(field, "the end")
    }

    func testAPressWhileTheModelLoadsAndThenAnotherApp() {
        (field, selection) = ("teh end", "teh end")
        state.showForSnapshot(.starting, isTrusted: true)
        state.rinse()
        app = 2
        state.engineChanged(to: .ready)
        XCTAssertFalse(state.rinsing || state.isWaitingToRinse)
        assertUntouched("The model is ready now. Press ⌥Space again", field: "teh end")
        XCTAssertEqual(pressed, "")
        XCTAssertEqual(beeps, 0)
    }
}
