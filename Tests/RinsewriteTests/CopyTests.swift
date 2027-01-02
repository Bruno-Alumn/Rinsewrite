import AppKit
import XCTest
@testable import Rinsewrite

/// ⌘C and ⌘A in a stand-in for the app in front, which answers the way real
/// ones do: late, in two steps, with files, or not at all. No key is pressed
/// and your clipboard isn't used.
final class CopyTests: XCTestCase {
    private var pressed = ""
    /// How often you pressed a key or a mouse button.
    private var touched: UInt32 = 0
    /// What the app does with a key.
    private var answer: (String) -> Void = { _ in }

    /// The app's own, before a test changes it.
    private static let writeTime = TextReplacer.writeTime

    override func setUp() {
        TextReplacer.pasteboard = .forTests()
        write("yours")
        TextReplacer.frontID = { "com.example.app" }
        TextReplacer.frontProcess = { 1 }
        TextReplacer.focusedField = { nil } // the app doesn't say what's selected
        TextReplacer.pressCommand = { [weak self] letter, _ in
            self?.touched += 1 // macOS counts it too
            self?.pressed += letter
            self?.answer(letter)
        }
        TextReplacer.presses = { [self.touched] }
        TextReplacer.pressRight = { [weak self] in
            self?.pressed += "→"
            self?.touched += 1
        }
        TextReplacer.slowApps = []
        TextReplacer.writeTime = Self.writeTime
    }

    override func tearDown() {
        TextReplacer.readAttribute = TextReplacer.systemAttribute
        TextReplacer.writeTime = Self.writeTime
        TextReplacer.unrestored?.later?.cancel()
        TextReplacer.unrestored = nil
        TextReplacer.unconfirmed = nil
        TextReplacer.forgetCopy()
        // Not yours: something may still be waiting to write to it.
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .forTests()
        TextReplacer.pressCommand = { _, _ in }
        TextReplacer.focusedField = { nil }
        TextReplacer.place = { _ in nil }
        TextReplacer.written = { _, _ in nil }
        TextReplacer.pressRight = {}
        TextReplacer.select = { _, _ in false }
    }

    private var pasteboard: NSPasteboard { TextReplacer.pasteboard }

    private func write(_ text: String) {
        pasteboard.clearContents()
        pasteboard.setString(text, forType: .string)
    }

