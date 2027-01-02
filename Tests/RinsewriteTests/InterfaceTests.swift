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
    func testPicturesCannotChangeSettings() throws {
        let suite = "UnchangingDefaultsTests-\(UUID().uuidString)"
        let real = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { real.removePersistentDomain(forName: suite) }
        let key = "testPicturesCannotChangeSettings"
        real.set("yours", forKey: key)
        let settings = try XCTUnwrap(UnchangingDefaults(suiteName: suite))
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
        XCTAssertEqual(real.string(forKey: key), "yours")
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

        let suite = "MainWindowTests-\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        let mainWindow = MainWindow(defaults: defaults)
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

        // The Dock icon opens Settings only when there's no window to come back to.
        XCTAssertTrue(MainWindow.hasOpenWindow(in: [untitled, closing]))
        XCTAssertFalse(MainWindow.hasOpenWindow(in: [untitled, minimized]))
        XCTAssertFalse(MainWindow.hasOpenWindow(in: []))
    }

    /// There's no button to bring it back. The window is never shown.
    @MainActor func testTheSidebarCantBeDraggedShut() throws {
        guard #available(macOS 14, *) else { throw XCTSkip("it has the button") }
        let suite = "SidebarTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        defaults.set(true, forKey: "migratedFromTextFix")
        let state = AppState(defaults: defaults, beep: {})
        let window = NSWindow(contentViewController: NSHostingController(
            rootView: SettingsWindowView(navigation: SettingsNavigation(defaults: defaults), state: state)))
        window.isReleasedWhenClosed = false
        window.setContentSize(SettingsWindowView.idealSize)
        func find(_ view: NSView) -> NSSplitView? {
            view as? NSSplitView ?? view.subviews.lazy.compactMap(find).first
        }
        func sidebar() -> NSSplitViewItem? {
            (window.contentView.flatMap(find)?.delegate as? NSSplitViewController)?.splitViewItems.first
        }
        let end = Date().addingTimeInterval(10)
        while sidebar()?.canCollapse != false, Date() < end {
            window.layoutIfNeeded()
            RunLoop.main.run(until: Date().addingTimeInterval(0.05))
        }
        let item = try XCTUnwrap(sidebar())
        XCTAssertFalse(item.canCollapse)
        window.contentView.flatMap(find)?.setPosition(10, ofDividerAt: 0)
        RunLoop.main.run(until: Date().addingTimeInterval(0.3))
        XCTAssertFalse(item.isCollapsed)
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
        let repeated = try XCTUnwrap(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [],
                                                      timestamp: 0, windowNumber: 0, context: nil,
                                                      characters: "r", charactersIgnoringModifiers: "r",
                                                      isARepeat: true, keyCode: 15))
        XCTAssertEqual(ShortcutRecorder.action(for: repeated), .ignore)
    }

    @MainActor func testWelcomePrimaryActionAndVoiceOverCraft() throws {
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: false, model: .notInstalled), .openSettings)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: false, model: .ready(note: nil)), .openSettings)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: false, model: .failed("boom")), .openSettings)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: true, model: .notInstalled), .installEngine)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: true, model: .loading()), .done)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: true, model: .ready(note: nil)), .done)
        XCTAssertEqual(WelcomeView.primaryAction(isTrusted: true, model: .failed("boom")), .done)

        let rawGlyphs = CharacterSet(charactersIn: "⌥⌃⌘⇧↖↩")
        XCTAssertNil(Shortcut.spokenRequirement.rangeOfCharacter(from: rawGlyphs), Shortcut.spokenRequirement)
        let special = Shortcut(keyCode: 115, flags: [.control, .shift], key: "\u{F729}").renamed
        for shortcut in [Shortcut.standard, special] {
            for whole in [true, false] {
                let rinse = RinsePage.wholeFieldFooter(wholeField: whole, shortcutTaken: false, shortcut: shortcut)
                XCTAssertNil(rinse.spoken.rangeOfCharacter(from: rawGlyphs), rinse.spoken)
                XCTAssertTrue(rinse.spoken.contains(shortcut.spoken), rinse.spoken)

                let welcome = WelcomeView.readyFooter(wholeField: whole, shortcut: shortcut)
                XCTAssertNil(welcome.spoken.rangeOfCharacter(from: rawGlyphs), welcome.spoken)
                XCTAssertTrue(welcome.spoken.contains(shortcut.spoken), welcome.spoken)
                XCTAssertTrue(welcome.spoken.contains("Command Z"), welcome.spoken)
            }
        }
        let note = special.spelledOut(in: "Press \(special.display) again")
        XCTAssertEqual(note, "Press \(special.spoken) again")
        XCTAssertNil(note.rangeOfCharacter(from: rawGlyphs), note)
        let shortcutFooter = ShortcutPage.readyFooter(wholeField: true)
        XCTAssertNil(shortcutFooter.spoken.rangeOfCharacter(from: rawGlyphs), shortcutFooter.spoken)
        XCTAssertTrue(shortcutFooter.spoken.contains("Command Z"), shortcutFooter.spoken)

        // MenuSliderItem hides its visual label from VoiceOver while keeping slider label + value description.
        let item = MenuSliderItem(heading: "Grammar", names: Levels.grammar, get: { 0.5 }, set: { _ in }, haptic: {})
        let controls = item.buildControlsForTesting()
        XCTAssertFalse(controls.label.isAccessibilityElement())
        XCTAssertEqual(controls.slider.accessibilityLabel(), "Grammar")
        XCTAssertEqual(controls.slider.accessibilityValueDescription(), "Standard")

        // Dim empty/unusable submenus without touching unpopulated or usable ones.
        let root = NSMenu()
        let unusableSub = NSMenu()
        let disabledItem = NSMenuItem(title: "Disabled", action: nil, keyEquivalent: "")
        disabledItem.isEnabled = false
        unusableSub.addItem(disabledItem)
        unusableSub.addItem(.separator())
        let unusableHost = NSMenuItem(title: "Unusable", action: nil, keyEquivalent: "")
        unusableHost.submenu = unusableSub
        root.addItem(unusableHost)

        let emptyHost = NSMenuItem(title: "Empty", action: nil, keyEquivalent: "")
        emptyHost.submenu = NSMenu()
        root.addItem(emptyHost)

        MenuOpening.dimEmptySubmenus(in: root)
        XCTAssertFalse(unusableHost.isEnabled)
        XCTAssertTrue(emptyHost.isEnabled)

        // WelcomeWindow persists completion to its injected defaults only.
        let suite = "WelcomeWindowTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        XCTAssertTrue(WelcomeWindow.isNeeded(defaults: defaults))
        let welcome = WelcomeWindow(defaults: defaults)
        welcome.windowWillClose(Notification(name: NSWindow.willCloseNotification))
        XCTAssertFalse(WelcomeWindow.isNeeded(defaults: defaults))

        // SettingsNavigation migrates legacy integer tab index and persists string selection.
        defaults.set(2, forKey: SettingsNavigation.lastPageKey)
        let nav = SettingsNavigation(defaults: defaults)
        XCTAssertEqual(nav.page, .memory)
        nav.page = .words
        XCTAssertEqual(defaults.string(forKey: SettingsNavigation.lastPageKey), "words")
    }
}
