import SwiftUI

/// The menu bar menu: a standard macOS menu. What Rinsewrite is doing comes
/// first, then the two sliders people change day to day. Everything else
/// is in Settings.
struct MenuView: View {
    @ObservedObject var state: AppState
    @ObservedObject var updater = Updater.shared

    var body: some View {
        let status = state.status
        Text(status.title)
        if status == .needsAccess {
            button("Open System Settings") { Permissions.openSystemSettings() }
        }
        if status == .notInstalled {
            button(Status.installActionTitle) { EngineClient.openInstaller() }
        }
        if case .failed = status {
            button("Try Again") { state.engine.restart() }
        }
        if status.needsAttention, status != .needsAccess, status != .notInstalled {
            button("What's Wrong?") { explain(status) }
        }
        if state.shortcutTaken {
            Text("Another app uses \(state.shortcut.display)")
            button("Change Shortcut…") { MainWindow.shared.show(.shortcut) }
        }
        Divider()

        // A key that menus can't show goes in the title.
        let keys = state.shortcutTaken ? nil : state.shortcut.inMenus
        button(state.shortcutTaken || keys != nil ? "Rinse Text" : "Rinse Text  (\(state.shortcut.display))") {
            // The menu closes first and the app in front gets its focus back.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { state.rinse() }
        }
        .keyboardShortcut(keys)
        .disabled(!status.canRinse)
        Toggle("Rinse Whole Field When Nothing Is Selected", isOn: $state.wholeField)
        Divider()

        // The sliders are AppKit items added under these headings when the
        // menu opens; see MenuSliderItem.
        Text(MenuSliderItem.grammar.heading)
        Text(MenuSliderItem.humanize.heading)
        Divider()

        if let release = updater.availableRelease {
            button("Update to \(release.version)…") { MainWindow.shared.show(.general) }
        }
        button("Settings…") { MainWindow.shared.show() }
            .keyboardShortcut(",")
        Divider()
        button("Quit Rinsewrite") { NSApp.terminate(nil) }
            .keyboardShortcut("q")
    }

    /// Does nothing while the menu is only opened to be drawn.
    private func button(_ title: String, action: @escaping () -> Void) -> some View {
        Button(title) { if !Snapshot.isRequested { action() } }
    }

    /// The full explanation in a standard alert; a menu item can't hold it.
    private func explain(_ status: Status) {
        let alert = NSAlert()
        alert.messageText = status.title
        alert.informativeText = status.detail ?? ""
        if case .failed = status { alert.informativeText += " You'll find Reinstall Engine… in Settings." }
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }
}
