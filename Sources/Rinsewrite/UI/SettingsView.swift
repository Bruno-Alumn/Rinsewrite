import Combine
import ServiceManagement
import SwiftUI

/// The settings window's pages, one per sidebar row (see MainWindow). Each is
/// a grouped Form of standard controls.
enum SettingsPage: String, CaseIterable, Identifiable {
    case rinse, words, shortcut, memory, general

    var id: Self { self }

    var title: String {
        switch self {
        case .rinse: "Rinse"
        case .words: "Words"
        case .shortcut: "Shortcut"
        case .memory: "Memory"
        case .general: "General"
        }
    }

    var sidebarSymbol: String {
        switch self {
        case .rinse: "drop.fill"
        case .words: "character.book.closed.fill"
        case .shortcut: "keyboard.fill"
        case .memory: "memorychip.fill"
        case .general: "gearshape.fill"
        }
    }

    /// The same families System Settings uses: the icon's blue for the app's own
    /// work, green for resources, gray for the rest.
    var color: Color {
        switch self {
        case .rinse, .words: .rinseBlue
        case .shortcut: .gray
        case .memory: .green
        case .general: .gray
        }
    }
}

struct SettingsPageView: View {
    let page: SettingsPage
    @ObservedObject var state: AppState

    var body: some View {
        Group {
            switch page {
            case .rinse: RinsePage(state: state)
            case .words: WordsPage(state: state)
            case .shortcut: ShortcutPage(state: state)
            case .memory: MemoryPage(state: state)
            case .general: GeneralPage(state: state)
            }
        }
        .formStyle(.grouped)
        .frame(minWidth: 440, maxWidth: .infinity, maxHeight: .infinity)
        .onAppear { state.refreshTrust() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            state.refreshTrust()
        }
    }
}

/// Shown at the top of a page only when something needs fixing.
private struct AttentionSection: View {
    @ObservedObject var state: AppState
    /// The Shortcut page says it under the shortcut.
    var isShortcutPage = false

    var body: some View {
        let status = state.status
        if status.needsAttention {
            Section {
                Label {
                    Text(status.title)
                    if let detail = status.detail { Text(detail) }
                } icon: {
                    Image(systemName: status.symbol)
                        .foregroundStyle(.orange)
                }
                if status == .notInstalled {
                    Button(Status.installActionTitle) { EngineClient.openInstaller() }
                        .frame(maxWidth: .infinity, alignment: .trailing)
                }
                if case .failed = status {
                    HStack {
                        Button("Reinstall Engine…") { state.engine.reinstall() }
                        Button("Try Again") { state.engine.restart() }
                    }
                    .frame(maxWidth: .infinity, alignment: .trailing)
                }
                if status == .needsAccess {
                    HStack {
                        Button("Reset…", action: confirmAccessibilityReset)
                        Button("Open System Settings") { Permissions.openSystemSettings() }
                    }
                    .frame(maxWidth: .infinity, alignment: .trailing)
                }
            }
        }
        if state.shortcutTaken, !isShortcutPage {
            Section {
                LabeledContent {
                    Button("Change Shortcut…") { MainWindow.shared.show(.shortcut) }
                } label: {
                    Label {
                        Text("Another app uses \(state.shortcut.display)")
                            .accessibilityLabel("Another app uses \(state.shortcut.spoken)")
                    } icon: {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(.orange)
                    }
                }
            }
        }
    }

    /// Already switched on in System Settings but still not allowed: a stale
    /// entry macOS won't match to this build. Clearing it brings the prompt back.
    private func confirmAccessibilityReset() {
        let alert = NSAlert()
        alert.messageText = "Reset Accessibility Access?"
        alert.informativeText = "Use this when Rinsewrite is switched on in System Settings › Privacy & Security › Accessibility but still can't rinse. Rinsewrite is removed from that list, then asks to be allowed again."
        let reset = alert.addButton(withTitle: "Reset")
        reset.hasDestructiveAction = true
        reset.keyEquivalent = "" // Return shouldn't take the access away
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        Permissions.reset()
    }
}

// MARK: - Rinse

struct RinsePage: View {
    @ObservedObject var state: AppState

    static func wholeFieldFooter(wholeField: Bool, shortcutTaken: Bool, shortcut: Shortcut) -> (display: String, spoken: String) {
        if shortcutTaken {
            let text = wholeField ? "If you select text, only that is rinsed." : "Only text you select is rinsed."
            return (text, text)
        }
        if wholeField {
            return (
                "Press \(shortcut.display) in any text field. If you select text, only that is rinsed.",
                "Press \(shortcut.spoken) in any text field. If you select text, only that is rinsed."
            )
        }
        return (
            "Select text in any app, then press \(shortcut.display).",
            "Select text in any app, then press \(shortcut.spoken)."
        )
    }

