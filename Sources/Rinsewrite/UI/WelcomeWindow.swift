import AppKit
import SwiftUI

/// Shown on first launch until the user clicks Done (or closes it). It covers
/// what a menu bar app can't show on its own: that it lives in the menu
/// bar, the shortcut, and that it needs Accessibility access.
@MainActor
final class WelcomeWindow: NSObject, NSWindowDelegate {
    static let shared = WelcomeWindow()

    private nonisolated static let finishedKey = "hasFinishedWelcome"
    private let defaults: UserDefaults
    private var window: NSWindow?

    init(defaults: UserDefaults = .app) {
        self.defaults = defaults
        super.init()
    }

    nonisolated static func isNeeded(defaults: UserDefaults = .app) -> Bool {
        !defaults.bool(forKey: finishedKey)
    }

    func show(askingForAccess: Bool = false) {
        let window = self.window ?? makeWindow()
        self.window = window
        NSApp.setActivationPolicy(.regular)
        window.setContentSize(window.contentViewController?.view.fittingSize ?? window.frame.size)
        if !window.isVisible { window.center() } // or it would leave the place you gave it
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        // macOS's Accessibility prompt, after the window: asked any earlier,
        // the window opens over it and hides its buttons.
        if askingForAccess && !Permissions.isTrusted {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                _ = Permissions.requestIfNeeded()
                NSApp.deactivate()
            }
        }
    }

    private func makeWindow() -> NSWindow {
        let host = NSHostingController(rootView: WelcomeView(state: AppState.shared) { [weak self] in
            self?.window?.close()
        })
        host.sizingOptions = .preferredContentSize
        let window = NSWindow(contentViewController: host)
        window.title = "Welcome to Rinsewrite"
        window.titleVisibility = .hidden
        window.styleMask = [.titled, .closable]
        window.isReleasedWhenClosed = false
        window.delegate = self
        return window
    }

    func windowWillClose(_ notification: Notification) {
        defaults.set(true, forKey: Self.finishedKey)
        MainWindow.backToMenuBar(closing: notification.object as? NSWindow)
    }
}

struct WelcomeView: View {
    enum PrimaryAction: Equatable {
        case openSettings, installEngine, done
    }

    static func primaryAction(isTrusted: Bool, model: Status) -> PrimaryAction {
        if !isTrusted { return .openSettings }
        if model == .notInstalled { return .installEngine }
        return .done
    }

    static func readyFooter(wholeField: Bool, shortcut: Shortcut) -> (display: String, spoken: String) {
        let lead = wholeField ? "Select text, or click into a text field," : "Select text"
        return (
            "\(lead) and press \(shortcut.display). Undo with ⌘Z.",
            "\(lead) and press \(shortcut.spoken). Undo with Command Z."
        )
    }

    @ObservedObject var state: AppState
    let done: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            VStack(spacing: 10) {
                Image(nsImage: NSApp.applicationIconImage)
                    .resizable()
                    .frame(width: 64, height: 64)
                    .accessibilityHidden(true)
                VStack(spacing: 4) {
                    Text("Welcome to Rinsewrite")
                        .font(.title2.bold())
                    Text("Fixes what you type, in any app, with one shortcut.")
                        .foregroundStyle(.secondary)
                }
                .multilineTextAlignment(.center)
                .accessibilityElement(children: .combine)
                .accessibilityAddTraits(.isHeader)
            }
            .padding(.top, 24)
            .padding(.horizontal, 20)

