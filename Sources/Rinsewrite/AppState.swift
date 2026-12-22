import AppKit
import Combine
import ServiceManagement

/// Settings, the engine and the rinse itself. The menu and the settings
/// window both read `status`.
@MainActor
final class AppState: ObservableObject {
    static let shared = AppState()

    let engine = EngineClient()
    private let defaults = UserDefaults.standard

    @Published var grammar: Double { didSet { defaults.set(grammar, forKey: "grammar"); slidersChanged() } }
    @Published var humanize: Double { didSet { defaults.set(humanize, forKey: "humanize"); slidersChanged() } }
    /// With nothing selected, select the whole field (⌘A) and rinse all of it.
    @Published var wholeField: Bool { didSet { defaults.set(wholeField, forKey: "wholeField") } }
    /// Names and terms to write exactly like this, in alphabetical order.
    @Published private(set) var words: [String] { didSet { defaults.set(words, forKey: "words") } }
    /// Minutes without a rinse before the model is unloaded; 0 means never.
    @Published var idleUnloadMinutes: Int { didSet { defaults.set(idleUnloadMinutes, forKey: "idleUnloadMinutes"); resetIdleTimer() } }
    @Published var shortcut: Shortcut {
        didSet {
            defaults.set(try? JSONEncoder().encode(shortcut), forKey: "shortcut")
            registerHotKey()
        }
    }

    @Published private(set) var accessibilityTrusted = Permissions.isTrusted
    @Published private(set) var engineState: EngineClient.State = .starting
    @Published private(set) var rinsing = false
    @Published private(set) var note: String?
    /// The note says why a rinse failed; the menu bar icon shows a "!" with it.
    @Published private(set) var noteIsProblem = false
    @Published private(set) var shortcutTaken = false

    private var hotKey: GlobalHotKey?
    private var idleTimer: Timer?
    private var setupTimer: Timer?
    private var activity: NSObjectProtocol?
    private var warmWork: DispatchWorkItem?
    private var noteWork: DispatchWorkItem?
    private var pinnedForSnapshot = false

    nonisolated static let maxCharacters = 6000

    private init() {
        Self.migrateFromTextFix()
        grammar = defaults.object(forKey: "grammar") as? Double ?? 0.5
        humanize = defaults.object(forKey: "humanize") as? Double ?? 0.5
        wholeField = defaults.object(forKey: "wholeField") as? Bool ?? true
        words = defaults.stringArray(forKey: "words") ?? []
        idleUnloadMinutes = defaults.integer(forKey: "idleUnloadMinutes")
        if let data = defaults.data(forKey: "shortcut"), let saved = try? JSONDecoder().decode(Shortcut.self, from: data) {
            shortcut = saved
        } else {
            shortcut = .standard
        }
    }

    var status: Status {
        if !accessibilityTrusted { return .needsAccess }
        if rinsing { return .rinsing }
        switch engineState {
        case .notInstalled: return .notInstalled
        case .starting: return .loading
        case .unloaded: return .unloaded
        case .failed(let message): return .failed(message)
        case .ready: return .ready(note: note, isProblem: noteIsProblem)
        }
    }

    func startUp() {
        engine.onStateChange = { [weak self] state in
            guard let self else { return }
            self.engineState = state
            if state == .ready {
                self.resetIdleTimer()
                // The "!" from pressing the shortcut too early.
                if self.note == nil { self.noteIsProblem = false }
            }
            if state == .notInstalled { self.checkSetup() }
        }
        if CommandLine.arguments.contains("--health-check") {
            engineState = .notInstalled
        } else {
            engine.start(grammar: grammar, humanize: humanize)
        }
        registerHotKey()
        checkSetup()
    }

