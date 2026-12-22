import AppKit
import XCTest
@testable import Rinsewrite

/// Quitting in the second between a paste and the clipboard coming back.
final class RinseFlowTests: XCTestCase {
    override func setUp() {
        TextReplacer.pasteboard = NSPasteboard.withUniqueName()
        write("yours")
    }

    override func tearDown() {
        TextReplacer.pasteboard.releaseGlobally()
        TextReplacer.pasteboard = .general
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

    func testQuittingKeepsSomethingYouCopiedMeanwhile() {
        let snapshot = TextReplacer.takeSnapshot()
        write("rinsed")
        TextReplacer.restoreLater(snapshot, after: 5)
        write("newer")
        TextReplacer.restoreNow()
        XCTAssertEqual(text, "newer")
    }
}