            Form {
                Section {
                    LabeledContent {
                        if state.accessibilityTrusted {
                            Label {
                                Text("Allowed")
                            } icon: {
                                Image(systemName: "checkmark.circle.fill")
                                    .foregroundStyle(.green)
                            }
                        } else {
                            Button("Open System Settings") { Permissions.openSystemSettings() }
                                .buttonStyle(.borderedProminent)
                                .keyboardShortcut(.defaultAction)
                        }
                    } label: {
                        Label { Text("Accessibility access") } icon: {
                            SettingsIcon(symbol: accessSymbol, color: .blue)
                        }
                    }
                } footer: {
                    formFooter("Rinsewrite needs this to copy your text and paste the rinsed version back. Nothing you type leaves your Mac.")
                }

                Section {
                    LabeledContent {
                        if state.shortcutTaken {
                            HStack {
                                Image(systemName: "exclamationmark.triangle.fill")
                                    .foregroundStyle(.orange)
                                    .accessibilityHidden(true)
                                Button("Change Shortcut…") { MainWindow.shared.show(.shortcut) }
                            }
                        } else {
                            Text(state.shortcut.display)
                                .font(.body.monospaced())
                                .accessibilityLabel(state.shortcut.spoken)
                        }
                    } label: {
                        Label {
                            Text("Rinse text")
                            if state.shortcutTaken {
                                Text("Another app uses \(state.shortcut.display)")
                                    .accessibilityLabel("Another app uses \(state.shortcut.spoken)")
                            }
                        } icon: {
                            SettingsIcon(symbol: SettingsPage.shortcut.sidebarSymbol, color: SettingsPage.shortcut.color)
                        }
                    }
                    LabeledContent {
                        if model == .notInstalled {
                            installButton
                        } else if model == .loading() {
                            HStack(spacing: 6) {
                                ProgressView().controlSize(.small).accessibilityHidden(true)
                                Text("Loading…")
                                    .foregroundStyle(.secondary)
                            }
                        } else if case .failed = model {
                            HStack {
                                Text("Stopped")
                                    .foregroundStyle(.secondary)
                                Button("Try Again") { state.engine.restart() }
                            }
                        } else {
                            Text(model.title)
                                .foregroundStyle(.secondary)
                        }
                    } label: {
                        Label { Text("Language model") } icon: {
                            SettingsIcon(symbol: SettingsPage.memory.sidebarSymbol, color: SettingsPage.memory.color)
                        }
                    }
                } footer: {
                    VStack(spacing: 6) {
                        if model == .notInstalled, let detail = model.detail {
                            formFooter(detail)
                        }
                        if case .failed(let message) = model {
                            formFooter(message)
                            // Before access is granted, Settings asks for that instead.
                            if state.accessibilityTrusted { formFooter("If it keeps stopping, reinstall it in Settings.") }
                        } else if model != .notInstalled, !state.shortcutTaken {
                            let note = Self.readyFooter(wholeField: state.wholeField, shortcut: state.shortcut)
                            formFooter(note.display)
                                .accessibilityLabel(note.spoken)
                        }
                    }
                }
            }
            .formStyle(.grouped)
            .scrollDisabled(true)
            .fixedSize(horizontal: false, vertical: true)

            HStack {
                Text("You'll find Rinsewrite in the menu bar.")
                    .foregroundStyle(.secondary)
                Spacer()
                if primaryAction == .done {
                    Button("Done", action: done)
                        .buttonStyle(.borderedProminent)
                        .keyboardShortcut(.defaultAction)
                } else {
                    Button("Done", action: done)
                }
            }
            .padding([.horizontal, .bottom], 20)
        }
        .frame(width: 460)
        .onAppear { state.refreshTrust() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            state.refreshTrust()
        }
    }

    private var primaryAction: PrimaryAction {
        Self.primaryAction(isTrusted: state.accessibilityTrusted, model: model)
    }

    /// The next step once access is granted, so that's when it stands out.
    @ViewBuilder private var installButton: some View {
        if primaryAction == .installEngine {
            Button(Status.installActionTitle) { EngineClient.openInstaller() }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
        } else {
            Button(Status.installActionTitle) { EngineClient.openInstaller() }
        }
    }

    /// "accessibility" came with macOS 14; before that the figure had no circle.
    private var accessSymbol: String {
        if #available(macOS 14, *) { return "accessibility" }
        return "figure.arms.open"
    }

    /// The model's own state: `state.status` says only that access is missing
    /// until it's granted.
    private var model: Status {
        switch state.engineState {
        case .notInstalled: .notInstalled
        case .starting: .loading()
        case .failed(let message): .failed(message)
        case .ready, .unloaded: state.rinsing ? .rinsing : .ready(note: nil)
        }
    }
}