    var body: some View {
        Form {
            AttentionSection(state: state)

            Section {
                LevelSlider(title: "Grammar", value: $state.grammar, names: Levels.grammar,
                            low: "Leave mistakes", high: "Fully correct")
                LevelSlider(title: "Humanize", value: $state.humanize, names: Levels.humanize,
                            low: "Keep wording", high: "Casual, no AI tells")
            } footer: {
                formFooter(footer)
            }

            Section {
                Toggle("Rinse the whole field when nothing is selected", isOn: $state.wholeField)
            } footer: {
                let note = Self.wholeFieldFooter(wholeField: state.wholeField, shortcutTaken: state.shortcutTaken, shortcut: state.shortcut)
                formFooter(note.display)
                    .accessibilityLabel(note.spoken)
            }

            Section {
                TryItField(state: state)
            } header: {
                Text("Try It")
            } footer: {
                formFooter(state.engineState == .starting ? "You can try it once the language model has loaded."
                    : "Works in English, Spanish and French, and never translates.")
            }
        }
    }

    private var footer: String {
        Levels.grammarDetails[Levels.index(state.grammar, count: Levels.grammar.count)] + " "
            + Levels.humanizeDetails[Levels.index(state.humanize, count: Levels.humanize.count)]
    }
}

// MARK: - Words

private struct WordsPage: View {
    @ObservedObject var state: AppState
    @State private var typed = ""
    @FocusState private var typing: Bool

    var body: some View {
        Form {
            AttentionSection(state: state)
            // The explanation stays with the field: under a long list it
            // would be out of sight.
            Section {
                HStack {
                    TextField("New word", text: $typed, prompt: Text("A name or term, like “Siobhan”"))
                        .labelsHidden()
                        .focused($typing)
                        .onSubmit(add)
                    Button("Add", action: add)
                        .disabled(typed.allSatisfy(\.isWhitespace))
                }
            } footer: {
                formFooter("Rinsewrite never corrects these, and writes them with the capitals you give them here.")
            }
            if !state.words.isEmpty {
                Section(state.words.count == 1 ? "1 Word" : "\(state.words.count) Words") {
                    ForEach(state.words, id: \.self) { word in
                        HStack {
                            Text(word)
                                .textSelection(.enabled)
                            Spacer()
                            Button {
                                state.removeWord(word)
                            } label: {
                                Image(systemName: "minus.circle.fill")
                                    .foregroundStyle(.secondary)
                            }
                            .buttonStyle(.borderless)
                            .help("Remove \(word)")
                            .accessibilityLabel("Remove \(word)")
                        }
                    }
                }
            }
        }
    }

    private func add() {
        state.addWord(typed)
        typed = ""
        // Ready for the next word, also after a click on Add.
        typing = true
    }
}

// MARK: - Shortcut

struct ShortcutPage: View {
    @ObservedObject var state: AppState
    @State private var refusal: String?

    static func readyFooter(wholeField: Bool) -> (display: String, spoken: String) {
        let scope = wholeField ? "with text selected or not" : "on the text you select"
        return (
            "Works in any app, \(scope). Undo with ⌘Z in that app.",
            "Works in any app, \(scope). Undo with Command Z in that app."
        )
    }

    var body: some View {
        Form {
            AttentionSection(state: state, isShortcutPage: true)
            Section {
                LabeledContent("Rinse text") {
                    ShortcutRecorder(state: state, refusal: $refusal)
                }
            } footer: {
                if let refusal {
                    formFooter(refusal)
                        .accessibilityLabel(refusal == Shortcut.requirement ? Shortcut.spokenRequirement : refusal)
                } else if state.shortcutTaken {
                    HStack(alignment: .firstTextBaseline, spacing: 5) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .font(.footnote)
                            .foregroundStyle(.orange)
                            .accessibilityHidden(true)
                        formFooter("Another app uses \(state.shortcut.display). Choose different keys.")
                            .accessibilityLabel("Another app uses \(state.shortcut.spoken). Choose different keys.")
                    }
                } else {
                    let note = Self.readyFooter(wholeField: state.wholeField)
                    formFooter(note.display)
                        .accessibilityLabel(note.spoken)
                }
            }
        }
    }
}

// MARK: - Memory

