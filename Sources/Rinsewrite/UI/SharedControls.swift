import SwiftUI

/// Controls used in the settings and welcome windows that SwiftUI doesn't
/// provide as is.

/// Section footer text in the standard footnote style, leading-aligned as
/// in System Settings.
func formFooter(_ text: String) -> some View {
    Text(text)
        .font(.footnote)
        .foregroundStyle(.secondary)
        .multilineTextAlignment(.leading)
        .fixedSize(horizontal: false, vertical: true)
        .frame(maxWidth: .infinity, alignment: .leading)
}

extension String {
    /// For a message shown as a sentence: some have a period, some don't.
    var endingInPeriod: String { last?.isLetter == true ? self + "." : self }
}

/// Has VoiceOver say something that changed away from where it is.
func announce(_ message: String) {
    guard let app = NSApp else { return }
    NSAccessibility.post(element: app, notification: .announcementRequested,
                         userInfo: [.announcement: message, .priority: NSAccessibilityPriorityLevel.high.rawValue])
}

/// A stepped slider with the current step's name beside its title. What each
/// end means goes under it, so that sliders above each other line up.
struct LevelSlider: View {
    let title: String
    @Binding var value: Double
    let names: [String]
    let low: String
    let high: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(title)
                Spacer()
                Text(Levels.name(value, in: names))
                    .foregroundStyle(.secondary)
            }
            .accessibilityHidden(true)
            Slider(value: Binding(
                get: { value },
                set: {
                    let snapped = Levels.value(Levels.index($0, count: names.count), count: names.count)
                    if snapped != value { value = snapped }
                }
            ), in: 0...1, step: 1 / Double(names.count - 1)) {
                Text(title)
            }
            .labelsHidden()
            .accessibilityValue(Levels.name(value, in: names))
            HStack {
                Text(low)
                Spacer()
                Text(high)
            }
            .font(.caption)
            .foregroundStyle(.secondary)
            .accessibilityHidden(true)
        }
    }
}

/// What Try It does with the text typed in it.
@MainActor
final class TryIt: ObservableObject {
    enum Outcome: Equatable {
        case rinsed(String), unchanged, problem(String)

        init(_ result: Result<String, Error>, of typed: String) {
            switch result {
            case .success(typed): self = .unchanged
            case .success(let rinsed): self = .rinsed(rinsed)
            case .failure(let error):
                // The menu's notes end without a period.
                self = .problem(error.localizedDescription.endingInPeriod)
            }
        }

        var spoken: String {
            switch self {
            case .rinsed(let text): text
            case .unchanged: "Nothing to change"
            case .problem(let message): message
            }
        }
    }

    @Published var text = "" { didSet { if text != oldValue { changed() } } }
    @Published private(set) var outcome: Outcome?
    @Published private(set) var busy = false

    /// The keyboard stays in the field, so VoiceOver wouldn't come across the result.
    var announce: (String) -> Void = Rinsewrite.announce
    private let canRinse: () -> Bool
    private let rinse: (String, @escaping (Result<String, Error>) -> Void) -> Void
    /// Counts the edits: an answer to an earlier text isn't shown.
    private var edits = 0

    init(outcome: Outcome? = nil, canRinse: @escaping () -> Bool,
         rinse: @escaping (String, @escaping (Result<String, Error>) -> Void) -> Void) {
        self.outcome = outcome
        self.canRinse = canRinse
        self.rinse = rinse
    }

    var canRun: Bool { !busy && canRinse() && !text.allSatisfy(\.isWhitespace) }

    func run() {
        guard canRun else { return }
        busy = true
        outcome = nil
        let typed = text, edit = edits
        rinse(typed) { [weak self] result in
            guard let self, edit == self.edits else { return }
            self.busy = false
            let outcome = Outcome(result, of: typed)
            self.outcome = outcome
            self.announce(outcome.spoken)
        }
    }

    /// The text or a slider changed: the result, or the one still to come, was for
    /// what was there before.
    func changed() {
        edits += 1
        if outcome != nil { outcome = nil }
        if busy { busy = false }
    }
}

/// A field to try the current settings without leaving the window. What's
/// typed isn't kept.
struct TryItField: View {
    @ObservedObject var state: AppState
    @StateObject private var tryIt: TryIt

    init(state: AppState, outcome: TryIt.Outcome? = nil) {
        self.state = state
        _tryIt = StateObject(wrappedValue: TryIt(outcome: outcome, canRinse: { state.canPreview },
                                                 rinse: { state.rinsePreview($0, completion: $1) }))
    }

    var body: some View {
        HStack {
            TextField("Try it", text: $tryIt.text, prompt: Text("Type something messy, like “i dont thinl so tbh”"))
                .labelsHidden()
                .onSubmit(tryIt.run)
            if tryIt.busy {
                ProgressView().controlSize(.small).accessibilityLabel("Rinsing")
            }
            Button("Rinse", action: tryIt.run)
                .disabled(!tryIt.canRun)
        }
        .onChange(of: state.grammar) { _ in tryIt.changed() }
        .onChange(of: state.humanize) { _ in tryIt.changed() }
        switch tryIt.outcome {
        case .rinsed(let rinsed):
            Text(rinsed)
                .textSelection(.enabled)
                .fixedSize(horizontal: false, vertical: true)
        case .unchanged:
            Text("Nothing to change")
                .foregroundStyle(.secondary)
        case .problem(let message):
            Label(message, systemImage: "exclamationmark.triangle")
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        case nil:
            EmptyView()
        }
    }
}

