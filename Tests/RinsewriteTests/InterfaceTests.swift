import AppKit
import SwiftUI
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

    /// The menu shows the shortcut the way it was recorded, in its own column.
    @available(macOS 14.4, *)
    @MainActor func testTheMenuShowsTheShortcut() throws {
        let cases: [(Shortcut, String, NSEvent.ModifierFlags)] = [
            (.standard, " ", [.option]),
            (Shortcut(keyCode: 15, flags: [.control, .shift], key: "R"), "r", [.control, .shift]),
            (Shortcut(keyCode: 18, flags: [.control, .shift], key: "1"), "1", [.control, .shift]),
            (Shortcut(keyCode: 105, flags: [.command, .option], key: "F13"), "\u{F710}", [.command, .option]),
            (Shortcut(keyCode: 126, flags: [.control], key: "↑"), "\u{F700}", [.control]),
        ]
        for (shortcut, key, flags) in cases {
            let menu = NSHostingMenu(rootView: Button("Rinse Text") {}.keyboardShortcut(shortcut.inMenus))
            menu.update()
            let item = try XCTUnwrap(menu.items.first, shortcut.display)
            XCTAssertEqual(item.keyEquivalent, key, shortcut.display)
            XCTAssertEqual(item.keyEquivalentModifierMask.intersection([.control, .option, .shift, .command]), flags, shortcut.display)
        }
        for key in ["Key 10", "⇞", "⇟", "↖", "↘"] {
            XCTAssertNil(Shortcut(keyCode: 10, flags: [.control], key: key).inMenus, key)
        }
    }

    func testPicturesNeedAFolder() {
        XCTAssertEqual(Snapshot.folder(in: ["Rinsewrite", "--snapshot", "/tmp/pictures", "--all"]), "/tmp/pictures")
        XCTAssertNil(Snapshot.folder(in: ["Rinsewrite", "--snapshot"]))
        XCTAssertNil(Snapshot.folder(in: ["Rinsewrite", "--snapshot", "--all"]))
        XCTAssertNil(Snapshot.folder(in: ["Rinsewrite", "--snapshot", "", "--all"]))
    }

    /// Drawing the menu opens it for real: a click in it must not change your settings.
    func testPicturesCannotChangeSettings() {
        let key = "testPicturesCannotChangeSettings"
        defer { UserDefaults.standard.removeObject(forKey: key) }
        UserDefaults.standard.set("yours", forKey: key)
        let settings = UnchangingDefaults()
        XCTAssertEqual(settings.string(forKey: key), "yours")
        settings.set("other", forKey: key)
        settings.set(["other"], forKey: key)
        settings.set(1, forKey: key)
        settings.set(0.5, forKey: key)
        settings.set(Float(0.5), forKey: key)
        settings.set(true, forKey: key)
        settings.set(URL(fileURLWithPath: "/"), forKey: key)
        settings.set(nil as Any?, forKey: key)
        settings.removeObject(forKey: key)
        XCTAssertEqual(UserDefaults.standard.string(forKey: key), "yours")
    }
}
