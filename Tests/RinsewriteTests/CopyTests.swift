import AppKit
import XCTest
@testable import Rinsewrite

/// ⌘C and ⌘A in a stand-in for the app in front, which answers the way real
/// ones do: late, in two steps, with files, or not at all. No key is pressed
/// and your clipboard isn't used.
final class CopyTests: XCTestCase {
    private var pressed = ""
    /// What the app does with a key.
    private var answer: (String) -> Void = { _ in }

    override func setUp() {
        TextReplacer.pasteboard = NSPasteboard.withUniqueName()
        write("yours")
        TextReplacer.frontID = { "com.example.app" }
        TextReplacer.focusedField = { nil } // the app doesn't say what's selected
        TextReplacer.pressCommand = { [weak self] letter, _ in
            self?.pressed += letter
            self?.answer(letter)
        }
    }

    override func tearDown() {
        TextReplacer.unrestored = nil
        TextReplacer.unconfirmed = nil
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .general
        TextReplacer.pressCommand = { _, _ in }
        TextReplacer.focusedField = { nil }
        TextReplacer.place = { _ in nil }
        TextReplacer.written = { _, _ in nil }
    }

    private var pasteboard: NSPasteboard { TextReplacer.pasteboard }

    private func write(_ text: String) {
        pasteboard.clearContents()
        pasteboard.setString(text, forType: .string)
    }

    private func after(_ delay: TimeInterval, _ work: @escaping () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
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
        XCTAssertEqual(since((10, 0, 10)), .changed) // a click at the end
        XCTAssertEqual(since((6, 4, 10)), .changed) // a double-click on a word
        XCTAssertEqual(since((0, 0, 0)), .changed) // sent
        XCTAssertEqual(since((0, 0, 1)), .changed) // sent, and the app keeps a line break
        XCTAssertEqual(since((0, 10, 10), in: next), .changed) // Tab, to a field that has text too
        XCTAssertEqual(since(nil, in: next), .changed) // a button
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
        answer = { letter in if letter == "c", self.pressed == "c" { self.after(0.16) { self.write("slow") } } }
        pressed = ""
        XCTAssertEqual(copied(), .late)
        answer = { _ in self.after(0.34) { self.write("slow") } }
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
}
