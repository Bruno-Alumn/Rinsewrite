import AppKit
import Combine
import SwiftUI

/// The settings window, laid out like System Settings: a sidebar of pages
/// with colored icons, and the page's grouped form beside it. Rinsewrite
/// normally lives only in the menu bar (LSUIElement); while this window is
/// open it also shows a Dock icon and app menu, like a regular app, and goes
/// back to menu-bar-only on close.
protocol ManagedWindow: AnyObject {
    var isVisible: Bool { get }
    var isMiniaturized: Bool { get }
    var styleMask: NSWindow.StyleMask { get }
}

extension NSWindow: ManagedWindow {}

@MainActor
final class MainWindow: NSObject, NSWindowDelegate, ObservableObject {
    static let shared = MainWindow()

    @Published private(set) var isVisible = false
    private var window: NSWindow?
    private var titleUpdates: AnyCancellable?
    let navigation: SettingsNavigation

    init(defaults: UserDefaults = .app) {
        self.navigation = SettingsNavigation(defaults: defaults)
        super.init()
    }

    /// Brings up the window, on `page` if given.
    func show(_ page: SettingsPage? = nil) {
        let window = self.window ?? makeWindow()
        self.window = window
        if let page { navigation.page = page }
        if !isVisible { isVisible = true }
        NSApp.setActivationPolicy(.regular)
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func makeWindow() -> NSWindow {
        let host = NSHostingController(rootView: SettingsWindowView(navigation: navigation, state: AppState.shared))
        host.sizingOptions = [.minSize]
        let window = NSWindow(contentViewController: host)
        window.styleMask = [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView]
        // A unified toolbar lets the sidebar run up under the title bar and
        // puts the page title beside it, as in System Settings. On macOS 14
        // and later SwiftUI builds it, so its sections line up with the split
        // view's columns (a toolbar added by hand leaves a seam above the
        // sidebar's edge) and the page title reaches the window.
        if #available(macOS 14, *) {
            host.sceneBridgingOptions = [.toolbars, .title]
        } else {
            window.toolbar = NSToolbar(identifier: "Settings")
        }
        window.toolbarStyle = .unified
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.setContentSize(SettingsWindowView.idealSize)
        window.center()
        // Reopens where it was left (and at the size it was left); centered
        // the first time.
        window.setFrameAutosaveName("SettingsWindow")
        // navigationTitle doesn't reach a window hosting the view through
        // NSHostingController, which leaves it "Untitled" in the title bar,
        // the Window menu and Mission Control.
        titleUpdates = navigation.$page.sink { [weak window] page in window?.title = page.title }
        return window
    }

    func windowWillClose(_ notification: Notification) {
        if isVisible { isVisible = false }
        Self.backToMenuBar(closing: notification.object as? NSWindow)
    }

    func windowDidMiniaturize(_ notification: Notification) {
        if isVisible { isVisible = false }
    }

    func windowDidDeminiaturize(_ notification: Notification) {
        if !isVisible { isVisible = true }
    }

    /// Settings or the welcome window, on screen. The menu bar icon is a window too, without a title bar.
    static func hasOpenWindow(in windows: [ManagedWindow]) -> Bool {
        windows.contains { $0.isVisible && !$0.isMiniaturized && $0.styleMask.contains(.titled) }
    }

    static func shouldReturnToMenuBar(closing: ManagedWindow?, windows: [ManagedWindow]) -> Bool {
        !windows.contains {
            $0 !== closing && ($0.isVisible || $0.isMiniaturized) && $0.styleMask.contains(.titled)
        }
    }

    /// Hides the Dock icon and app menu again, unless another Rinsewrite
    /// window (Settings or the welcome window) is still open or minimized.
    static func backToMenuBar(closing: NSWindow?) {
        guard let app = NSApp else { return }
        if shouldReturnToMenuBar(closing: closing, windows: app.windows) {
            app.setActivationPolicy(.accessory)
        }
    }
}

/// Which page the settings window shows; remembered between launches, like
/// other Mac settings windows.
@MainActor
final class SettingsNavigation: ObservableObject {
    nonisolated static let lastPageKey = "settingsLastTab"
    private let defaults: UserDefaults

    @Published var page: SettingsPage {
        didSet { defaults.set(page.rawValue, forKey: Self.lastPageKey) }
    }

