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

    @MainActor func testMenuOpeningTracksNestedMenusAndDeallocation() {
        MenuOpening.startObserving()
        let outer = NSMenu(), inner = NSMenu()
        func post(_ name: Notification.Name, _ menu: NSMenu) {
            NotificationCenter.default.post(name: name, object: menu)
        }
        defer {
            post(NSMenu.didEndTrackingNotification, inner)
            post(NSMenu.didEndTrackingNotification, outer)
        }
        post(NSMenu.didBeginTrackingNotification, outer)
        post(NSMenu.didBeginTrackingNotification, inner)
        XCTAssertTrue(MenuOpening.isOpen)
        post(NSMenu.didEndTrackingNotification, inner)
        XCTAssertTrue(MenuOpening.isOpen)
        post(NSMenu.didEndTrackingNotification, outer)
        XCTAssertFalse(MenuOpening.isOpen)

        autoreleasepool {
            let transient = NSMenu()
            post(NSMenu.didBeginTrackingNotification, transient)
            XCTAssertTrue(MenuOpening.isOpen)
        }
        XCTAssertFalse(MenuOpening.isOpen)
    }

    @MainActor func testMenuSliderItemSkipsNoOpSetAndHaptic() {
        var value = 0.5, sets = 0, haptics = 0
        let item = MenuSliderItem(heading: "Grammar", names: Levels.grammar,
                                  get: { value }, set: { sets += 1; value = $0 }, haptic: { haptics += 1 })
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "Grammar", action: nil, keyEquivalent: ""))
        let slider = NSSlider(value: 0.5, minValue: 0, maxValue: 1, target: nil, action: nil)

        // Clicking at current step fires neither haptic nor setter.
        slider.doubleValue = 0.5
        item.slid(slider)
        item.closed(menu)
        XCTAssertEqual(haptics, 0)
        XCTAssertEqual(sets, 0)

        // Sliding away and back to starting value fires haptics while dragging but skips setter on close.
        slider.doubleValue = 0.75
        item.slid(slider)
        slider.doubleValue = 0.5
        item.slid(slider)
        item.closed(menu)
        XCTAssertEqual(haptics, 2)
        XCTAssertEqual(sets, 0)

        // Sliding to a new value commits once.
        slider.doubleValue = 0.75
        item.slid(slider)
        item.closed(menu)
        XCTAssertEqual(haptics, 3)
        XCTAssertEqual(sets, 1)
        XCTAssertEqual(value, 0.75)
    }

    @MainActor func testMainWindowVisibilityAndBackToMenuBarWithMiniaturizedWindow() {
        final class FakeWindow: ManagedWindow {
            var isVisible: Bool
            var isMiniaturized: Bool
            var styleMask: NSWindow.StyleMask
            init(visible: Bool, miniaturized: Bool, titled: Bool) {
                self.isVisible = visible
                self.isMiniaturized = miniaturized
                self.styleMask = titled ? [.titled] : []
            }
        }

        let mainWindow = MainWindow()
        let note = Notification(name: NSWindow.willCloseNotification)
        XCTAssertFalse(mainWindow.isVisible)
        mainWindow.windowDidDeminiaturize(note)
        XCTAssertTrue(mainWindow.isVisible)
        mainWindow.windowDidMiniaturize(note)
        XCTAssertFalse(mainWindow.isVisible)
        mainWindow.windowDidDeminiaturize(note)
        mainWindow.windowWillClose(note)
        XCTAssertFalse(mainWindow.isVisible)

        let closing = FakeWindow(visible: true, miniaturized: false, titled: true)
        let minimized = FakeWindow(visible: false, miniaturized: true, titled: true)
        let untitled = FakeWindow(visible: true, miniaturized: false, titled: false)
        XCTAssertFalse(MainWindow.shouldReturnToMenuBar(closing: closing, windows: [closing, minimized]))
        XCTAssertTrue(MainWindow.shouldReturnToMenuBar(closing: closing, windows: [closing, untitled]))
        XCTAssertTrue(MainWindow.shouldReturnToMenuBar(closing: closing, windows: [closing]))
    }

    @MainActor func testShortcutRecorderEvaluatesPlainAndShiftKeysWithRequirement() throws {
        func key(_ keyCode: UInt16, chars: String, flags: NSEvent.ModifierFlags) throws -> NSEvent {
            try XCTUnwrap(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags,
                                           timestamp: 0, windowNumber: 0, context: nil,
                                           characters: chars, charactersIgnoringModifiers: chars,
                                           isARepeat: false, keyCode: keyCode))
        }
        XCTAssertEqual(ShortcutRecorder.action(for: try key(15, chars: "r", flags: [])), .refuse(Shortcut.requirement))
        XCTAssertEqual(ShortcutRecorder.action(for: try key(15, chars: "R", flags: [.shift])), .refuse(Shortcut.requirement))
        XCTAssertEqual(ShortcutRecorder.action(for: try key(8, chars: "c", flags: [.command])), .refuse(Shortcut.requirement))
        XCTAssertEqual(ShortcutRecorder.action(for: try key(14, chars: "e", flags: [.option])), .refuse(Shortcut.requirement))
        XCTAssertEqual(ShortcutRecorder.action(for: try key(53, chars: "\u{1B}", flags: [])), .cancel)
        XCTAssertEqual(ShortcutRecorder.action(for: try key(15, chars: "r", flags: [.control])),
                       .record(Shortcut(keyCode: 15, flags: [.control], key: "R")))
        XCTAssertEqual(ShortcutRecorder.action(for: try key(49, chars: " ", flags: [.option])),
                       .record(.standard))
    }
}