/// Records a new shortcut: click, then press the keys. Esc cancels.
struct ShortcutRecorder: View {
    @ObservedObject var state: AppState
    @Binding var refusal: String?
    var title = "Rinse text"
    @State private var monitor: Any?

    var body: some View {
        HStack(spacing: 6) {
            if monitor == nil && state.shortcut != .standard {
                Button {
                    state.shortcut = .standard
                } label: {
                    Image(systemName: "arrow.counterclockwise.circle.fill")
                        .foregroundStyle(.secondary)
                }
                .buttonStyle(.borderless)
                .help("Reset to \(Shortcut.standard.display)")
                .accessibilityLabel("Reset Shortcut for \(title)")
            }
            Button {
                monitor == nil ? start() : stop()
            } label: {
                Text(monitor == nil ? state.shortcut.display : "Press keys…")
                    .frame(minWidth: 76)
            }
            .accessibilityLabel(monitor == nil ? title : "Recording \(title)")
            .accessibilityValue(monitor == nil ? state.shortcut.spoken : "Press the new keys")
        }
        .onDisappear { stop() }
        // Recording releases the shortcut; don't leave it off when focus leaves
        // this window or a menu opens, where key presses never reach the recorder.
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didResignActiveNotification)) { _ in stop() }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didResignKeyNotification)) { _ in stop() }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.willCloseNotification)) { _ in stop() }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didMiniaturizeNotification)) { _ in stop() }
        .onReceive(NotificationCenter.default.publisher(for: NSMenu.didBeginTrackingNotification)) { _ in stop() }
    }

    enum KeyAction: Equatable {
        case ignore
        case cancel
        case record(Shortcut)
        case refuse(String)
    }

    static func action(for event: NSEvent) -> KeyAction {
        if event.isARepeat { return .ignore }
        if event.keyCode == 53 { return .cancel } // Esc
        if let recorded = Shortcut(event: event) { return .record(recorded) }
        return .refuse(Shortcut.requirement)
    }

    private func start() {
        refusal = nil
        state.pauseHotKey(true)
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            switch Self.action(for: event) {
            case .ignore:
                break
            case .cancel:
                stop()
            case .record(let recorded):
                state.shortcut = recorded
                stop()
                announce(state.shortcutTaken ? "Another app uses \(recorded.spoken)" : "Shortcut set to \(recorded.spoken)")
            case .refuse(let message):
                NSSound.beep()
                refusal = message
                announce(message == Shortcut.requirement ? Shortcut.spokenRequirement : message)
            }
            return nil
        }
    }

    private func stop() {
        guard let monitor else { return }
        NSEvent.removeMonitor(monitor)
        self.monitor = nil
        refusal = nil
        state.pauseHotKey(false)
    }
}

/// The settings window's update row: current version, check status, and
/// the button that matches it.
struct UpdateStatusView: View {
    @ObservedObject var updater: Updater

    var body: some View {
        LabeledContent {
            controls
        } label: {
            Text("Version \(AppVersion.current)")
            Text(statusText)
        }
    }

    private var statusText: String {
        switch updater.status {
        case .idle: "Checks GitHub for new releases."
        case .checking: "Checking…"
        case .upToDate: "You're up to date."
        case .available(let release): "Version \(release.version) is available."
        case .downloading: "Downloading…"
        case .installing: "Installing…"
        case .needsReopening: "Updated. Quit and reopen Rinsewrite to finish."
        case .failed(let message), .installFailed(_, let message): message
        }
    }

    @ViewBuilder private var controls: some View {
        switch updater.status {
        case .checking, .downloading, .installing:
            ProgressView().controlSize(.small).accessibilityHidden(true) // the text says it
        case .needsReopening:
            Button("Quit Rinsewrite") { NSApp.terminate(nil) }
        case .available(let release):
            HStack {
                Button("Release Notes") { NSWorkspace.shared.open(release.pageURL) }
                Button("Install and Relaunch") { Task { await updater.install(release) } }
                    .buttonStyle(.borderedProminent)
            }
        case .installFailed(let release, _):
            HStack {
                Button("Try Again") { Task { await updater.install(release) } }
                Button("Download from GitHub") { NSWorkspace.shared.open(release.pageURL) }
                    .buttonStyle(.borderedProminent)
            }
        default:
            Button("Check Now") { Task { await updater.check(userInitiated: true) } }
        }
    }
}

/// What an update changes: the first few changes, and the rest on request.
struct UpdateChangesView: View {
    let changes: [String]
    @State var showsAll = false

    /// The changes to show before "Show All": whole ones, and never all but one.
    static func first(of changes: [String]) -> [String] {
        changes.count > 4 ? Array(changes.prefix(3)) : changes
    }

    var body: some View {
        let first = Self.first(of: changes)
        let shown = showsAll ? changes : first
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(shown.enumerated()), id: \.offset) { _, change in
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text("•").accessibilityHidden(true)
                    Text(change).fixedSize(horizontal: false, vertical: true)
                }
            }
            .foregroundStyle(.secondary)
            if first.count < changes.count {
                Button(showsAll ? "Show Fewer" : "Show All \(changes.count) Changes") { showsAll.toggle() }
                    .buttonStyle(.link)
            }
        }
        .font(.callout)
    }
}
