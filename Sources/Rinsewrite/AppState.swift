import AppKit
import Combine
import ServiceManagement

/// Whether macOS opens Rinsewrite when you log in.
enum LoginItem: Equatable {
    case on, off
    /// macOS wants your approval first, which you give in System Settings.
    case blocked

    static var current: LoginItem {
        switch SMAppService.mainApp.status {
        case .enabled: .on
        case .requiresApproval: .blocked
        default: .off
        }
    }
}

/// Settings, the engine and the rinse itself. The menu and the settings
/// window both read `status`.
@MainActor
final class AppState: ObservableObject {
    static let shared = AppState()

    let engine: EngineClient
    private let defaults: UserDefaults
    private let beep: () -> Void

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
            if !recordingShortcut {
                registerHotKey()
                if setupTimer != nil { checkSetup() } // tries again while the keys are taken
            }
        }
    }

    @Published private(set) var accessibilityTrusted = Permissions.isTrusted
    @Published private(set) var engineState: EngineClient.State = .starting {
        didSet {
            guard engineState == .starting, oldValue != .starting else { return }
            // It starts again a second after a crash: that the rinse failed with it stays, or nobody would see it.
            let hasCrashed = oldValue == .ready || oldValue == .unloaded
            if !(hasCrashed && noteIsAboutEngine) { show(nil) }
        }
    }
    @Published private(set) var rinsing = false
    /// The shortcut was pressed while the model loads; see EarlyPress.
    @Published private(set) var isWaitingToRinse = false
    @Published private(set) var note: String?
    /// The note says why a rinse failed; the menu bar icon shows a "!" with it.
    @Published private(set) var noteIsProblem = false
    private var noteIsAboutEngine = false
    @Published private(set) var shortcutTaken = false
    @Published private(set) var loginItem = LoginItem.current
    /// macOS refused the last change to it.
    @Published private(set) var loginItemFailed = false

    let earlyPress = EarlyPress()
    /// Ends the wait once the menu has closed.
    private var endOfWait: DispatchWorkItem?
    private var hotKey: AnyObject?
    var makeHotKey: (Shortcut, @escaping () -> Void) -> AnyObject? = { GlobalHotKey($0, action: $1) }
    var idleMenuRetryDelay: TimeInterval = 1
    private var idleTimer: Timer?
    private var setupTimer: Timer?
    private var recordingShortcut = false
    private var activity: NSObjectProtocol?
    private var warmWork: DispatchWorkItem?
    private var noteWork: DispatchWorkItem?
    private var pinnedForSnapshot = false
    /// A slider moved while the engine wasn't there to prepare for it.
    private var warmWhenReady = false
    private static let isHealthCheck = CommandLine.arguments.contains("--health-check")

    nonisolated static let maxCharacters = 6000

    nonisolated static func tooLong(_ count: Int) -> String {
        "Too long to rinse: \(count) characters, \(maxCharacters) at most"
    }

    var canPreview: Bool {
        engineState == .ready || engineState == .unloaded
    }

    /// The tests have settings and an engine of their own.
    init(defaults: UserDefaults = .app, engine: EngineClient = EngineClient(), beep: @escaping () -> Void = { NSSound.beep() }) {
        self.defaults = defaults
        self.engine = engine
        self.beep = beep
        Self.migrateFromTextFix(to: defaults)
        grammar = defaults.object(forKey: "grammar") as? Double ?? 0.5
        humanize = defaults.object(forKey: "humanize") as? Double ?? 0.5
        wholeField = defaults.object(forKey: "wholeField") as? Bool ?? true
        words = defaults.stringArray(forKey: "words") ?? []
        idleUnloadMinutes = defaults.integer(forKey: "idleUnloadMinutes")
        if let data = defaults.data(forKey: "shortcut"), let saved = try? JSONDecoder().decode(Shortcut.self, from: data) {
            shortcut = saved.renamed
        } else {
            shortcut = .standard
        }
    }

    var status: Status {
        if !accessibilityTrusted { return .needsAccess }
        if rinsing { return .rinsing }
        switch engineState {
        case .notInstalled: return .notInstalled
        case .starting: return .loading(note: noteIsProblem ? note : nil)
        case .unloaded: return noteIsProblem && note != nil ? .ready(note: note, isProblem: true) : .unloaded
        case .failed(let message): return .failed(message)
        case .ready: return .ready(note: note, isProblem: noteIsProblem)
        }
    }

    func startUp() {
        engine.onStateChange = { [weak self] in self?.engineChanged(to: $0) }
        if Self.isHealthCheck {
            engineState = .notInstalled
        } else {
            engine.start(grammar: grammar, humanize: humanize)
        }
        if !Self.isHealthCheck { registerHotKey() } // the installed app keeps the shortcut
        checkSetup()
    }

    func engineChanged(to state: EngineClient.State) {
        if engineState != state { engineState = state }
        if state == .ready {
            resetIdleTimer()
            // The "!" from pressing the shortcut too early.
            if note == nil, noteIsProblem { noteIsProblem = false }
            if warmWhenReady { slidersChanged() }
        }
        if state == .notInstalled { checkSetup() }
        earlyPress.engineChanged(to: state)
    }

    /// Neither a new Accessibility grant nor a finished engine install is
    /// announced, so this checks: often while one of them is missing, once a
    /// minute otherwise.
    private func checkSetup() {
        refreshTrust()
        startEngineIfInstalled()
        if shortcutTaken, !recordingShortcut { registerHotKey() } // the app that had it may have quit
        let waiting = !accessibilityTrusted || engineState == .notInstalled || shortcutTaken
        setupTimer?.invalidate()
        setupTimer = Timer.scheduledTimer(withTimeInterval: waiting ? 2 : 60, repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.checkSetup() }
        }
        setupTimer?.tolerance = waiting ? 0.5 : 30
    }

    private func cancelEarlyPress() {
        earlyPress.cancel()
        endOfWait?.cancel()
        endOfWait = nil
        if isWaitingToRinse { isWaitingToRinse = false }
    }

    /// An update waits for this: the rinse would end halfway, or the app in
    /// front would paste what was on the clipboard before.
    var isMidRinse: Bool { rinsing || TextReplacer.unrestored != nil }

    func shutDown() {
        hotKey = nil
        setupTimer?.invalidate()
        setupTimer = nil
        idleTimer?.invalidate()
        idleTimer = nil
        warmWork?.cancel()
        warmWork = nil
        noteWork?.cancel()
        noteWork = nil
        cancelEarlyPress()
        activity.map(ProcessInfo.processInfo.endActivity)
        activity = nil
        TextReplacer.restoreNow()
        engine.stop()
    }

    /// Starts the engine once Install Engine… finishes; until then a rinse
    /// can't run, so there's nothing else to wait on.
    private func startEngineIfInstalled() {
        guard engineState == .notInstalled, !pinnedForSnapshot, !Self.isHealthCheck,
              EngineClient.isInstalled else { return }
        engineState = .starting
        engine.start(grammar: grammar, humanize: humanize)
    }

    /// For `--snapshot`: shows the windows as they look in this state.
    func showForSnapshot(_ engineState: EngineClient.State, isTrusted: Bool, shortcutTaken: Bool = false,
                         loginItem: LoginItem = .on, loginItemFailed: Bool = false, words: [String]? = nil) {
        pinnedForSnapshot = true
        self.shortcutTaken = shortcutTaken
        self.loginItem = loginItem
        self.loginItemFailed = loginItemFailed
        if let words { self.words = words }
        self.engineState = engineState
        accessibilityTrusted = isTrusted
    }

    func refreshTrust() {
        guard !pinnedForSnapshot else { return }
        let trusted = Permissions.isTrusted
        guard trusted != accessibilityTrusted else { return }
        accessibilityTrusted = trusted
        if !trusted {
            cancelEarlyPress()
            if setupTimer != nil { checkSetup() } // watch for it coming back
        }
    }

    private func registerHotKey() {
        hotKey = nil
        hotKey = makeHotKey(shortcut) { [weak self] in
            DispatchQueue.main.async { self?.rinse() }
        }
        // Tried again every few seconds; a change that isn't one would redraw an open menu.
        if shortcutTaken != (hotKey == nil) { shortcutTaken.toggle() }
    }

    /// While a recorder listens, the shortcut is released so its keys can be recorded.
    func pauseHotKey(_ paused: Bool) {
        guard paused != recordingShortcut else { return }
        recordingShortcut = paused
        if paused {
            hotKey = nil
        } else {
            registerHotKey()
            if setupTimer != nil { checkSetup() }
        }
    }

    // MARK: Rinsing

    /// Not while the menu is open: a change closes it.
    private func stopWaiting(_ outcome: EarlyPress.Outcome) {
        if MenuOpening.isOpen {
            let work = DispatchWorkItem { [weak self] in self?.stopWaiting(outcome == .rinse ? .movedOn : outcome) }
            endOfWait = work
            return DispatchQueue.main.asyncAfter(deadline: .now() + 1, execute: work)
        }
        endOfWait = nil
        if isWaitingToRinse { isWaitingToRinse = false }
        switch outcome {
        case .rinse: rinse()
        case .movedOn: show("The model is ready now. Press \(shortcut.display) again")
        case .gaveUp: fail(nil) // the status line says why
        case .forgotten: break
        }
    }

    private func rinseWhenLoaded() {
        isWaitingToRinse = true
        show(nil) // why the press before this one couldn't wait
        earlyPress.wait { [weak self] outcome in
            self?.stopWaiting(outcome)
        }
    }

    /// Rinse the selection (or the whole field) in the app in front.
    func rinse() {
        // While a shortcut is recorded, Settings is in front, and the menu still has the old one.
        guard !rinsing, !recordingShortcut else { return }
        // Pressed again: how the early press before ended is old news.
        if let endOfWait {
            endOfWait.cancel()
            self.endOfWait = nil
            if isWaitingToRinse { isWaitingToRinse = false }
        }
        refreshTrust()
        guard accessibilityTrusted else {
            cancelEarlyPress()
            Permissions.requestIfNeeded()
            return
        }
        guard status.canRinse || engineState == .starting else { return fail(nil) } // the status line already says why
        guard TextReplacer.mayReadClipboard() else {
            return fail("Allow Rinsewrite in Privacy & Security, under Paste from Other Apps")
        }
        let inTerminal = "Rinsing doesn't work in a terminal"
        guard !TextReplacer.frontIsTerminal else { return fail(inTerminal) }
        if engineState == .starting { return rinseWhenLoaded() }
        guard !TextReplacer.isPasting else { return fail("This app hasn't pasted the last rinse yet. Try again in a few seconds") }
        rinsing = true
        // Without this, macOS may slow down the timers of an app with no windows.
        activity = ProcessInfo.processInfo.beginActivity(
            options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical], reason: "Rinsing")
        let started = Date()
        let target = TextReplacer.frontApp
        // Puts things back as they were when there's nothing to paste.
        func putBack(_ text: String? = nil) {
            let isInFront = TextReplacer.frontApp == target
            // Selecting the whole field made it easy to type over: bring it back.
            if isInFront, let text, TextReplacer.hasTypedOverAll { return TextReplacer.paste(text) }
            let hadNewCopy = TextReplacer.hasNewCopy // which stays
            TextReplacer.restoreNow()
            // Left all selected, the next key you type in it replaces the message.
            TextReplacer.deselect(pressingKey: isInFront && !hadNewCopy && TextReplacer.sinceCopy == .same)
        }
        let copiedLate = "This app didn't copy in time, so nothing was changed. Try again"
        let switchedApps = "You switched apps, so nothing was pasted"
        TextReplacer.copy(wholeField: wholeField) { [weak self] copied in
            guard let self else { return }
            guard case .text(let text) = copied else {
                putBack()
                switch copied {
                case .clipboardBusy: return self.fail("Couldn't read your clipboard. Try again, or copy something else")
                case .late: return self.fail(copiedLate)
                case .switchedApps: return self.fail(switchedApps)
                case .picture: return self.fail("There's a picture in this text, which would be lost. Select only words")
                case .selectFirst: return self.fail("In this app, select the text first")
                case .oneLine: return self.fail("Select part of the line, or several: this app also copies a line that isn't selected")
                default: return self.fail(self.wholeField ? "No text found here" : "Nothing selected")
                }
            }
            guard text.count <= Self.maxCharacters else {
                putBack()
                return self.fail(Self.tooLong(text.count))
            }
            guard !TextReplacer.isFromTerminal(text) else {
                putBack()
                return self.fail(inTerminal)
            }
            self.engine.rinse(text, grammar: self.grammar, humanize: self.humanize, words: self.words) { result in
                switch result {
                case .success(let answer):
                    let rinsed = answer.text
                    guard rinsed != text else {
                        putBack(text)
                        if let language = answer.otherLanguage { return self.fail(Self.cantCorrect(language)) }
                        return self.finish(note: "Nothing to change")
                    }
                    TextReplacer.confirmCopy { isConfirmed in
                        if TextReplacer.frontApp != target {
                            // ⌘V would land in whatever is in front now.
                            putBack()
                            self.fail(switchedApps)
                        } else if TextReplacer.hasNewCopy {
                            putBack()
                            self.fail("You copied something else, so nothing was pasted")
                        } else if TextReplacer.sinceCopy == .changed {
                            TextReplacer.restoreNow()
                            self.fail("The selection changed, so nothing was pasted")
                        } else if !isConfirmed {
                            putBack()
                            self.fail(copiedLate)
                        } else {
                            TextReplacer.paste(rinsed)
                            self.finish(note: Status.rinsed(in: Date().timeIntervalSince(started)))
                        }
                    }
                case .failure(let error):
                    putBack(text)
                    self.fail(error.localizedDescription, isAboutEngine: true)
                }
            }
        }
    }

    /// Rinses text typed into the settings window's Try It field.
    func rinsePreview(_ text: String, completion: @escaping (Result<String, Error>) -> Void) {
        guard text.count <= Self.maxCharacters else {
            completion(.failure(EngineClient.EngineError(message: Self.tooLong(text.count))))
            return
        }
        resetIdleTimer() // this uses the model too
        engine.rinse(text, grammar: grammar, humanize: humanize, words: words) { [weak self] result in
            self?.resetIdleTimer()
            switch result {
            case .success(let rinsed):
                completion(rinsed.otherLanguage.map { .failure(EngineClient.EngineError(message: Self.cantCorrect($0))) } ?? .success(rinsed.text))
            case .failure(let error): completion(.failure(error))
            }
        }
    }

    nonisolated static func cantCorrect(_ language: String) -> String {
        "This looks like \(language). Rinsewrite corrects English, Spanish and French"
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
        if rinsing { rinsing = false }
        TextReplacer.forgetCopy()
        activity.map(ProcessInfo.processInfo.endActivity)
        activity = nil
        resetIdleTimer()
    }

    private func fail(_ message: String?, isAboutEngine: Bool = false) {
        cancelEarlyPress()
        stopRinsing()
        beep()
        show(message, isProblem: true, isAboutEngine: isAboutEngine)
    }

    /// A short note on the status line that fades after a while.
    func show(_ text: String?, isProblem: Bool = false, isAboutEngine: Bool = false) {
        if note != text { note = text }
        if noteIsProblem != isProblem { noteIsProblem = isProblem }
        noteIsAboutEngine = isAboutEngine
        noteWork?.cancel()
        noteWork = nil
        if text != nil || isProblem { clearNote(after: 8) }
    }

    /// Not while the menu is open: its first line changing closes it.
    private func clearNote(after delay: TimeInterval) {
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            if MenuOpening.isOpen { return self.clearNote(after: 1) }
            self.noteWork = nil
            if self.note != nil { self.note = nil }
            if self.noteIsProblem { self.noteIsProblem = false }
            self.noteIsAboutEngine = false
        }
        noteWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    // MARK: Memory

    /// Pre-fills the prompt for the new slider position shortly after it
    /// settles, so the next rinse doesn't wait for it.
    private func slidersChanged() {
        warmWork?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.warmWhenReady = self.engineState != .ready && self.engineState != .unloaded
            guard !self.warmWhenReady else { return }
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
        scheduleIdleTimer(after: TimeInterval(idleUnloadMinutes * 60))
    }

    private func scheduleIdleTimer(after delay: TimeInterval) {
        idleTimer?.invalidate()
        idleTimer = Timer.scheduledTimer(withTimeInterval: delay, repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.idleUnload() }
        }
    }

    /// Not while a menu is open: unloading flips the status line and closes it.
    func idleUnload() {
        if MenuOpening.isOpen {
            scheduleIdleTimer(after: idleMenuRetryDelay)
            return
        }
        freeMemory()
    }

    func freeMemory() {
        guard !rinsing, engineState == .ready else { return }
        engine.unload()
    }

    /// The engine's resident memory in MB, or nil when it isn't running.
    func engineMemoryMB() -> Int? {
        if Snapshot.isRequested { return 1434 } // no engine runs then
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
        get { loginItem == .on }
        set {
            var hasFailed = false
            do {
                if newValue { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
            } catch {
                rlog.error("login item: \(error.localizedDescription, privacy: .public)")
                hasFailed = true
            }
            loginItem = .current
            loginItemFailed = hasFailed
        }
    }

    /// It may have been changed in System Settings.
    func refreshLoginItem() {
        guard !pinnedForSnapshot else { return }
        if loginItem != .current { loginItem = .current }
        if loginItemFailed { loginItemFailed = false }
    }

    // MARK: Migration

    /// Settings from the app's working name, TextFix, carried over once.
    static func migrateFromTextFix(to defaults: UserDefaults, from old: UserDefaults? = UserDefaults(suiteName: "local.textfix")) {
        guard !defaults.bool(forKey: "migratedFromTextFix"), let old else { return }
        defaults.set(true, forKey: "migratedFromTextFix")
        for key in ["grammar", "humanize", "idleUnloadMinutes"] {
            if let value = old.object(forKey: key) { defaults.set(value, forKey: key) }
        }
        if let value = old.object(forKey: "autoSelect") { defaults.set(value, forKey: "wholeField") }
    }
}
