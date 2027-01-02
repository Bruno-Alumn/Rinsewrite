import SwiftUI

@main
struct RinsewriteApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var state = AppState.shared

    init() {
        if Snapshot.isRequested { Snapshot.useSampleSettings() }
    }

    var body: some Scene {
        MenuBarExtra {
            MenuView(state: state)
        } label: {
            Image(nsImage: icon)
        }
        .menuBarExtraStyle(.menu)
    }

    private var icon: NSImage {
        if state.status == .rinsing || state.isWaitingToRinse { return MenuBarIcon.rinsing }
        if state.noteIsProblem { return MenuBarIcon.problem }
        return state.status.canRinse ? MenuBarIcon.ready : MenuBarIcon.waiting
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        if Snapshot.isRequested {
            // Never the normal app: its settings can't be saved now.
            guard let folder = Snapshot.folder(in: CommandLine.arguments) else {
                print("Usage: Rinsewrite --snapshot <folder> [--all]")
                exit(EX_USAGE)
            }
            return Snapshot.run(into: folder)
        }
        let state = AppState.shared
        state.startUp()
        MenuSliderItem.grammar.install()
        MenuSliderItem.humanize.install()
        if CommandLine.arguments.contains("--health-check") { return }
        Updater.shared.startUp()
        // New installs get the welcome window (Accessibility access, the
        // shortcut) until they finish it. Otherwise start in the menu bar.
        if WelcomeWindow.isNeeded() {
            WelcomeWindow.shared.show(askingForAccess: true)
        } else if !Permissions.isTrusted {
            MainWindow.shared.show(.general)
        }
    }

    /// Opening Rinsewrite again (Finder, Launchpad, Spotlight) while it's
    /// running brings up the settings window.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        // Clicking the Dock icon to get back to the welcome window isn't asking for Settings.
        if !MainWindow.hasOpenWindow(in: sender.windows) { MainWindow.shared.show() }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        AppState.shared.shutDown()
    }
}

extension UserDefaults {
    /// Rinsewrite's settings. While it draws pictures they can't be changed.
    static let app: UserDefaults = Snapshot.isRequested ? UnchangingDefaults() : .standard
}

/// The app's own settings, to read only: the menu opens for real to be drawn, and a stray click in
/// it must not change them.
final class UnchangingDefaults: UserDefaults {
    override func set(_ value: Any?, forKey key: String) {}
    override func set(_ value: Int, forKey key: String) {}
    override func set(_ value: Float, forKey key: String) {}
    override func set(_ value: Double, forKey key: String) {}
    override func set(_ value: Bool, forKey key: String) {}
    override func set(_ value: URL?, forKey key: String) {}
    override func removeObject(forKey key: String) {}
}

/// Renders settings pages to PNGs, in light and dark, for the README:
/// `Rinsewrite --snapshot docs/screenshots`. Only the page itself: the Liquid
/// Glass sidebar is composited by the window server and doesn't appear in an
/// off-screen render.
@MainActor
enum Snapshot {
    nonisolated static var isRequested: Bool { CommandLine.arguments.contains("--snapshot") }
    nonisolated static func folder(in arguments: [String]) -> String? {
        guard let index = arguments.firstIndex(of: "--snapshot"), arguments.indices.contains(index + 1),
              !arguments[index + 1].isEmpty, !arguments[index + 1].hasPrefix("--") else { return nil }
        return arguments[index + 1]
    }
    /// With `--all`: every page, the welcome window and what they show when something is wrong, to look over.
    private static var isEverything: Bool { CommandLine.arguments.contains("--all") }

    /// What the pages show, so the pictures don't depend on this Mac's
    /// settings or show its owner's words.
    static let settings: [String: Any] = [
        "grammar": 0.5, "humanize": 0.5, "wholeField": true, "idleUnloadMinutes": 0,
        "words": ["kubectl", "MLX", "Nguyễn", "Rinsewrite", "Siobhan"],
        "shortcut": (try? JSONEncoder().encode(Shortcut.standard)) ?? Data(),
    ]

    /// Before AppState reads its settings. Like `-key value` arguments, these
    /// are read ahead of the saved settings and never saved.
    static func useSampleSettings() {
        UserDefaults.app.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
    }

