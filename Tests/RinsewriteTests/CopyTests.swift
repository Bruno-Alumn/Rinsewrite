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
        XCTAssertEqual(copied(), .selectFirst)
        XCTAssertEqual(copied(wholeField: false), .nothing)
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
        for text in ["ls\nnotes.txt\nana@mac ~ % ", "ana@mac Projects % git status", "make test\n❯ ", "root@server:/etc# cat hosts", "[ana@server etc]$ ls", "➜  site git:(main)", "➜  ~ ls", "ana@mac.local ~/Projects % ls"] {
            XCTAssertTrue(TextReplacer.isFromTerminal(text), text)
        }
        for text in ["can you send it to ana@example.com", "mail me: ana@example.com 50% off", "ana@example.com 50% off", "50 % of them", "see you\n\n", "", "> quoted", "ana@example.com said 100% yes", "➜ call mum\n➜ buy milk", "❯ first point", "ana@example.com 50 % off"] {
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