    /// Neither a new Accessibility grant nor a finished engine install is
    /// announced, so this checks: often while one of them is missing, once a
    /// minute otherwise.
    private func checkSetup() {
        refreshTrust()
        startEngineIfInstalled()
        let waiting = !accessibilityTrusted || engineState == .notInstalled
        setupTimer?.invalidate()
        setupTimer = Timer.scheduledTimer(withTimeInterval: waiting ? 2 : 60, repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.checkSetup() }
        }
        setupTimer?.tolerance = waiting ? 0.5 : 30
    }

    func shutDown() {
        TextReplacer.restoreNow()
        engine.stop()
    }

    /// Starts the engine once Install Engine… finishes; until then a rinse
    /// can't run, so there's nothing else to wait on.
    private func startEngineIfInstalled() {
        guard engineState == .notInstalled, !pinnedForSnapshot,
              !CommandLine.arguments.contains("--health-check"), EngineClient.isInstalled else { return }
        engineState = .starting
        engine.start(grammar: grammar, humanize: humanize)
    }

    /// For `--snapshot`: shows the window as it looks once everything is set up.
    func showReadyForSnapshot() {
        pinnedForSnapshot = true
        engineState = .ready
        accessibilityTrusted = true
    }

    func refreshTrust() {
        guard !pinnedForSnapshot else { return }
        let trusted = Permissions.isTrusted
        guard trusted != accessibilityTrusted else { return }
        accessibilityTrusted = trusted
        if !trusted, setupTimer != nil { checkSetup() } // watch for it coming back
    }

    private func registerHotKey() {
        hotKey = nil
        hotKey = GlobalHotKey(shortcut) { [weak self] in
            DispatchQueue.main.async { self?.rinse() }
        }
        shortcutTaken = hotKey == nil
    }

    /// While a recorder listens, the shortcut is released so its keys can be recorded.
    func pauseHotKey(_ paused: Bool) {
        if paused { hotKey = nil } else { registerHotKey() }
    }

    // MARK: Rinsing

    /// Rinse the selection (or the whole field) in the app in front.
    func rinse() {
        guard !rinsing else { return }
        refreshTrust()
        guard accessibilityTrusted else {
            Permissions.requestIfNeeded()
            return
        }
        guard status.canRinse else { return fail(nil) } // the status line already says why
        guard !TextReplacer.frontIsTerminal else { return fail("Rinsing doesn't work in a terminal") }
        rinsing = true
        // Without this, macOS may slow down the timers of an app with no windows.
        activity = ProcessInfo.processInfo.beginActivity(
            options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical], reason: "Rinsing")
        let started = Date()
        let target = TextReplacer.frontApp
        // Puts things back as they were when there's nothing to paste.
        func putBack() {
            TextReplacer.restoreNow()
            if TextReplacer.frontApp == target { TextReplacer.deselect() }
        }
        let copiedLate = "This app was slow to copy, so nothing was changed. Try again"
        TextReplacer.copy(wholeField: wholeField) { [weak self] copied in
            guard let self else { return }
            guard case .text(let text) = copied else {
                putBack()
                switch copied {
                case .clipboardBusy: return self.fail("Couldn't read your clipboard. Try again, or copy something else")
                case .late: return self.fail(copiedLate)
                default: return self.fail(self.wholeField ? "No text found here" : "Nothing selected")
                }
            }
            guard text.count <= Self.maxCharacters else {
                putBack()
                return self.fail("Too long to rinse: \(text.count) characters, \(Self.maxCharacters) at most")
            }
            self.engine.rinse(text, grammar: self.grammar, humanize: self.humanize, words: self.words) { result in
                switch result {
                case .success(let rinsed):
                    let ms = Int(Date().timeIntervalSince(started) * 1000)
                    guard rinsed != text else {
                        putBack()
                        return self.finish(note: "nothing to change (\(ms) ms)")
                    }
                    TextReplacer.confirmCopy { isConfirmed in
                        if TextReplacer.frontApp != target {
                            // ⌘V would land in whatever is in front now.
                            putBack()
                            self.fail("You switched apps, so nothing was pasted")
                        } else if TextReplacer.hasNewCopy {
                            TextReplacer.restoreNow() // which keeps the new copy
                            self.fail("You copied something else, so nothing was pasted")
                        } else if !isConfirmed {
                            putBack()
                            self.fail(copiedLate)
                        } else {
                            TextReplacer.paste(rinsed)
                            self.finish(note: "rinsed in \(ms) ms")
                        }
                    }
                case .failure(let error):
                    putBack()
                    self.fail(error.localizedDescription)
                }
            }
        }
    }

    /// Rinses text typed into the settings window's Try It field.
    func rinsePreview(_ text: String, completion: @escaping (String) -> Void) {
        engine.rinse(text, grammar: grammar, humanize: humanize, words: words) { result in
            switch result {
            case .success(let rinsed): completion(rinsed)
            case .failure(let error): completion("(\(error.localizedDescription))")
            }
        }
    }

    /// Adds a word, or changes its capitals if it's already on the list.
    func addWord(_ typed: String) {
        let word = typed.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard !word.isEmpty else { return }
        words = (words.filter { $0.lowercased() != word.lowercased() } + [word])
            .sorted { $0.localizedStandardCompare($1) == .orderedAscending }
    }

    func removeWord(_ word: String) {
        words.removeAll { $0 == word }
    }

    private func finish(note: String) {
        stopRinsing()
        show(note)
    }

    private func stopRinsing() {
        rinsing = false
        activity.map(ProcessInfo.processInfo.endActivity)
        activity = nil
        resetIdleTimer()
    }

    private func fail(_ message: String?) {
        stopRinsing()
        NSSound.beep()
        show(message, isProblem: true)
    }

    /// A short note on the status line that fades after a while.
    private func show(_ text: String?, isProblem: Bool = false) {
        note = text
        noteIsProblem = isProblem
        noteWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            self?.note = nil
            self?.noteIsProblem = false
        }
        noteWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 8, execute: work)
    }

    // MARK: Memory

    /// Pre-fills the prompt for the new slider position shortly after it
    /// settles, so the next rinse doesn't wait for it.
    private func slidersChanged() {
        warmWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self, self.engineState == .ready || self.engineState == .unloaded else { return }
            self.engine.warm(grammar: self.grammar, humanize: self.humanize)
            self.resetIdleTimer()
        }
        warmWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: work)
    }

    private func resetIdleTimer() {
        idleTimer?.invalidate()
        idleTimer = nil
        guard idleUnloadMinutes > 0 else { return }
        idleTimer = Timer.scheduledTimer(withTimeInterval: TimeInterval(idleUnloadMinutes * 60), repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.freeMemory() }
        }
    }

    func freeMemory() {
        guard !rinsing, engineState == .ready else { return }
        engine.unload()
    }

    /// The engine's resident memory in MB, or nil when it isn't running.
    func engineMemoryMB() -> Int? {
        guard let pid = engine.pid else { return nil }
        var info = rusage_info_v4()
        let ok = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) {
                proc_pid_rusage(pid, RUSAGE_INFO_V4, $0)
            }
        }
        guard ok == 0 else { return nil }
        return Int(info.ri_phys_footprint / 1_048_576)
    }

    // MARK: Login

    var opensAtLogin: Bool {
        get { SMAppService.mainApp.status == .enabled }
        set {
            do {
                if newValue { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
            } catch {
                rlog.error("login item: \(error.localizedDescription, privacy: .public)")
            }
            objectWillChange.send()
        }
    }

    // MARK: Migration

    /// Settings from the app's working name, TextFix, carried over once.
    private static func migrateFromTextFix() {
        let defaults = UserDefaults.standard
        guard !defaults.bool(forKey: "migratedFromTextFix"),
              let old = UserDefaults(suiteName: "local.textfix") else { return }
        defaults.set(true, forKey: "migratedFromTextFix")
        for key in ["grammar", "humanize", "idleUnloadMinutes"] {
            if let value = old.object(forKey: key) { defaults.set(value, forKey: key) }
        }
        if let value = old.object(forKey: "autoSelect") { defaults.set(value, forKey: "wholeField") }
    }
}