    private func after(_ delay: TimeInterval, _ work: @escaping () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    /// The second step of an answer, right after Rinsewrite saw the clipboard empty. Not after a
    /// fixed time: on a slow Mac that may be before it looked, or once it has given up.
    private func afterSeenEmpty(tries: Int = 400, _ work: @escaping () -> Void) {
        if TextReplacer.emptied?.changeCount == pasteboard.changeCount { return work() }
        guard tries > 0 else { return XCTFail("the empty clipboard was never noticed") }
        after(0.005) { self.afterSeenEmpty(tries: tries - 1, work) }
    }

    private func pause(_ time: TimeInterval) {
        let passed = expectation(description: "a moment")
        after(time) { passed.fulfill() }
        wait(for: [passed], timeout: time + 3)
    }

    /// Long enough for the late answers to come and be undone. After a freeze they all come at
    /// once, together with the end of the pause, and Rinsewrite needs a moment to look again.
    private func pauseForLateAnswers(_ time: TimeInterval) {
        pause(time)
        pause(0.15)
    }

    private var text: String? { pasteboard.string(forType: .string) }

    private func isConfirmed() -> Bool {
        let answered = expectation(description: "confirmed")
        var isConfirmed = false
        TextReplacer.confirmCopy {
            isConfirmed = $0
            answered.fulfill()
        }
        wait(for: [answered], timeout: 5)
        return isConfirmed
    }

    private func copied(wholeField: Bool = true) -> TextReplacer.Copied? {
        let answered = expectation(description: "copied")
        var copied: TextReplacer.Copied?
        TextReplacer.copy(wholeField: wholeField) {
            copied = $0
            answered.fulfill()
        }
        wait(for: [answered], timeout: 5)
        return copied
    }

    /// The tests below don't depend on how slow a Mac is, so they wouldn't notice these getting shorter.
    func testHowLongAnAppMayTake() {
        XCTAssertEqual(TextReplacer.answerLimit, 0.15)
        XCTAssertEqual(TextReplacer.selectTime, 0.03)
        XCTAssertEqual(Self.writeTime, 0.1)
        for (time, isYours, mayWrite) in [(0.09, false, true), (0.11, false, false), (0.49, true, true), (0.51, true, false)] {
            XCTAssertEqual(TextReplacer.mayStillWrite(clearedFor: time, isYours: isYours), mayWrite, "\(time)")
        }
    }

    /// The same where they are used. A freeze only makes these longer.
    func testAnAppGetsThatTime() {
        var asked = Date()
        func time(_ expected: TextReplacer.Copied, wholeField: Bool = false, since start: () -> Date, line: UInt = #line) -> TimeInterval {
            var end = Date()
            let answered = expectation(description: "copied")
            TextReplacer.copy(wholeField: wholeField) {
                end = Date()
                XCTAssertEqual($0, expected, line: line)
                answered.fulfill()
            }
            wait(for: [answered], timeout: 5)
            return end.timeIntervalSince(start())
        }
        // No answer.
        answer = { _ in asked = Date() }
        XCTAssertGreaterThanOrEqual(time(.nothing, since: { asked }), 0.35)
        TextReplacer.forgetCopy()
        // It clears the clipboard, and the text never comes.
        answer = { _ in
            self.pasteboard.clearContents()
            asked = Date()
        }
        XCTAssertGreaterThanOrEqual(time(.nothing, since: { asked }), 0.1)
        TextReplacer.forgetCopy()
        // From ⌘C to ⌘A, to ⌘C, to the end.
        var times: [Date] = []
        answer = { _ in times.append(Date()) }
        let last = time(.nothing, wholeField: true, since: { times.last ?? Date() })
        XCTAssertEqual(pressed.suffix(3), "cac")
        guard times.count == 3 else { return XCTFail("\(times)") }
        XCTAssertGreaterThanOrEqual(times[1].timeIntervalSince(times[0]), 0.15)
        XCTAssertGreaterThanOrEqual(times[2].timeIntervalSince(times[1]), 0.03)
        XCTAssertGreaterThanOrEqual(last, 0.35)
    }

    /// A field that says what it is and how much is selected in it.
    private func useField(_ role: String = kAXTextFieldRole, subrole: String? = nil, selected: @escaping () -> Int) {
        let element = AXUIElementCreateApplication(-1)
        TextReplacer.focusedField = { element }
        TextReplacer.readAttribute = { name, _ in
            var range = CFRange(location: 0, length: selected())
            return switch name {
            case kAXRoleAttribute: role as CFString
            case kAXSubroleAttribute: subrole as CFString?
            case kAXSelectedTextRangeAttribute: AXValueCreate(.cfRange, &range)
            case kAXNumberOfCharactersAttribute: 7 as CFNumber
            default: nil
            }
        }
    }

    /// The app says there is something to copy, so it gets more time, before ⌘A and after it.
    func testASlowAppThatSaysWhatIsSelected() {
        for isAll in [false, true] {
            var last = Date(), length = isAll ? 0 : 7
            pressed = ""
            useField { length }
            answer = { key in
                last = Date()
                if key == "a" { length = 7 }
            }
            XCTAssertEqual(copied(), isAll ? .nothing : .late)
            XCTAssertGreaterThanOrEqual(Date().timeIntervalSince(last), 1.5)
            XCTAssertEqual(pressed, isAll ? "ac" : "c")
            TextReplacer.restoreNow()
            TextReplacer.forgetCopy()
        }
    }

    /// No ⌘A where it would select a password, every file or a whole file of code.
    func testFieldsWhereNothingIsSelectedForYou() {
        useField(subrole: kAXSecureTextFieldSubrole) { 0 }
        XCTAssertEqual(copied(), .nothing)
        XCTAssertEqual(pressed, "")
        useField(kAXTextAreaRole) { 0 }
        TextReplacer.frontID = { "com.microsoft.VSCode" }
        XCTAssertEqual(copied(), .selectFirst)
        XCTAssertEqual(pressed, "")
        TextReplacer.frontID = { "com.example.app" }
        useField(kAXListRole) { 0 }
        XCTAssertEqual(copied(), .selectFirst)
        XCTAssertEqual(pressed, "c") // a file has a name to copy
    }

    func testSelection() {
        answer = { _ in self.write("the selection") }
        XCTAssertEqual(copied(), .text("the selection"))
        XCTAssertEqual(pressed, "c")
    }

    func testNothingSelectedTakesTheWholeField() {
        answer = { _ in if self.pressed == "cac" { self.write("the whole field") } }
        XCTAssertEqual(copied(), .text("the whole field"))
    }

    func testNothingSelectedStaysThatWay() {
        XCTAssertEqual(copied(wholeField: false), .nothing)
        XCTAssertEqual(pressed, "c")
    }

    /// Read between the two steps, the clipboard is empty, which looked like
    /// something other than text.
    func testAnAppThatClearsTheClipboardFirst() {
        answer = { _ in
            self.pasteboard.clearContents()
            self.after(0.03) { self.pasteboard.setString("the selection", forType: .string) }
        }
        XCTAssertEqual(copied(), .text("the selection"))
        XCTAssertEqual(pressed, "c")
    }

    func testASelectedFileIsNotText() {
        answer = { _ in
            self.pasteboard.clearContents()
            self.pasteboard.writeObjects([URL(fileURLWithPath: "/tmp/notes.txt") as NSURL])
            self.pasteboard.setString("notes.txt", forType: .string)
        }
        XCTAssertEqual(copied(), .nothing)
        XCTAssertEqual(pressed, "c")
    }

    /// ⌘A there selects every file, or a whole file of code.
    func testNoSelectAllInFinderAndCodeEditors() {
        for app in ["com.apple.finder", "com.microsoft.VSCode", "com.jetbrains.pycharm"] {
            pressed = ""
            TextReplacer.frontID = { app }
            XCTAssertEqual(copied(), .selectFirst, app)
            XCTAssertEqual(pressed, "c", app)
        }
        answer = { _ in self.write("// a comment") }
        XCTAssertEqual(copied(), .text("// a comment"))
    }

    /// Without a selection, code editors copy the line the cursor is in.
    func testTheLineACodeEditorCopiesIsNotASelection() {
        TextReplacer.frontID = { "com.jetbrains.pycharm" }
        answer = { _ in self.write("teh line\n") }
        XCTAssertEqual(copied(), .oneLine)
        XCTAssertEqual(copied(wholeField: false), .oneLine)
        answer = { _ in self.write("teh line\nand another\n") }
        XCTAssertEqual(copied(), .text("teh line\nand another\n"))
        // VS Code says which it is; so do the many editors built on it.
        TextReplacer.frontID = { "dev.some.editor" }
        for isUnselected in [true, false] {
            answer = { _ in
                self.write("teh line\n")
                let says = #"  vscode-editor-data {"version":1,"isFromEmptySelection":\#(isUnselected),"mode":"markdown"}"#
                self.pasteboard.setData(says.data(using: .utf16LittleEndian)!, forType: .init("org.chromium.web-custom-data"))
            }
            XCTAssertEqual(copied(), isUnselected ? .selectFirst : .text("teh line\n"))
        }
        XCTAssertFalse(pressed.contains("a"))
    }

    /// The cursor is on an empty line, and the app copies that.
    func testAnEmptyLineIsNoLateAnswer() {
        answer = { if $0 == "c" { self.write(self.pressed == "c" ? "\n" : "the whole field") } }
        XCTAssertEqual(copied(), .text("the whole field"))
        XCTAssertEqual(pressed, "cac")
    }

    /// "Hello wrld", all of it selected, and what happens to it before the paste.
    func testWhatHappensToTheSelectionDuringARinse() {
        // Stand-ins for two fields; nothing is asked of them.
        let field = AXUIElementCreateApplication(1), next = AXUIElementCreateApplication(2)
        func since(_ now: (location: Int, length: Int, characters: Int)?, in focused: AXUIElement? = field, isAll: Bool = false, written: String? = "x") -> TextReplacer.Since {
            TextReplacer.focusedField = { field }
            TextReplacer.place = { _ in .init(location: 0, length: 10, characters: 10) }
            TextReplacer.written = { _, _ in "Hello wrld" }
            pressed = ""
            answer = { if $0 == "c", !isAll || self.pressed == "cac" { self.write("Hello wrld") } } // ⌘A selected it, or you did
            XCTAssertEqual(copied(), .text("Hello wrld"))
            TextReplacer.focusedField = { focused }
            TextReplacer.place = { _ in now.map { .init(location: $0.location, length: $0.length, characters: $0.characters) } }
            TextReplacer.written = { _, _ in written }
            return TextReplacer.sinceCopy
        }
        XCTAssertEqual(since((0, 10, 10)), .same)
        XCTAssertEqual(since((0, 10, 10), in: nil), .same) // the app doesn't say
        XCTAssertEqual(since(nil), .same) // nor does a busy one
        XCTAssertEqual(since((1, 0, 1)), .typedOver) // "x": the message is gone, and only the paste has it
        XCTAssertFalse(TextReplacer.hasTypedOverAll)
        XCTAssertEqual(since((1, 0, 1), isAll: true), .typedOver)
        XCTAssertTrue(TextReplacer.hasTypedOverAll)
        // The message is still there: pasted now, it would be there twice.
        XCTAssertEqual(since((13, 0, 13), isAll: true, written: "Hello wrld ok"), .changed) // →, and more typed
        XCTAssertEqual(since((13, 0, 13), isAll: true, written: "Hello\u{a0}wrld\nok"), .changed) // the app copies its spaces as others
        XCTAssertEqual(since((8, 0, 8), isAll: true, written: "Hello wr"), .changed) // →, and two letters deleted
        XCTAssertEqual(since((11, 0, 11), isAll: true, written: "Hello world"), .changed) // →, and the word typed again
        XCTAssertEqual(since((11, 0, 11), isAll: true, written: nil), .changed) // the app doesn't say
        XCTAssertEqual(since((11, 0, 11), isAll: true, written: "Hey, thanks"), .typedOver)
        XCTAssertEqual(since((3, 0, 10)), .changed) // a click
        XCTAssertEqual(since((10, 0, 10), written: "Hello wrld"), .changed) // a click at the end
        XCTAssertEqual(since((10, 0, 10), written: "and also i"), .typedOver) // as many letters
        XCTAssertEqual(since((6, 4, 10)), .changed) // a double-click on a word
        XCTAssertEqual(since((0, 0, 0)), .changed) // sent
        XCTAssertEqual(since((0, 0, 1)), .changed) // sent, and the app keeps a line break
        XCTAssertEqual(since((0, 10, 10), in: next), .changed) // Tab, to a field that has text too
        XCTAssertEqual(since(nil, in: next), .changed) // a button
    }

    /// The app copies Markdown, and you click at the message's end.
    func testAClickWhereMarkdownIsCopied() {
        let field = AXUIElementCreateApplication(1)
        TextReplacer.focusedField = { field }
        TextReplacer.place = { _ in .init(location: 0, length: 9, characters: 9) }
        TextReplacer.written = { _, _ in "teh plan!" }
        answer = { _ in self.write("**teh plan!**") }
        XCTAssertEqual(copied(), .text("**teh plan!**"))
        TextReplacer.place = { _ in .init(location: 9, length: 0, characters: 9) }
        XCTAssertEqual(TextReplacer.sinceCopy, .changed)
        TextReplacer.written = { _, _ in "something" }
        XCTAssertEqual(TextReplacer.sinceCopy, .typedOver)
    }

    /// Typed over a selection of your own, in the middle of a text.
    func testTypingOverPartOfTheText() {
        let field = AXUIElementCreateApplication(1)
        TextReplacer.focusedField = { field }
        TextReplacer.place = { _ in .init(location: 6, length: 4, characters: 20) }
        answer = { _ in self.write("wrld") }
        XCTAssertEqual(copied(), .text("wrld"))
        TextReplacer.place = { _ in .init(location: 8, length: 0, characters: 18) } // two letters
        TextReplacer.written = { XCTAssertEqual($1, NSRange(location: 6, length: 2)); return "ok" }
        XCTAssertEqual(TextReplacer.sinceCopy, .typedOver)
        XCTAssertFalse(TextReplacer.hasTypedOverAll)
        TextReplacer.place = { _ in .init(location: 6, length: 0, characters: 16) } // deleted
        XCTAssertEqual(TextReplacer.sinceCopy, .changed)
        TextReplacer.forgetCopy()
        XCTAssertEqual(TextReplacer.sinceCopy, .same) // the rinse is over
    }

    /// An app that doesn't say what's selected gets 0.35 seconds to copy, and
    /// one that needs them all is as slow to paste.
    func testASlowAppGetsTimeToPaste() {
        answer = { _ in self.after(0.25) { self.write("slow") } }
        XCTAssertEqual(copied(wholeField: false), .text("slow"))
        XCTAssertGreaterThan(TextReplacer.pasteTime, 2)
        answer = { _ in self.write("quick") }
        XCTAssertEqual(copied(wholeField: false), .text("quick"))
        XCTAssertEqual(TextReplacer.pasteTime, 1)
    }

    func testSelectedSpacesAreNotAnEmptyField() {
        answer = { _ in self.write("  ") }
        XCTAssertEqual(copied(), .nothing)
        XCTAssertEqual(pressed, "c")
    }

    func testASlowAppGetsLongerToPaste() {
        answer = { _ in self.write("quick") }
        _ = copied()
        XCTAssertEqual(TextReplacer.pasteTime, 1)
        // One that has answered late gets 0.35 s from then on.
        answer = { if $0 == "a" { self.write("slow") } } // the answer to the ⌘C before
        pressed = ""
        XCTAssertEqual(copied(), .late)
        answer = { _ in self.after(0.2) { self.write("slow") } }
        pressed = ""
        XCTAssertEqual(copied(), .text("slow"))
        XCTAssertGreaterThan(TextReplacer.pasteTime, 1)
    }

    func testTerminals() {
        for text in ["ls\nnotes.txt\nana@mac ~ % ", "ana@mac Projects % git status", "make test\n❯ ", "root@server:/etc# cat hosts", "[ana@server etc]$ ls", "➜  site git:(main)", "➜  ~ ls", "ana@mac.local ~/Projects % ls",
                     "Anas-Mac:~ ana$ ", "Anas-MacBook-Pro:site ana$ make", "bash-3.2$ ls", "ana@mac ~> ", "ana@mac ~/D/site (main)> git push"] {
            XCTAssertTrue(TextReplacer.isFromTerminal(text), text)
        }
        for text in ["can you send it to ana@example.com", "mail me: ana@example.com 50% off", "ana@example.com 50% off", "50 % of them", "see you\n\n", "", "> quoted", "ana@example.com said 100% yes", "➜ call mum\n➜ buy milk", "❯ first point", "ana@example.com 50 % off",
                     "ana@acme 50 % de réduction", "note: 5$ each", "pay ana: 20$ today", "lunch: 12:30 $5"] {
            XCTAssertFalse(TextReplacer.isFromTerminal(text), text)
        }
        TextReplacer.frontID = { "com.apple.Terminal" }
        XCTAssertTrue(TextReplacer.frontIsTerminal)
    }

    /// The owner of the clipboard hangs, and then something else is copied.
    func testAHungClipboardDoesNotHoldUpTheNext() {
        final class Hung: NSObject, NSPasteboardItemDataProvider {
            func pasteboard(_ pasteboard: NSPasteboard?, item: NSPasteboardItem, provideDataForType type: NSPasteboard.PasteboardType) {
                Thread.sleep(forTimeInterval: 1)
                item.setString("slow", forType: type)
            }
        }
        let hung = Hung()
        let item = NSPasteboardItem()
        item.setDataProvider(hung, forTypes: [.string])
        pasteboard.clearContents()
        pasteboard.writeObjects([item])
        XCTAssertEqual(copied(), .clipboardBusy)
        write("newer")
        answer = { _ in self.write("the selection") }
        XCTAssertEqual(copied(), .text("the selection"))
        TextReplacer.restoreNow()
        XCTAssertEqual(pasteboard.string(forType: .string), "newer")
    }

    // MARK: An app that takes every key later than it was pressed

    private var field = "", selection = ""

    /// `isRemote`: a remote desktop, which gets the clipboard as it was when ⌘V was pressed.
    private func useApp(_ text: String, selected: String, delay: TimeInterval, isRemote: Bool = false) {
        (field, selection) = (text, selected)
        answer = { key in
            var sent: String?
            if key == "v", isRemote { self.after(0.01) { sent = self.text } }
            self.after(delay) {
                switch key {
                case "a": self.selection = self.field
                case "v":
                    if !self.selection.isEmpty { self.field = self.field.replacingOccurrences(of: self.selection, with: sent ?? self.text ?? "") }
                    self.selection = ""
                default: if !self.selection.isEmpty { self.write(self.selection) }
                }
            }
        }
    }

    /// The rest of a rinse, as AppState does it.
    private func finish(_ copied: TextReplacer.Copied?) {
        guard case .text(let text) = copied, isConfirmed() else { return TextReplacer.restoreNow() }
        TextReplacer.paste(text.replacingOccurrences(of: "wrld", with: "world"))
    }

    /// The answer to ⌘A, ⌘C looks like it came at once, but it's the one to the first ⌘C.
    func testAnAppThatIsAlwaysLate() {
        useApp("Hello wrld, how are you", selected: "wrld", delay: 0.25)
        XCTAssertEqual(copied(), .text("wrld"))
        XCTAssertFalse(isConfirmed())
        TextReplacer.restoreNow()
        pauseForLateAnswers(0.3)
        XCTAssertEqual(field, "Hello wrld, how are you")
        XCTAssertEqual(text, "yours")
    }

    /// Everything selected, so both answers are the same; or it was quick the last time.
    func testAnAppThatWasFineTheLastTime() {
        for isRemote in [false, true] {
            for (selected, delay) in [("Hello wrld", 0.25), ("", 0.01)] {
                TextReplacer.slowApps = [] // one that is known to be late gets the time
                useApp("Hello wrld", selected: selected, delay: delay, isRemote: isRemote)
                XCTAssertEqual(copied(), .text("Hello wrld"))
                XCTAssertTrue(isConfirmed())
                TextReplacer.restoreNow()
                pause(0.1)
                useApp("Hello wrld, how are you", selected: "wrld", delay: 0.25, isRemote: isRemote)
                finish(copied())
                pauseForLateAnswers(0.7)
                XCTAssertEqual(field, "Hello wrld, how are you")
                XCTAssertEqual(text, "yours")
            }
        }
    }

    /// The whole field takes two ⌘Cs, and both answers come after the end.
    func testTwoAnswersAfterTheEnd() {
        useApp("Hello wrld, how are you", selected: "wrld", delay: 0.8)
        XCTAssertEqual(copied(), .nothing)
        TextReplacer.restoreNow()
        pauseForLateAnswers(1)
        XCTAssertEqual(text, "yours")
        XCTAssertEqual(pressed, "cac→") // ⌘A was late too, and would leave it all selected
    }

    /// The text may come a moment after the clipboard is cleared.
    func testATwoStepAnswerAfterTheEnd() {
        TextReplacer.writeTime = 1 // a slow Mac may take a while to get to the second step
        answer = { _ in
            if self.pressed == "cac" {
                self.after(0.8) {
                    self.pasteboard.clearContents()
                    self.afterSeenEmpty { self.pasteboard.setString("it all", forType: .string) }
                }
            }
        }
        XCTAssertEqual(copied(), .nothing)
        TextReplacer.restoreNow()
        pauseForLateAnswers(1.6)
        XCTAssertEqual(text, "yours")
        XCTAssertEqual(pressed, "cac→")
    }

    /// Cleared and never written to: your clipboard comes back all the same, also if you type on.
    func testAnEmptyAnswerAfterTheEnd() {
        answer = { _ in
            self.after(0.8) {
                self.pasteboard.clearContents()
                self.afterSeenEmpty { self.touched += 1 }
            }
        }
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        pauseForLateAnswers(1.6)
        XCTAssertEqual(text, "yours")
        XCTAssertEqual(pressed, "c")
    }

    /// You copy something between the two steps.
    func testYourCopyInTheMiddleOfALateAnswerStays() {
        TextReplacer.writeTime = 1 // a slow Mac may take a while to get to the second step
        answer = { _ in
            self.after(0.8) {
                self.pasteboard.clearContents()
                self.afterSeenEmpty {
                    self.touched += 1
                    self.write("newer")
                }
            }
        }
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        pause(1.6)
        XCTAssertEqual(text, "newer")
    }

    /// The app you copy in gets longer between the two steps than one that answers Rinsewrite.
    /// A freeze only makes it longer still.
    func testYourSlowCopyIsLeftAlone() {
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        touched += 1
        pasteboard.clearContents()
        let cleared = Date()
        while text == nil, Date().timeIntervalSince(cleared) < 5 { pause(0.01) }
        XCTAssertEqual(text, "yours")
        XCTAssertGreaterThanOrEqual(Date().timeIntervalSince(cleared), 0.5)
    }

    /// With nothing selected our ⌘C gets no answer, so the one that comes is to yours.
    func testWhatYouCopyDuringTheRinseStays() {
        for delay in [0.06, 0.2] { // while it waits, and just after
            write("yours")
            answer = { _ in
                self.after(delay) { self.touched += 1 }
                self.after(0.5) { self.write("newer") }
            }
            XCTAssertEqual(copied(wholeField: false), .nothing)
            pause(max(0, delay - 0.17))
            TextReplacer.restoreNow()
            pause(0.8)
            XCTAssertEqual(text, "newer")
            TextReplacer.forgetCopy()
        }
    }

    /// You copy something while the model works, within a second of the answer.
    func testWhatYouCopyInTheFirstSecondStays() {
        for isPasted in [false, true] {
            write("yours")
            answer = { if $0 == "c" { self.after(0.02) { self.write("teh message") } } }
            XCTAssertEqual(copied(wholeField: false), .text("teh message"))
            pause(0.2)
            touched += 1
            write("newer")
            pause(isPasted ? 1.2 : 0.1) // also once that second is over
            XCTAssertTrue(TextReplacer.hasNewCopy)
            if isPasted {
                TextReplacer.paste("the message")
                TextReplacer.readTime = 0.3
                defer { TextReplacer.readTime = 5 }
                pause(2)
            } else {
                TextReplacer.restoreNow()
            }
            XCTAssertEqual(text, "newer")
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// The same where the app doesn't say what's selected, and ⌘A came first. Its first ⌘C may still be
    /// answered, but you pressed a key just before this.
    func testWhatYouCopyAfterTheWholeFieldStays() {
        for isLong in [false, true] {
            write("yours")
            var presses = 0
            answer = { key in
                if key == "c" { presses += 1 }
                if key == "c", presses == 2 { self.after(0.02) { self.write("teh message") } }
            }
            XCTAssertEqual(copied(), .text("teh message"))
            pause(0.2)
            touched += 1
            write("newer")
            if isLong { pause(2.8) } // also once no answer can come any more
            XCTAssertTrue(TextReplacer.hasNewCopy)
            XCTAssertFalse(isConfirmed())
            XCTAssertEqual(TextReplacer.slowApps, []) // the app was quick
            TextReplacer.restoreNow()
            XCTAssertEqual(text, "newer")
            TextReplacer.forgetCopy()
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// Without a key or a click it's the app's late answer, which goes.
    func testALateAnswerAfterTheWholeFieldIsNotYours() {
        var presses = 0
        answer = { key in
            if key == "c" { presses += 1 }
            if key == "c", presses == 2 { self.after(0.02) { self.write("the selection") } }
        }
        XCTAssertEqual(copied(), .text("the selection"))
        pause(0.1)
        write("teh message")
        XCTAssertFalse(TextReplacer.hasNewCopy)
        XCTAssertFalse(isConfirmed())
        XCTAssertEqual(TextReplacer.slowApps, [1])
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    /// In an app known to be late it is too, even if you typed meanwhile.
    func testALateAnswerWhileYouTypeIsNotYours() {
        TextReplacer.slowApps = [1]
        var presses = 0
        answer = { key in
            if key == "c" { presses += 1 }
            if key == "c", presses == 2 { self.after(0.02) { self.write("the selection") } }
        }
        XCTAssertEqual(copied(), .text("the selection"))
        pause(0.1)
        touched += 1
        write("teh message")
        XCTAssertFalse(TextReplacer.hasNewCopy)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    /// Some apps give a place that can't be: -1, or the largest number there is.
    func testASelectionThatIsNowhere() throws {
        let (place, written) = (TextReplacer.systemPlace, TextReplacer.systemWritten)
        let field = AXUIElementCreateApplication(0) // never asked
        for (location, length, isPlace) in [(-1, 5, false), (NSNotFound, 0, false), (NSNotFound, 2, false), (2, -1, false), (0, 5, true), (6, 5, true)] {
            TextReplacer.readAttribute = { name, _ in
                var range = CFRange(location: location, length: length)
                switch name {
                case kAXSelectedTextRangeAttribute: return AXValueCreate(.cfRange, &range)
                case kAXNumberOfCharactersAttribute: return 11 as CFNumber
                case kAXValueAttribute: return "hello world" as CFString
                default: return nil
                }
            }
            XCTAssertEqual(place(field) != nil, isPlace, "\(location), \(length)")
            XCTAssertEqual(written(field, NSRange(location: location, length: length)) != nil, isPlace, "\(location), \(length)")
        }
    }

    func testNothingYouTypedIsKept() {
        answer = { if $0 == "c" { self.after(0.02) { self.write("teh message") } } }
        XCTAssertEqual(copied(wholeField: false), .text("teh message"))
        XCTAssertNotNil(TextReplacer.answered)
        TextReplacer.restoreNow()
        TextReplacer.forgetCopy()
        XCTAssertNil(TextReplacer.answered)
    }

    /// It may also trim the spaces.
    func testAClipboardToolTrims() {
        write("yours")
        answer = { if $0 == "c" { self.after(0.02) { self.write("teh message \n") } } }
        XCTAssertEqual(copied(wholeField: false), .text("teh message \n"))
        pause(0.2)
        touched += 1
        write("teh message")
        XCTAssertFalse(TextReplacer.hasNewCopy)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    /// A clipboard tool writes the copied text again, and you type or click meanwhile.
    func testAClipboardToolsCopyIsNotYours() {
        for isTouched in [false, true] {
            write("yours")
            answer = { if $0 == "c" { self.after(0.02) { self.write("teh message") } } }
            XCTAssertEqual(copied(wholeField: false), .text("teh message"))
            pause(0.2)
            if isTouched { touched += 1 }
            write(isTouched ? "teh message" : "TEH MESSAGE")
            XCTAssertFalse(TextReplacer.hasNewCopy)
            TextReplacer.restoreNow()
            XCTAssertEqual(text, "yours")
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// The next rinse starts between the two steps of an answer to this one.
    func testARinseWhileTheClipboardIsEmpty() {
        answer = { _ in self.after(0.4) { self.pasteboard.clearContents() } }
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        // After a freeze it may have been undone already, before this looks.
        let end = Date().addingTimeInterval(3)
        while pasteboard.types?.isEmpty == false, Date() < end { pause(0.01) }
        pause(0.06)
        answer = { _ in }
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    /// Or right after a late answer, or its first step, before that was noticed.
    func testARinseRightAfterALateAnswer() {
        for isWhole in [false, true] {
            write("yours")
            let done = expectation(description: "the next rinse")
            answer = { _ in
                self.answer = { _ in }
                self.after(0.4) {
                    self.pasteboard.clearContents()
                    if isWhole { self.pasteboard.setString("the selection", forType: .string) }
                    self.touched += 1 // the shortcut
                    TextReplacer.copy(wholeField: false) { _ in
                        TextReplacer.restoreNow()
                        done.fulfill()
                    }
                }
            }
            XCTAssertEqual(copied(wholeField: false), .nothing)
            TextReplacer.restoreNow()
            wait(for: [done], timeout: 5)
            XCTAssertEqual(text, "yours")
            pause(0.2)
            TextReplacer.pasteboard = .forTests() // forgets the answers it waits for
        }
    }

    /// Quitting between the two steps, or before a late answer was noticed.
    func testQuittingDuringALateAnswer() {
        for moment in [0.01, 0.07] {
            write("yours")
            let quit = expectation(description: "quit")
            answer = { _ in
                self.after(0.4) {
                    self.pasteboard.clearContents()
                    self.after(moment) {
                        TextReplacer.restoreNow()
                        XCTAssertEqual(self.text, "yours")
                        quit.fulfill()
                    }
                }
            }
            XCTAssertEqual(copied(wholeField: false), .nothing)
            TextReplacer.restoreNow()
            wait(for: [quit], timeout: 5)
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// You type on, and the app only clears the clipboard. What you copied yourself in two steps stays.
    func testAnEmptyAnswerWhileYouType() {
        for copiesToo in [false, true] {
            write("yours")
            answer = { _ in
                self.after(0.2) { self.touched += 1 }
                self.after(0.5) {
                    self.pasteboard.clearContents()
                    if copiesToo { self.afterSeenEmpty { self.pasteboard.setString("newer", forType: .string) } }
                }
            }
            XCTAssertEqual(copied(wholeField: false), .nothing)
            TextReplacer.restoreNow()
            pause(0.9)
            XCTAssertEqual(text, copiesToo ? "newer" : "yours")
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// ⌘A in a list of files or on a canvas: → would move them.
    func testFilesAfterTheEnd() {
        answer = { _ in
            if self.pressed == "cac" {
                self.after(0.6) {
                    self.pasteboard.clearContents()
                    self.pasteboard.writeObjects([URL(fileURLWithPath: "/tmp/notes.txt") as NSURL])
                    self.pasteboard.setString("notes.txt", forType: .string)
                }
            }
        }
        XCTAssertEqual(copied(), .nothing)
        TextReplacer.restoreNow()
        pauseForLateAnswers(1)
        XCTAssertEqual(text, "yours")
        XCTAssertEqual(pressed, "cac")
    }

    /// Or a picture, or an empty text.
    func testNoTextAfterTheEnd() {
        for type in [NSPasteboard.PasteboardType.png, .string, .init("com.example.shapes")] {
            write("yours")
            pressed = ""
            answer = { _ in
                if self.pressed == "cac" {
                    self.after(0.6) {
                        self.pasteboard.clearContents()
                        self.pasteboard.setData(type == .string ? Data() : Data([1, 2, 3]), forType: type)
                    }
                }
            }
            XCTAssertEqual(copied(), .nothing)
            TextReplacer.restoreNow()
            pauseForLateAnswers(1)
            XCTAssertEqual(text, "yours")
            XCTAssertEqual(pressed, "cac", type.rawValue)
            TextReplacer.pasteboard = .forTests()
        }
    }

    /// One answer in time, and nothing to paste.
    func testTheSecondAnswerAfterTheEnd() {
        useApp("Hello wrld, how are you", selected: "wrld", delay: 0.25)
        XCTAssertEqual(copied(), .text("wrld"))
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
        pauseForLateAnswers(0.5)
        XCTAssertEqual(text, "yours")
    }

    /// Nothing more is on its way, so a new clipboard isn't an answer, though no key was pressed.
    func testACopyFromYourPhoneStays() {
        answer = { if $0 == "a" { self.write("slow") } } // the answer to the ⌘C before
        XCTAssertEqual(copied(), .late)
        TextReplacer.restoreNow()
        write("from your phone")
        pause(0.2)
        XCTAssertEqual(text, "from your phone")
        // Nothing selected: the first ⌘C never gets an answer.
        pressed = ""
        useApp("Hello world", selected: "", delay: 0.01)
        XCTAssertEqual(copied(), .text("Hello world"))
        pause(0.6) // the engine
        TextReplacer.restoreNow()
        write("from your phone")
        pause(0.2)
        XCTAssertEqual(text, "from your phone")
    }

    /// The first rinse's answers come during the second.
    func testAnAnswerToTheRinseBefore() {
        for isRemote in [false, true] {
            TextReplacer.slowApps = []
            useApp("Hello wrld, how are you", selected: "wrld", delay: 0.8, isRemote: isRemote)
            XCTAssertEqual(copied(), .nothing)
            TextReplacer.restoreNow()
            pause(0.17)
            touched += 1 // the shortcut
            finish(copied())
            pauseForLateAnswers(1.5)
            // On a slow Mac the second rinse may start late enough to get it all, and correct it.
            // Never "world" alone: the first rinse's answer pasted over everything.
            XCTAssertTrue(["Hello wrld, how are you", "Hello world, how are you"].contains(field), field)
            XCTAssertEqual(text, "yours")
        }
    }

    /// Waiting for the last rinse's answers ends with the next rinse.
    func testTheNextRinseKeepsItsAnswer() {
        XCTAssertEqual(copied(), .nothing)
        TextReplacer.restoreNow()
        answer = { _ in self.write("the selection") }
        XCTAssertEqual(copied(), .text("the selection"))
        pause(0.15)
        XCTAssertEqual(text, "the selection")
    }

    /// Another rinse would put your clipboard back, and the app would paste that.
    func testNoNewRinseBeforeTheAppHasPasted() {
        useApp("teh message", selected: "teh message", delay: 0.01)
        XCTAssertFalse(TextReplacer.isPasting)
        XCTAssertEqual(copied(), .text("teh message"))
        useApp("teh message", selected: "teh message", delay: 2.0) // busy from here on
        TextReplacer.paste("the message")
        pause(1.0)
        XCTAssertTrue(TextReplacer.isPasting)
        TextReplacer.frontProcess = { 2 } // another app has nothing to do with it
        XCTAssertFalse(TextReplacer.isPasting)
        TextReplacer.frontProcess = { 1 }
        let pasteEnd = Date().addingTimeInterval(3)
        while TextReplacer.isPasting, Date() < pasteEnd { pause(0.05) }
        XCTAssertFalse(TextReplacer.isPasting)
        XCTAssertEqual(field, "the message")
        let restoreEnd = Date().addingTimeInterval(3)
        while text != "yours", Date() < restoreEnd { pause(0.05) }
        XCTAssertEqual(text, "yours")
        TextReplacer.paste("nothing to put back")
        XCTAssertFalse(TextReplacer.isPasting)
    }

    /// The answer comes when Rinsewrite has given up and put your clipboard back.
    func testAnAnswerAfterTheEndDoesNotTakeYourClipboard() {
        answer = { _ in self.after(0.5) { self.write("the selection") } }
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        pause(0.3)
        XCTAssertEqual(text, "yours")
        write("from a script") // one ⌘C, one answer
        pause(0.2)
        XCTAssertEqual(text, "from a script")
    }

    func testWhatYouCopyAfterTheEndStays() {
        XCTAssertEqual(copied(wholeField: false), .nothing)
        TextReplacer.restoreNow()
        pause(0.1)
        touched += 1
        write("newer")
        pause(0.3)
        XCTAssertEqual(text, "newer")
    }

    func testAnotherAppComesToTheFront() {
        answer = { _ in self.after(0.05) { TextReplacer.frontID = { "com.apple.finder" } } }
        XCTAssertEqual(copied(), .switchedApps)
        XCTAssertEqual(pressed, "c")
    }

    /// Hands over its data after a while, like a spreadsheet range or a long web page.
    private final class Slow: NSObject, NSPasteboardItemDataProvider {
        let time: TimeInterval, whenAsked: () -> Void
        init(_ time: TimeInterval, whenAsked: @escaping () -> Void = {}) { (self.time, self.whenAsked) = (time, whenAsked) }

        func pasteboard(_ pasteboard: NSPasteboard?, item: NSPasteboardItem, provideDataForType type: NSPasteboard.PasteboardType) {
            whenAsked()
            Thread.sleep(forTimeInterval: time)
            item.setString("<img src='x'>", forType: type)
        }
    }

    func testAnotherAppComesToTheFrontWhileYourClipboardIsRead() {
        let slow = Slow(0.05) { TextReplacer.frontID = { "com.apple.finder" } }, item = NSPasteboardItem()
        item.setDataProvider(slow, forTypes: [.string])
        pasteboard.clearContents()
        pasteboard.writeObjects([item])
        XCTAssertEqual(copied(), .switchedApps)
        XCTAssertEqual(pressed, "")
    }

    /// The app gets to ⌘V when the clipboard would long have been put back.
    func testABusyAppPastesTheRinsedText() {
        var pasted: [String?] = []
        answer = { key in
            if key == "c" { self.write("teh message") }
            // Some read it more than once.
            if key == "v" { for delay in [1.3, 1.45] { self.after(delay) { pasted.append(self.text) } } }
        }
        XCTAssertEqual(copied(), .text("teh message"))
        TextReplacer.paste("the message")
        pause(1.9)
        XCTAssertEqual(pasted, ["the message", "the message"])
        XCTAssertEqual(text, "yours")
    }

    /// The same with an app of its own: macOS asks Rinsewrite for the text.
    func testAnotherProcessReadsTheRinsedText() throws {
        TextReplacer.readTime = 50 // it may be slow to start
        defer { TextReplacer.readTime = 5 }
        answer = { if $0 == "c" { self.write("teh message") } }
        XCTAssertEqual(copied(), .text("teh message"))
        TextReplacer.paste("the message, á 👍")
        let script = """
        ObjC.import("AppKit"); delay(1.2)
        $.NSPasteboard.pasteboardWithName("\(pasteboard.name.rawValue)").stringForType("public.utf8-plain-text").js
        """
        let reader = Process(), output = Pipe(), ended = expectation(description: "read")
        reader.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        reader.arguments = ["-l", "JavaScript", "-e", script]
        reader.standardOutput = output
        reader.terminationHandler = { _ in ended.fulfill() }
        try reader.run()
        wait(for: [ended], timeout: 45)
        XCTAssertEqual(String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self), "the message, á 👍\n")
        pause(0.5)
        XCTAssertEqual(text, "yours")
    }

    func testAPasteNobodyReadsEnds() {
        TextReplacer.readTime = 2.0
        defer { TextReplacer.readTime = 5 }
        answer = { if $0 == "c" { self.write("teh message") } }
        XCTAssertEqual(copied(), .text("teh message"))
        TextReplacer.paste("the message")
        pause(0.8)
        XCTAssertNotNil(TextReplacer.unrestored) // still waiting
        let end = Date().addingTimeInterval(3)
        while text != "yours", Date() < end { pause(0.05) }
        XCTAssertEqual(text, "yours")
    }

    /// You typed over the message and copied something: the message comes
    /// back, and so does what you copied.
    func testBringingTheMessageBackKeepsANewCopy() {
        answer = { if $0 == "c" { self.write("Hello world") } }
        XCTAssertEqual(copied(), .text("Hello world"))
        pause(1.1)
        write("newer")
        XCTAssertTrue(TextReplacer.hasNewCopy)
        TextReplacer.paste("Hello world")
        XCTAssertEqual(text, "Hello world")
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "newer")
    }

    func testPicturesInAWebPage() {
        for html in [#"<p>look at</p><img src="data:image/png;base64,AA=="><p>teh chart</p>"#, #"look <IMG alt='a > b' src=x>"#, #"<img alt="Chart" src="x">"#,
                     #"<img class="emoji" alt="🙂"><img src="x" alt="">"#, #"<img src="data:image/png;base64,iVBOeMoJIAAA==">"#, "<img/src=x>", "<img\nsrc=x>", "é <img src=x width=200 height=100>",
                     #"<img src="x" alt="Q3" width="1in">"#, #"<img src="x" style="max-width:0px">"#,
                     #"<!-- note --><img src="x">"#, #"<!-- a-b --><img src=x>"#,
                     #"<!--><img src="x">"#, #"<!---><img src="x">"#] {
            XCTAssertTrue(WebPicture.isIn(Data(html.utf8)), html)
        }
        for html in ["", "<", "<img", "<img ", "<img a=\"", "<img =>".replacingOccurrences(of: ">", with: ""), "<b>look at</b> teh chart", "&lt;img src=x&gt;", #"look <img class="c-emoji" data-stringify-text=":smile:">"#, #"<img src="x" alt="🙂">"#,
                     #"<img src='x' alt=':partyparrot:'>"#, "<image-list>look</image-list>", #"<img src="x" alt="1️⃣">"#, #"<img src="x" alt="ℹ️">"#, #"<img data-emoji-id="4" src="x">"#,
                     // A list's checkbox, commented-out HTML images, and tracking pixels.
                     #"<img src="data:image/png;base64,iVBORw" alt="unchecked" aria-roledescription="checkbox" />"#, #"<img width="1" height="1" src="https://t.example/x.gif" alt="">"#,
                     #"<img src="x" style="Width: 1px; height:1px">"#, #"<img src="x" style="display: none">"#,
                     #"<!--[if mso]><img src=x><![endif]--><p>teh text</p>"#, #"<!-- <img src=x> -->"#, #"<!-- <img src=x>"#,
                     #"<img src="x" style="display: none !important;">"#, #"<img src="x" style="width: 1px !important; height: 1px !important">"#,
                     #"<img src="x" width=" 1PX ">"#, #"<img src="x" style="visibility: hidden">"#] {
            XCTAssertFalse(WebPicture.isIn(Data(html.utf8)), html)
        }
        // Megabytes, and tags that never end.
        let start = Date()
        XCTAssertTrue(WebPicture.isIn(Data(("<img alt=\"🙂\" src=\"data:" + String(repeating: "iVBORw0KGgoAAAANSUhE", count: 150_000) + "\"><img src=x>").utf8)))
        XCTAssertFalse(WebPicture.isIn(Data(String(repeating: "<img a='", count: 20_001).utf8)))
        XCTAssertLessThan(Date().timeIntervalSince(start), 5) // 0.1 s, unless this Mac is very busy
    }

    func testAPictureInTheText() {
        for (words, html, isPicture) in [("look at teh chart", "<img src=x>", true), ("look at teh chart", "look at teh chart", false),
                                         ("see \u{FFFC} here", nil, true), ("see \u{FFFC}\u{FE0F}", nil, true), ("see \u{FFFC}\u{301}", nil, true)] {
            answer = { _ in
                self.write(words)
                if let html { self.pasteboard.setString(html, forType: .html) }
            }
            XCTAssertEqual(copied(), isPicture ? .picture : .text(words))
        }
        // An app that takes its time to make the HTML.
        let slow = Slow(1), item = NSPasteboardItem()
        item.setString("teh message", forType: .string)
        item.setDataProvider(slow, forTypes: [.html])
        answer = { _ in
            self.pasteboard.clearContents()
            self.pasteboard.writeObjects([item])
        }
        XCTAssertEqual(copied(), .text("teh message"))
    }

    /// After ⌘A with nothing to paste, whatever you type next would replace it all.
    func testDeselecting() {
        let field = AXUIElementCreateApplication(1)
        var range = CFRange(location: 4, length: 0), now = (0, 11, 11)
        var isBack = false
        func rinse(cursor: Bool = true) {
            pressed = ""
            isBack = false
            now = (0, 11, 11)
            answer = { if $0 == "c", self.pressed == "cac" { self.write("Hello world") } }
            TextReplacer.focusedField = { cursor ? field : nil }
            TextReplacer.place = { _ in .init(location: now.0, length: now.1, characters: now.2) }
            XCTAssertEqual(copied(), .text("Hello world"))
            TextReplacer.setCursor(cursor ? (field, AXValueCreate(.cfRange, &range)!) : nil)
        }
        TextReplacer.select = { isBack = CFEqual($0, field) && CFEqual($1, AXValueCreate(.cfRange, &range)!); return true }
        for pressingKey in [true, false] { // also with another app in front
            rinse()
            TextReplacer.deselect(pressingKey: pressingKey)
            XCTAssertTrue(isBack)
            XCTAssertEqual(pressed, "cac")
        }
        rinse()
        now = (3, 0, 11) // a click
        TextReplacer.deselect(pressingKey: true)
        XCTAssertFalse(isBack)
        for pressingKey in [true, false] { // the app doesn't say
            rinse(cursor: false)
            TextReplacer.deselect(pressingKey: pressingKey)
            XCTAssertEqual(pressed, pressingKey ? "cac→" : "cac")
        }
    }
}