struct MemoryPage: View {
    @ObservedObject var state: AppState
    @ObservedObject var window: MainWindow = .shared
    @State private var memoryMB: Int?

    private var shouldPoll: Bool { window.isVisible || Snapshot.isRequested }

    /// "1.4 GB", "312 MB"
    static func inWords(_ megabytes: Int) -> String {
        megabytes < 1000 ? "\(megabytes) MB" : "\((Double(megabytes) / 1024).formatted(.number.precision(.fractionLength(1)))) GB"
    }

    var body: some View {
        Form {
            AttentionSection(state: state)
            Section {
                LabeledContent("Language model", value: "LFM3 1.7B, 4-bit, on this Mac")
                LabeledContent("Memory in use") {
                    HStack {
                        Text(memoryMB.map(Self.inWords) ?? "Not running")
                        Button("Free Now") { state.freeMemory() }
                            .disabled(state.engineState != .ready)
                            .accessibilityLabel("Free memory now")
                    }
                }
                Picker("Free memory when idle", selection: $state.idleUnloadMinutes) {
                    Text("Never").tag(0)
                    Text("After 5 Minutes").tag(5)
                    Text("After 10 Minutes").tag(10)
                    Text("After 30 Minutes").tag(30)
                    Text("After 1 Hour").tag(60)
                }
            } footer: {
                formFooter("With its memory freed, Rinsewrite uses about \(Self.inWords(300)) instead of \(Self.inWords(1434)), and the next rinse takes a moment longer.")
            }
        }
        .task(id: shouldPoll) {
            guard shouldPoll else { return }
            while !Task.isCancelled {
                let mb = state.engineMemoryMB()
                if mb != memoryMB { memoryMB = mb }
                try? await Task.sleep(for: .seconds(2))
            }
        }
    }
}

// MARK: - General

private struct GeneralPage: View {
    @ObservedObject var state: AppState
    @ObservedObject var updater = Updater.shared

    var body: some View {
        Form {
            AttentionSection(state: state)
            Section {
                Toggle("Open Rinsewrite at login", isOn: $state.opensAtLogin)
                if state.loginItem == .blocked || state.loginItemFailed {
                    LabeledContent {
                        Button("Open System Settings") { SMAppService.openSystemSettingsLoginItems() }
                    } label: {
                        Text(state.loginItem == .blocked ? "macOS needs your approval" : "macOS couldn't change this")
                            .foregroundStyle(.secondary)
                    }
                }
            }
            Section {
                LabeledContent("Accessibility access") {
                    // The button for this is in the banner above.
                    Label(state.accessibilityTrusted ? "Allowed" : "Not allowed",
                          systemImage: state.accessibilityTrusted ? "checkmark.circle.fill" : "xmark.circle.fill")
                        .foregroundStyle(.secondary)
                }
            }
            Section {
                Toggle("Check automatically", isOn: $updater.checksAutomatically)
                UpdateStatusView(updater: updater)
                if let release = updater.availableRelease, case let changes = release.changes, !changes.isEmpty {
                    UpdateChangesView(changes: changes).id(release.tagName)
                }
            } header: {
                Text("Updates")
            } footer: {
                if updater.availableRelease != nil && Updater.isAdHocSigned {
                    formFooter("After updating, macOS may ask you to allow Accessibility access again.")
                }
            }
            // A row each: side by side, their titles were cut off in a
            // narrow window.
            Section {
                LabeledContent("Welcome window") {
                    Button("Show") { WelcomeWindow.shared.show() }
                        .accessibilityLabel("Show Welcome window")
                }
                LabeledContent("Engine log") {
                    Button("Open") { NSWorkspace.shared.open(EngineClient.logURL) }
                        .disabled(!EngineClient.hasLog)
                        .accessibilityLabel("Open engine log")
                }
                LabeledContent("Something not working?") {
                    Button("Report a Problem…", action: report)
                }
            }
        }
        .onAppear { state.refreshLoginItem() }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            state.refreshLoginItem()
        }
    }

    /// A new GitHub issue with the versions filled in.
    private func report() {
        let os = ProcessInfo.processInfo.operatingSystemVersionString
        let body = "**Rinsewrite** \(AppVersion.current), macOS \(os)\n\n**What happened:**\n\n**What you expected:**\n"
        var url = URLComponents(string: "https://github.com/Bruno-Alumn/Rinsewrite/issues/new")!
        url.queryItems = [URLQueryItem(name: "body", value: body)]
        if let link = url.url { NSWorkspace.shared.open(link) }
    }
}
