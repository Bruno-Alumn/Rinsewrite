import AppKit
import XCTest
@testable import Rinsewrite

/// Quitting during a rinse, a clipboard that's slow to read, and a copy
/// answered late, on a clipboard of its own.
final class RinseFlowTests: XCTestCase {
    override func setUp() {
        TextReplacer.pasteboard = .forTests()
        write("yours")
    }

    override func tearDown() {
        TextReplacer.unrestored?.later?.cancel()
        TextReplacer.unrestored = nil
        TextReplacer.unconfirmed = nil
        // Not yours: something may still be waiting to write to it.
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .forTests()
    }

    private func write(_ text: String) {
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.setString(text, forType: .string)
    }

    private var text: String? { TextReplacer.pasteboard.string(forType: .string) }

    func testQuittingPutsTheClipboardBackAtOnce() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(snapshot, after: 5)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    /// Some apps paste the first type on the clipboard that they can read.
    func testTypesComeBackInOrder() throws {
        let types = ["public.html", "public.rtf", "public.utf8-plain-text", "com.example.a", "com.example.b"]
            .map { NSPasteboard.PasteboardType($0) }
        let item = NSPasteboardItem()
        for type in types { item.setData(Data(type.rawValue.utf8), forType: type) }
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.writeObjects([item])
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        snapshot.restore()
        // macOS adds text encodings of its own to the list.
        let back = try XCTUnwrap(TextReplacer.pasteboard.pasteboardItems?.first).types.filter(types.contains)
        XCTAssertEqual(back, types)
    }

    func testQuittingKeepsSomethingYouCopiedMeanwhile() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(snapshot, after: 5)
        write("newer")
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "newer")
    }

    func testQuittingBeforeTheEngineAnswersPutsTheClipboardBack() {
        TextReplacer.unrestored = (TextReplacer.takeSnapshot(), nil, nil)
        write("the text being rinsed")
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    private func snapshot(within limit: TimeInterval) -> TextReplacer.ClipboardSnapshot? {
        let answered = expectation(description: "snapshot")
        var snapshot: TextReplacer.ClipboardSnapshot?
        TextReplacer.takeSnapshot(within: limit) {
            snapshot = $0
            answered.fulfill()
        }
        wait(for: [answered], timeout: 5)
        return snapshot
    }

    func testClipboardReadOffTheMainThreadIsPutBack() {
        let snapshot = snapshot(within: 2)
        write("rinsed")
        snapshot?.restore()
        XCTAssertEqual(text, "yours")
    }

    func testClipboardPutBackIsNotReadAgain() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        snapshot.restore()
        var isKnown = false
        TextReplacer.takeSnapshot(within: 2) { isKnown = $0 != nil }
        XCTAssertTrue(isKnown) // answered at once
    }

    /// Hands over its data after a while, like a spreadsheet range.
    private final class SlowCopy: NSObject, NSPasteboardItemDataProvider {
        func pasteboard(_ pasteboard: NSPasteboard?, item: NSPasteboardItem, provideDataForType type: NSPasteboard.PasteboardType) {
            Thread.sleep(forTimeInterval: 0.3)
            item.setString("slow", forType: type)
        }
    }

    func testSlowClipboardStopsTheRinseAndIsReadyForTheNext() {
        let slow = SlowCopy()
        let item = NSPasteboardItem()
        item.setDataProvider(slow, forTypes: [.string])
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.writeObjects([item])
        XCTAssertNil(snapshot(within: 0.05))
        let snapshot = snapshot(within: 3)
        write("rinsed")
        snapshot?.restore()
        XCTAssertEqual(text, "slow")
    }

    /// Lists a type and never hands over its data, like an app that has quit.
    private final class NoCopy: NSObject, NSPasteboardItemDataProvider {
        func pasteboard(_ pasteboard: NSPasteboard?, item: NSPasteboardItem, provideDataForType type: NSPasteboard.PasteboardType) {}
    }

    func testClipboardThatCannotBeReadStopsTheRinse() {
        let none = NoCopy()
        let item = NSPasteboardItem()
        item.setDataProvider(none, forTypes: [.string])
        TextReplacer.pasteboard.clearContents()
        TextReplacer.pasteboard.writeObjects([item])
        XCTAssertNil(snapshot(within: 2))
    }

    /// An app clears the clipboard, then writes to it without a new count.
    func testClipboardReadWhileItWasClearedIsReadAgain() {
        TextReplacer.pasteboard.clearContents()
        XCTAssertNotNil(snapshot(within: 2))
        TextReplacer.pasteboard.setString("yours", forType: .string)
        let snapshot = snapshot(within: 2)
        write("rinsed")
        snapshot?.restore()
        XCTAssertEqual(text, "yours")
    }

    private func startLongRinse() {
        TextReplacer.unrestored = (TextReplacer.takeSnapshot(), nil, nil)
        write("the text being rinsed")
        TextReplacer.noticeCopies(after: 0.05)
    }

    private func pause() {
        let passed = expectation(description: "a moment")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { passed.fulfill() }
        wait(for: [passed], timeout: 2)
    }

    func testSomethingYouCopyDuringALongRinseStays() {
        startLongRinse()
        pause()
        XCTAssertFalse(TextReplacer.hasNewCopy)
        write("newer")
        XCTAssertTrue(TextReplacer.hasNewCopy)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "newer")
    }

    func testClipboardToolRewritingTheCopiedTextIsNotANewCopy() {
        startLongRinse()
        write("the text being rinsed, tidied")
        pause()
        XCTAssertFalse(TextReplacer.hasNewCopy)
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "yours")
    }

    private func isConfirmed() -> Bool {
        let answered = expectation(description: "confirmed")
        var isConfirmed = false
        TextReplacer.confirmCopy {
            isConfirmed = $0
            answered.fulfill()
        }
        wait(for: [answered], timeout: 2)
        return isConfirmed
    }

    private func copied(_ text: String) {
        write(text)
        TextReplacer.unconfirmed = (text, TextReplacer.pasteboard.changeCount, Date(), nil)
    }

    func testLateAnswerToTheFirstCopyIsNotPastedOverTheWholeField() {
        copied("the selection")
        write("the whole field") // the answer to ⌘A, ⌘C arrives during the rinse
        XCTAssertFalse(isConfirmed())
    }

    func testCopyOfTheWholeFieldIsConfirmed() {
        copied("the whole field")
        XCTAssertTrue(isConfirmed())
        copied("the whole field")
        write("the whole field") // a clipboard tool wrote it again
        XCTAssertTrue(isConfirmed())
        copied("the whole field\n")
        write("the whole field") // and trimmed it
        XCTAssertTrue(isConfirmed())
    }
}

extension NSPasteboard {
    /// `withUniqueName` once gave two test processes the same one.
    static func forTests() -> NSPasteboard { NSPasteboard(name: .init("rinsewrite-tests-" + UUID().uuidString)) }
}
