import AppKit
import Combine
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
        var warmed = 0
        var unloaded = 0
        var stopped = 0

        override func rinse(_ text: String, grammar: Double, humanize: Double, words: [String] = [],
                            completion: @escaping (Result<Rinsed, Error>) -> Void) {
            asked.append((text, grammar, humanize, words))
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
                self.meanwhile()
                if let answer = self.answer { completion(answer(text)) }
            }
        }
        override func warm(grammar: Double, humanize: Double) { warmed += 1 }
        override func unload() { unloaded += 1 }
        override func stop() { stopped += 1 }
    }

    /// A file of its own, as other tests may run at the same time.
    private let suite = FileManager.default.temporaryDirectory.appendingPathComponent("RinseTests-\(UUID().uuidString)").path
    private var engine: FakeEngine!
    private var state: AppState!
    private var beeps = 0
    /// How often macOS would have asked for Accessibility access.
    private var asked = 0
    // The app in front.
    private var field = "", selection = ""
    /// How long it takes to get to a key.
    private var delay: TimeInterval = 0
    private var pressed = ""
    private var touched: UInt32 = 0
    /// What it does with the next ⌘V, when the test says so.
    private var holdsPaste = false
    private var heldPaste: (() -> Void)?
    private var app: pid_t = 1
    private var id = "com.example.app"
    private var real: (() -> Void)!

    override func setUp() async throws {
        let (press, focused, frontID, front, right, presses) = (TextReplacer.pressCommand, TextReplacer.focusedField, TextReplacer.frontID,
                                                                TextReplacer.frontProcess, TextReplacer.pressRight, TextReplacer.presses)
        let (mayRead, request) = (TextReplacer.mayReadClipboard, Permissions.request)
        TextReplacer.mayReadClipboard = { true }
        Permissions.request = { [unowned self] in asked += 1; return false }
        real = {
            (TextReplacer.mayReadClipboard, Permissions.request) = (mayRead, request)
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
            if holdsPaste, key == "v" { return heldPaste = { self.handle(key) } }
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
        // One that a failed test leaves running would go on in the next. Not `wait`: a run
        // loop in here can't run its next steps.
        let end = Date().addingTimeInterval(10)
        while state.rinsing, Date() < end { try await Task.sleep(nanoseconds: 10_000_000) }
        XCTAssertFalse(state.rinsing)
        heldPaste = nil
        TextReplacer.unrestored?.later?.cancel()
        TextReplacer.unrestored = nil
        TextReplacer.unconfirmed = nil
        TextReplacer.forgetCopy()
        (TextReplacer.place, TextReplacer.written) = ({ _ in nil }, { _, _ in nil })
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .forTests()
        real()
        UserDefaults(suiteName: suite)?.removePersistentDomain(forName: suite)
        try? FileManager.default.removeItem(atPath: suite + ".plist")
    }

    private func handle(_ key: String) {
        switch key {
        case "a": selection = field
        case "v":
            field = selection.isEmpty ? field + (text ?? "") : field.replacingOccurrences(of: selection, with: text ?? "")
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
        (state.grammar, state.humanize) = (0.25, 1)
        rinse()
        XCTAssertEqual(field, "It is the end, teh.")
        XCTAssertEqual(pressed, "cv")
        XCTAssertEqual(state.note?.hasPrefix("Rinsed in "), true)
        XCTAssertFalse(state.noteIsProblem)
        XCTAssertEqual(beeps, 0)
        XCTAssertEqual(engine.asked.map(\.text), ["teh end"])
        XCTAssertEqual(engine.asked.first?.words, ["Siobhan"])
        XCTAssertEqual(engine.asked.first?.grammar, 0.25)
        XCTAssertEqual(engine.asked.first?.humanize, 1)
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
        // It starts again a second later, and the reason stays.
        state.engineChanged(to: .starting)
        XCTAssertEqual(state.status, .loading(note: "The engine stopped"))
        state.engineChanged(to: .ready)
        XCTAssertEqual(state.status, .ready(note: "The engine stopped", isProblem: true))
    }

    /// Without access no key can be pressed: macOS asks, and the status line already says why.
    func testNoAccess() {
        (field, selection) = ("teh end", "teh end")
        state.showForSnapshot(.ready, isTrusted: false)
        rinse()
        assertUntouched(nil, field: "teh end")
        XCTAssertEqual(state.status, .needsAccess)
        XCTAssertEqual(asked, 1)
        XCTAssertEqual(pressed, "")
    }

    /// macOS would ask at every rinse, or give it nothing.
    func testNoAccessToTheClipboard() {
        (field, selection) = ("teh end", "teh end")
        TextReplacer.mayReadClipboard = { false }
        rinse()
        assertUntouched("Allow Rinsewrite in Privacy & Security, under Paste from Other Apps", field: "teh end")
        XCTAssertEqual(pressed, "")
        XCTAssertEqual(asked, 0)
    }

    func testAPictureInTheText() {
        (field, selection) = ("teh \u{FFFC} end", "teh \u{FFFC} end")
        rinse()
        assertUntouched("There's a picture in this text, which would be lost. Select only words", field: "teh \u{FFFC} end")
        XCTAssertTrue(engine.asked.isEmpty)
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
        // Slower still, and no answer comes in time.
        let notes = ["This app didn't copy in time, so nothing was changed. Try again", "No text found here"]
        if field == "teh end" { XCTAssertTrue(notes.contains(state.note ?? ""), state.note ?? "") }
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
        let longest = String(repeating: "teh ", count: 1500)
        (field, selection) = (longest + "x", longest + "x")
        rinse()
        assertUntouched("Too long to rinse: 6001 characters, 6000 at most", field: longest + "x")
        XCTAssertTrue(engine.asked.isEmpty)
        (field, selection) = (longest, longest)
        rinse()
        XCTAssertEqual(field, String(repeating: "the ", count: 1500))
    }

    /// There ⌘A selects everything, and ⌘V may run a command.
    func testATerminal() {
        (field, selection, id) = ("teh end", "teh end", "com.apple.Terminal")
        rinse()
        assertUntouched("Rinsing doesn't work in a terminal", field: "teh end")
        XCTAssertEqual(pressed, "")
    }

    /// One it doesn't know by name.
    func testTextFromATerminal() {
        let prompt = "ana@mac ~ % teh"
        (field, selection) = (prompt, prompt)
        rinse()
        assertUntouched("Rinsing doesn't work in a terminal", field: prompt)
        XCTAssertTrue(engine.asked.isEmpty)
    }

    func testAnAppWhereSelectAllTakesTooMuch() {
        (field, id) = ("teh end\n", "com.apple.dt.Xcode")
        rinse()
        assertUntouched("In this app, select the text first", field: "teh end\n")
        selection = field // copied without a selection
        rinse()
        assertUntouched("Select part of the line, or several: this app also copies a line that isn't selected", field: "teh end\n")
        XCTAssertEqual(pressed, "cc")
        XCTAssertTrue(engine.asked.isEmpty)
    }

    /// ⌘A left it all selected: the next key would replace the message.
    func testTheWholeFieldIsNotLeftSelected() {
        field = "the end"
        rinse()
        assertUntouched("Nothing to change", field: "the end")
        XCTAssertEqual(pressed, "cac→")
    }

    /// No → there, it may be a list or a game.
    func testTheWholeFieldAndThenAnotherApp() {
        field = "the end"
        engine.meanwhile = { [unowned self] in app = 2 }
        rinse()
        assertUntouched("Nothing to change", field: "the end")
        XCTAssertEqual(pressed, "cac")
    }

    /// Nor after you clicked or copied in it.
    func testTheWholeFieldAndYouGoOn() {
        let element = AXUIElementCreateApplication(-1)
        for isCopy in [true, false] {
            (field, selection, pressed) = ("the end", "", "")
            var place = TextReplacer.Place(location: 0, length: 7, characters: 7)
            TextReplacer.focusedField = { isCopy ? nil : element }
            TextReplacer.place = { _ in place }
            engine.meanwhile = { [unowned self] in
                touched += 1
                guard isCopy else { return place = .init(location: 3, length: 0, characters: 7) }
                // As in a long rinse. Before that, it could be a late answer.
                TextReplacer.unrestored?.changeCount = TextReplacer.pasteboard.changeCount
                write("newer")
            }
            rinse()
            XCTAssertEqual(state.note, "Nothing to change")
            XCTAssertEqual(pressed, "cac")
            XCTAssertEqual(text, isCopy ? "newer" : "yours")
            write("yours")
        }
    }

    /// You type while the whole field is selected, and there's nothing to paste: your message comes back.
    func testYouTypeOverTheWholeField() {
        let element = AXUIElementCreateApplication(-1)
        for (answer, isSameApp) in [("the end", true), (nil, true), (nil, false)] as [(String?, Bool)] {
            (field, selection, pressed, app) = ("the end", "", "", 1)
            var place = TextReplacer.Place(location: 0, length: 7, characters: 7)
            TextReplacer.focusedField = { element }
            TextReplacer.place = { _ in place }
            TextReplacer.written = { [unowned self] _, _ in field }
            engine.answer = { _ in answer.map { .success(.init(text: $0)) } ?? .failure(EngineClient.EngineError(message: "The engine stopped")) }
            engine.meanwhile = { [unowned self] in
                place = .init(location: 1, length: 0, characters: 1)
                (field, selection) = ("x", "")
                if !isSameApp { app = 2 }
            }
            rinse()
            XCTAssertEqual(state.note, answer == nil ? "The engine stopped" : "Nothing to change")
            XCTAssertEqual(pressed, isSameApp ? "cacv" : "cac")
            XCTAssertEqual(field, isSameApp ? "xthe end" : "x")
            wait(for: "your clipboard") { text == "yours" && TextReplacer.unrestored == nil }
        }
    }

    /// Another rinse would put your clipboard back, and the app would paste that over the message.
    func testAPressBeforeTheAppHasPasted() {
        (field, selection, holdsPaste) = ("teh end", "teh end", true)
        rinse()
        XCTAssertEqual(field, "teh end")
        state.rinse()
        XCTAssertFalse(state.rinsing)
        XCTAssertEqual(state.note, "This app hasn't pasted the last rinse yet. Try again in a few seconds")
        XCTAssertEqual(pressed, "cv")
        heldPaste?()
        XCTAssertEqual(field, "the end")
        wait(for: "your clipboard") { text == "yours" }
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
        rinse()
        assertUntouched(nil, field: "teh end")
        XCTAssertEqual(pressed, "")
    }

    func testAnEngineThatIsNotThere() {
        (field, selection) = ("teh end", "teh end")
        for engine in [EngineClient.State.failed("Out of memory"), .notInstalled] {
            state.showForSnapshot(engine, isTrusted: true)
            rinse()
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

    /// Presses the shortcut while the model loads, and lets macOS count that press.
    private func pressEarly() {
        state.showForSnapshot(.starting, isTrusted: true)
        state.rinse()
        XCTAssertTrue(state.isWaitingToRinse)
        wait(for: "the shortcut to be counted") { state.earlyPress.isSettled || !state.isWaitingToRinse }
    }

    /// The text may have changed: another press decides, not this one.
    func testAPressWhileTheModelLoadsAndThenTyping() {
        (field, selection) = ("teh end", "teh end")
        pressEarly()
        touched += 1
        state.engineChanged(to: .ready)
        XCTAssertFalse(state.rinsing || state.isWaitingToRinse)
        assertUntouched("The model is ready now. Press ⌥Space again", field: "teh end")
        rinse()
        XCTAssertEqual(field, "the end")
        XCTAssertEqual(engine.asked.count, 1)
    }

    /// What was selected at the press isn't kept: it's copied once the model is there.
    func testAPressWhileTheModelLoadsRinsesWhatIsThereThen() {
        (field, selection) = ("teh end", "teh")
        pressEarly()
        (field, selection) = ("teh END", "teh END")
        state.engineChanged(to: .ready)
        wait(for: "the end of the rinse") { !state.rinsing }
        XCTAssertEqual(engine.asked.map(\.text), ["teh END"])
        XCTAssertEqual(field, "the END")
    }

    func testTwoPressesWhileTheModelLoads() {
        (field, selection) = ("teh end", "teh end")
        pressEarly()
        touched += 1
        pressEarly() // after typing: this one counts
        state.engineChanged(to: .ready)
        wait(for: "the end of the rinse") { !state.rinsing }
        XCTAssertEqual(field, "the end")
        XCTAssertEqual(pressed, "cv")
        XCTAssertEqual(engine.asked.count, 1)
    }

    /// It starts again by itself, and the press still counts.
    func testACrashWhileAPressWaits() {
        (field, selection) = ("teh end", "teh end")
        pressEarly()
        state.engineChanged(to: .starting)
        XCTAssertTrue(state.isWaitingToRinse)
        state.engineChanged(to: .ready)
        wait(for: "the end of the rinse") { !state.rinsing }
        XCTAssertEqual(field, "the end")
    }

    func testAnEngineThatFailsWhileAPressWaits() {
        (field, selection) = ("teh end", "teh end")
        pressEarly()
        state.engineChanged(to: .failed("Out of memory"))
        XCTAssertFalse(state.isWaitingToRinse)
        XCTAssertEqual(beeps, 1)
        XCTAssertEqual(state.status, .failed("Out of memory"))
        state.engineChanged(to: .starting) // Try Again
        state.engineChanged(to: .ready)
        assertUntouched(nil, field: "teh end")
        XCTAssertEqual(pressed, "")
    }

    /// It beeps, unless you've moved on.
    func testAModelThatTakesTooLong() {
        (field, selection) = ("teh end", "teh end")
        for hasMovedOn in [false, true] {
            state.earlyPress.limit = hasMovedOn ? 2 : 0.3 // time to move on, also after a freeze
            beeps = 0
            pressEarly()
            if hasMovedOn { touched += 1 }
            wait(for: "the end of the wait") { !state.isWaitingToRinse }
            XCTAssertEqual(beeps, hasMovedOn ? 0 : 1)
            XCTAssertEqual(state.status, .loading())
            state.engineChanged(to: .ready)
            assertUntouched(nil, field: "teh end")
            XCTAssertEqual(pressed, "")
        }
    }

    /// Not even once the model is ready.
    func testAPressWhileTheModelLoadsInATerminal() {
        (field, selection, id) = ("teh end", "teh end", "com.apple.Terminal")
        state.showForSnapshot(.starting, isTrusted: true)
        state.rinse()
        XCTAssertFalse(state.isWaitingToRinse)
        state.engineChanged(to: .ready)
        assertUntouched("Rinsing doesn't work in a terminal", field: "teh end")
        XCTAssertEqual(pressed, "")
        XCTAssertEqual(beeps, 1)
    }

    /// The model gets ready while the menu is open: ⌘C would go to the menu, and a change closes it.
    func testTheMenuIsOpenWhenTheModelIsReady() {
        (field, selection) = ("teh end", "teh end")
        MenuOpening.startObserving()
        let menu = NSMenu()
        func post(_ name: Notification.Name) { NotificationCenter.default.post(name: name, object: menu) }
        defer { post(NSMenu.didEndTrackingNotification) }
        for pressesAgain in [false, true] {
            pressEarly()
            post(NSMenu.didBeginTrackingNotification)
            state.engineChanged(to: .ready)
            RunLoop.main.run(until: Date().addingTimeInterval(1.2))
            XCTAssertTrue(state.isWaitingToRinse) // nothing in the menu bar changes
            assertUntouched(nil, field: "teh end")
            XCTAssertEqual(pressed, "")
            post(NSMenu.didEndTrackingNotification)
            if pressesAgain { rinse() } else {
                wait(for: "the end of the wait") { !state.isWaitingToRinse }
                assertUntouched("The model is ready now. Press ⌥Space again", field: "teh end")
            }
        }
        XCTAssertFalse(state.isWaitingToRinse)
        XCTAssertEqual(field, "the end")
        RunLoop.main.run(until: Date().addingTimeInterval(1.2)) // the wait that press ended stays ended
        XCTAssertEqual(state.note?.hasPrefix("Rinsed in "), true)
        XCTAssertEqual(engine.asked.count, 1)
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

    func testNoOpStateAndNoteUpdatesDoNotPublish() {
        var changes = 0
        let sub = state.objectWillChange.sink { changes += 1 }
        defer { sub.cancel() }

        state.engineChanged(to: .ready)
        state.show(nil)
        XCTAssertEqual(changes, 0)

        state.show("Same", isProblem: true)
        let afterFirst = changes
        XCTAssertGreaterThan(afterFirst, 0)
        state.show("Same", isProblem: true)
        XCTAssertEqual(changes, afterFirst)
    }

    func testIdleUnloadDefersWhileMenuIsOpen() {
        MenuOpening.startObserving()
        state.idleMenuRetryDelay = 0.05
        let menu = NSMenu()
        NotificationCenter.default.post(name: NSMenu.didBeginTrackingNotification, object: menu)
        defer { NotificationCenter.default.post(name: NSMenu.didEndTrackingNotification, object: menu) }

        state.idleUnload()
        RunLoop.main.run(until: Date().addingTimeInterval(0.15))
        XCTAssertEqual(engine.unloaded, 0)

        NotificationCenter.default.post(name: NSMenu.didEndTrackingNotification, object: menu)
        wait(for: "idle unload after menu closes") { engine.unloaded == 1 }
    }

    func testShutDownReleasesHotKeyTimersAndEngine() {
        final class Token {}
        weak var token: Token?
        state.makeHotKey = { _, _ in
            let t = Token()
            token = t
            return t
        }
        state.shortcut = .standard
        XCTAssertNotNil(token)
        state.idleUnloadMinutes = 5
        state.grammar = 0.75
        state.show("Hi")

        state.shutDown()
        XCTAssertNil(token)
        XCTAssertEqual(engine.stopped, 1)
        RunLoop.main.run(until: Date().addingTimeInterval(0.4))
        XCTAssertEqual(engine.warmed, 0)
    }

    func testRecordingShortcutRegistersHotKeyOnce() {
        final class Token {}
        var registrations = 0
        state.makeHotKey = { _, _ in
            registrations += 1
            return Token()
        }
        let recorded = Shortcut(keyCode: 15, flags: [.control], key: "R")
        state.pauseHotKey(true)
        state.shortcut = recorded
        state.pauseHotKey(false)
        XCTAssertEqual(registrations, 1)

        // Recording the same shortcut again still registers once.
        state.pauseHotKey(true)
        state.shortcut = recorded
        state.pauseHotKey(false)
        XCTAssertEqual(registrations, 2)
    }

    func testCanPreviewIgnoresAccessibilityAndEnforcesMaxCharacters() {
        state.showForSnapshot(.ready, isTrusted: false)
        XCTAssertTrue(state.canPreview)
        XCTAssertFalse(state.status.canRinse)

        state.showForSnapshot(.unloaded, isTrusted: false)
        XCTAssertTrue(state.canPreview)
        for unavailable in [EngineClient.State.starting, .notInstalled, .failed("boom")] {
            state.showForSnapshot(unavailable, isTrusted: true)
            XCTAssertFalse(state.canPreview)
        }

        state.showForSnapshot(.ready, isTrusted: false)
        let tooLong = String(repeating: "a", count: AppState.maxCharacters + 1)
        var failure: String?
        state.rinsePreview(tooLong) { result in
            if case .failure(let error) = result { failure = error.localizedDescription }
        }
        XCTAssertEqual(failure, AppState.tooLong(AppState.maxCharacters + 1))
        XCTAssertTrue(engine.asked.isEmpty)

        let ok = expectation(description: "preview ok")
        state.rinsePreview("teh") { result in
            XCTAssertEqual(try? result.get(), "the")
            ok.fulfill()
        }
        wait(for: [ok], timeout: 5)
        XCTAssertEqual(engine.asked.map(\.text), ["teh"])
    }

    func testWordListDeduplicatesRecapitalizesAndRemoves() {
        state.addWord("  siobhan ")
        state.addWord("MLX")
        state.addWord("Siobhan")
        state.addWord("   ")
        XCTAssertEqual(state.words, ["MLX", "Siobhan"])
        state.removeWord("MLX")
        XCTAssertEqual(state.words, ["Siobhan"])
    }

    func testShutDownCancelsPendingEarlyPress() {
        state.earlyPress.limit = 0.15
        state.showForSnapshot(.starting, isTrusted: true)
        state.rinse()
        XCTAssertTrue(state.isWaitingToRinse)
        XCTAssertTrue(state.earlyPress.isWaiting)

        state.shutDown()
        XCTAssertFalse(state.isWaitingToRinse)
        XCTAssertFalse(state.earlyPress.isWaiting)
        RunLoop.main.run(until: Date().addingTimeInterval(0.25))
        XCTAssertEqual(beeps, 0)
        XCTAssertNil(state.note)
    }

    func testFailedRepressInTerminalCancelsPendingEarlyPress() {
        (field, selection) = ("teh end", "teh end")
        pressEarly()
        XCTAssertTrue(state.isWaitingToRinse)

        id = "com.apple.Terminal"
        state.rinse()
        XCTAssertFalse(state.isWaitingToRinse)
        XCTAssertFalse(state.earlyPress.isWaiting)
        XCTAssertTrue(state.noteIsProblem)
        XCTAssertEqual(state.note, "Rinsing doesn't work in a terminal")

        state.engineChanged(to: .ready)
        XCTAssertEqual(state.note, "Rinsing doesn't work in a terminal")
    }

    func testMigrateFromTextFixCopiesOnceAndDoesNotOverwrite() throws {
        let oldSuite = "TextFixOld-\(UUID().uuidString)"
        let newSuite = "TextFixNew-\(UUID().uuidString)"
        let old = try XCTUnwrap(UserDefaults(suiteName: oldSuite))
        let new = try XCTUnwrap(UserDefaults(suiteName: newSuite))
        defer {
            old.removePersistentDomain(forName: oldSuite)
            new.removePersistentDomain(forName: newSuite)
        }
        old.set(0.25, forKey: "grammar")
        old.set(1.0, forKey: "humanize")
        old.set(10, forKey: "idleUnloadMinutes")
        old.set(false, forKey: "autoSelect")

        AppState.migrateFromTextFix(to: new, from: old)
        XCTAssertEqual(new.double(forKey: "grammar"), 0.25)
        XCTAssertEqual(new.double(forKey: "humanize"), 1.0)
        XCTAssertEqual(new.integer(forKey: "idleUnloadMinutes"), 10)
        XCTAssertEqual(new.bool(forKey: "wholeField"), false)

        // Subsequent launch must not overwrite newer settings.
        new.set(0.75, forKey: "grammar")
        AppState.migrateFromTextFix(to: new, from: old)
        XCTAssertEqual(new.double(forKey: "grammar"), 0.75)
    }

    func testRinsePreviewMapsOtherLanguageToErrorAndFreeMemoryGuardsState() {
        engine.answer = { .success(.init(text: $0, otherLanguage: "Catalan")) }
        let done = expectation(description: "preview other language")
        state.rinsePreview("bon dia") { result in
            if case .failure(let error) = result {
                XCTAssertEqual(error.localizedDescription, AppState.cantCorrect("Catalan"))
                done.fulfill()
            }
        }
        wait(for: [done], timeout: 5)

        state.showForSnapshot(.unloaded, isTrusted: true)
        state.freeMemory()
        XCTAssertEqual(engine.unloaded, 0)
        state.showForSnapshot(.ready, isTrusted: true)
        state.freeMemory()
        XCTAssertEqual(engine.unloaded, 1)
    }
}
