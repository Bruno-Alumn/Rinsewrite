import AppKit
import XCTest
@testable import Rinsewrite

final class InterfaceTests: XCTestCase {
    /// A misspelled symbol name draws nothing, without a warning.
    func testSidebarSymbolsExist() {
        for page in SettingsPage.allCases {
            XCTAssertNotNil(NSImage(systemSymbolName: page.sidebarSymbol, accessibilityDescription: nil), page.sidebarSymbol)
        }
    }

    /// The README's picture of the Words page lists them the way the app would.
    @MainActor func testSnapshotWordsAreInTheAppsOrder() throws {
        let words = try XCTUnwrap(Snapshot.settings["words"] as? [String])
        XCTAssertEqual(words, words.sorted { $0.localizedStandardCompare($1) == .orderedAscending })
    }
}