    init(defaults: UserDefaults = .app) {
        self.defaults = defaults
        // Saved by name. Up to 1.0.1 it was a number, counting these four pages.
        let numbered: [SettingsPage] = [.rinse, .shortcut, .memory, .general]
        if let saved = (defaults.object(forKey: Self.lastPageKey) as? String).flatMap(SettingsPage.init(rawValue:)) {
            page = saved
        } else {
            let last = defaults.integer(forKey: Self.lastPageKey)
            page = numbered.indices.contains(last) ? numbered[last] : .rinse
        }
    }
}

struct SettingsWindowView: View {
    static let idealSize = NSSize(width: 720, height: 540)

    @ObservedObject var navigation: SettingsNavigation
    @ObservedObject var state: AppState

    var body: some View {
        NavigationSplitView {
            List(selection: Binding(get: { navigation.page }, set: { if let page = $0 { navigation.page = page } })) {
                SettingsSidebarHeader(state: state)
                    .disablingSelection()
                ForEach(SettingsPage.allCases) { page in
                    SettingsSidebarLabel(page: page)
                        .tag(Optional(page))
                }
            }
            // After hidingSidebarToggle: its `if #available` wrapper hides an
            // earlier column width, leaving the sidebar at 144pt.
            .hidingSidebarToggle()
            .navigationSplitViewColumnWidth(min: 190, ideal: 210, max: 260)
        } detail: {
            SettingsPageView(page: navigation.page, state: state)
                .id(navigation.page)
                .navigationTitle(navigation.page.title)
        }
        .frame(minWidth: 640, minHeight: 440)
    }
}

/// The app at the top of the sidebar, with what it's doing right now, like
/// the account row at the top of System Settings.
private struct SettingsSidebarHeader: View {
    @ObservedObject var state: AppState

    var body: some View {
        HStack(spacing: 10) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable()
                .frame(width: 40, height: 40)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 1) {
                Text("Rinsewrite")
                    .font(.headline)
                Text(state.status.title)
                    .accessibilityLabel(state.shortcut.spelledOut(in: state.status.title))
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    // As many lines as it takes: a note about a rinse that
                    // failed is no use cut off. Sidebar rows default to one.
                    .lineLimit(nil)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.vertical, 6)
        .accessibilityElement(children: .combine)
    }
}

/// A page in the sidebar: a white symbol on a colored rounded square, the
/// way System Settings marks its panes.
struct SettingsSidebarLabel: View {
    let page: SettingsPage

    var body: some View {
        Label {
            Text(page.title)
        } icon: {
            SettingsIcon(symbol: page.sidebarSymbol, color: page.color)
        }
    }
}

struct SettingsIcon: View {
    let symbol: String
    let color: Color
    var size: CGFloat = 20

    var body: some View {
        Image(systemName: symbol)
            .font(.system(size: size * 0.55, weight: .semibold))
            .foregroundStyle(.white)
            .frame(width: size, height: size)
            .background(color.gradient, in: RoundedRectangle(cornerRadius: size * 0.225, style: .continuous))
            .accessibilityHidden(true)
    }
}

/// Without that button, a sidebar dragged shut couldn't be opened again.
/// SwiftUI has no setting for it: `columnVisibility` doesn't stop the drag.
private struct OpenSidebar: NSViewRepresentable {
    final class Finder: NSView {
        override func viewDidMoveToWindow() {
            // A moment later it's in the split view.
            DispatchQueue.main.async { [weak self] in
                var view: NSView? = self
                while let next = view, !(next is NSSplitView) { view = next.superview }
                let controller = (view as? NSSplitView)?.delegate as? NSSplitViewController
                controller?.splitViewItems.first?.canCollapse = false
            }
        }
    }

    func makeNSView(context: Context) -> NSView { Finder() }
    func updateNSView(_ view: NSView, context: Context) {}
}

private extension View {
    /// The sidebar is always shown; there's nothing to hide it for.
    @ViewBuilder func hidingSidebarToggle() -> some View {
        if #available(macOS 14, *) {
            toolbar(removing: .sidebarToggle).background(OpenSidebar())
        } else {
            self
        }
    }

    @ViewBuilder func disablingSelection() -> some View {
        if #available(macOS 14, *) {
            selectionDisabled()
        } else {
            self
        }
    }
}