    static func run(into directory: String) {
        // No Dock icon for the moment this takes.
        NSApp.setActivationPolicy(.accessory)
        let state = AppState.shared
        MenuSliderItem.grammar.install()
        MenuSliderItem.humanize.install()
        state.showForSnapshot(.ready, isTrusted: true)
        let url = URL(fileURLWithPath: directory)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        for (name, appearance) in [("light", NSAppearance.Name.aqua), ("dark", .darkAqua)] {
            func render(_ view: some View, _ file: String) {
                Self.render(view, appearance: appearance, to: url.appendingPathComponent("\(file)-\(name).png"))
            }
            func page(_ page: SettingsPage) -> some View {
                SettingsPageView(page: page, state: state).frame(width: 560, height: 430)
            }
            func menu(_ state: String) {
                guard #available(macOS 14.4, *) else { return }
                renderMenu(AppState.shared, appearance: appearance, to: url.appendingPathComponent("menu-\(state)-\(name).png"))
            }
            for each in isEverything ? SettingsPage.allCases : [.rinse, .words] { render(page(each), each.rawValue) }
            guard isEverything else { continue }
            render(WelcomeView(state: state) {}, "welcome")
            menu("ready")
            state.show(Status.rinsed(in: 0.4))
            menu("rinsed")
            state.show("Rinsing doesn't work in a terminal", isProblem: true)
            menu("problem")
            render(page(.rinse), "rinse-problem")
            state.show(nil)
            let words = state.words
            state.showForSnapshot(.starting, isTrusted: true, words: [])
            menu("loading")
            render(page(.rinse), "rinse-loading")
            render(page(.words), "words-empty")
            render(WelcomeView(state: state) {}, "welcome-loading")
            state.showForSnapshot(.ready, isTrusted: true, words: words)
            for (name, outcome) in [("rinsed", TryIt.Outcome.rinsed("I don't think so tbh.")), ("problem", .init(.failure(EngineClient.EngineError(message: AppState.cantCorrect("Catalan"))), of: ""))] {
                render(Form { Section("Try It") { TryItField(state: state, outcome: outcome) } }.formStyle(.grouped).frame(width: 560, height: 200), "try-\(name)")
            }
            for (status, engine, isTrusted) in [("access", EngineClient.State.ready, false), ("install", .notInstalled, true), ("failed", .failed("The engine ran out of memory."), true)] {
                state.showForSnapshot(engine, isTrusted: isTrusted)
                render(page(.rinse), "rinse-\(status)")
                render(WelcomeView(state: state) {}, "welcome-\(status)")
                menu(status)
            }
            state.showForSnapshot(.ready, isTrusted: true, shortcutTaken: true)
            render(page(.rinse), "rinse-taken")
            render(page(.shortcut), "shortcut-taken")
            render(WelcomeView(state: state) {}, "welcome-taken")
            menu("taken")
            let update = Release(tagName: "v9.0.0", pageURL: URL(string: "https://github.com")!,
                                 notes: "### New\n\n- Something new that takes more than one line to describe in full, as most changes do.\n- A fix.\n\n"
                                     + "### Also\n\n" + (3...7).map { "- Change number \($0), which is there to be counted." }.joined(separator: "\n"),
                                 assets: [])
            render(Form { Section { UpdateChangesView(changes: update.changes, showsAll: true) } }.formStyle(.grouped).frame(width: 560, height: 280),
                   "update-changes")
            for (status, login, updating) in [("blocked", LoginItem.blocked, Updater.Status.available(update)),
                                              ("unchanged", .on, .installFailed(update, "The update couldn't be installed.")),
                                              ("downloading", .on, .downloading)] {
                state.showForSnapshot(.ready, isTrusted: true, loginItem: login, loginItemFailed: status == "unchanged")
                Updater.shared.showForSnapshot(updating)
                render(page(.general), "general-\(status)")
                if updating == .available(update) { menu("update") }
            }
            Updater.shared.showForSnapshot(.idle)
            state.showForSnapshot(.ready, isTrusted: true)
        }
        NSApp.terminate(nil)
    }

    private static var openMenu: NSMenu?

    /// The menu bar menu, opened for a moment and drawn by its own window: this isn't a
    /// picture of the screen, which is why its glass background is a plain color here.
    @available(macOS 14.4, *)
    private static func renderMenu(_ state: AppState, appearance: NSAppearance.Name, to file: URL) {
        try? FileManager.default.removeItem(at: file) // or an old picture would pass for this one
        let menu = NSHostingMenu(rootView: MenuView(state: state))
        menu.appearance = NSAppearance(named: appearance)
        let draw = Timer(timeInterval: 0.6, repeats: false) { _ in
            MainActor.assumeIsolated {
                let window = NSApp.windows.first { $0.isVisible && NSStringFromClass(type(of: $0)).contains("PopupMenu") }
                if let view = window?.contentView, let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) {
                    view.cacheDisplay(in: view.bounds, to: rep)
                    let image = NSImage(size: view.bounds.size, flipped: false) { all in
                        NSAppearance(named: appearance)?.performAsCurrentDrawingAppearance { NSColor.windowBackgroundColor.setFill() }
                        all.fill()
                        return rep.draw(in: all, from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: true, hints: nil)
                    }
                    if let data = image.tiffRepresentation, let png = NSBitmapImageRep(data: data)?.representation(using: .png, properties: [:]) {
                        try? png.write(to: file)
                        print(file.path)
                    }
                } else {
                    print("The menu couldn't be drawn: \(file.lastPathComponent)")
                }
                openMenu?.cancelTracking()
            }
        }
        RunLoop.main.add(draw, forMode: .common)
        openMenu = menu
        // Not under the mouse, which would highlight a row.
        menu.popUp(positioning: nil, at: NSPoint(x: NSEvent.mouseLocation.x < 600 ? 700 : 100, y: 800), in: nil)
        // Closed early: the timer would draw the next menu into this one's file.
        if draw.isValid {
            draw.invalidate()
            print("The menu closed before it was drawn: \(file.lastPathComponent)")
        }
    }

    private static func render(_ view: some View, appearance: NSAppearance.Name, to file: URL) {
        try? FileManager.default.removeItem(at: file)
        let window = NSWindow(contentViewController: NSHostingController(rootView: view.background(Color(nsColor: .windowBackgroundColor))))
        window.isReleasedWhenClosed = false
        window.ignoresMouseEvents = true // macOS may move it onto the screen
        window.styleMask = [.titled, .closable, .fullSizeContentView]
        window.titlebarAppearsTransparent = true
        window.appearance = NSAppearance(named: appearance)
        if let size = window.contentViewController?.view.fittingSize { window.setContentSize(size) }
        window.setFrameOrigin(NSPoint(x: -4000, y: -4000))
        window.orderFrontRegardless()
        window.makeKey()
        RunLoop.main.run(until: Date().addingTimeInterval(1.0))
        guard let view = window.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        view.cacheDisplay(in: view.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: file)
        print(file.path)
        window.close()
    }
}
