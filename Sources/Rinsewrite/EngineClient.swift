import AppKit
import Foundation
import os

let rlog = Logger(subsystem: "io.github.bruno-alumn.rinsewrite", category: "app")

/// Runs the language engine (engine/main.py on MLX) as a child process and
/// talks JSON lines over its stdin and stdout. The model stays loaded
/// between rinses, which is what makes them take a fraction of a second.
/// The tests rinse with a made-up one.
class EngineClient {
    enum State: Equatable {
        case notInstalled
        case starting
        case ready
        case unloaded
        case failed(String)
    }

    struct EngineError: LocalizedError {
        let message: String
        var errorDescription: String? { message }
        /// May be read once it runs again, so it doesn't say that it's stopped now.
        static let stopped = EngineError(message: "The engine stopped, so nothing was changed. Try again")
    }

    struct Rinsed: Equatable {
        let text: String
        /// The text is in a language Rinsewrite doesn't correct, by its name.
        var otherLanguage: String?
    }

    /// Called on the main queue.
    var onStateChange: ((State) -> Void)?
    private(set) var state: State = .starting {
        didSet {
            guard state != oldValue else { return }
            let s = state
            DispatchQueue.main.async { self.onStateChange?(s) }
        }
    }

    private var process: Process?
    private var stdin: FileHandle?
    private var buffer = Data()
    /// Counts the engines started. What an earlier one still writes is ignored.
    private var launches = 0
    private var nextID = 1
    private var pending: [Int: (Result<Rinsed, Error>) -> Void] = [:]
    private let queue = DispatchQueue(label: "rinsewrite.engine")
    /// Writing to the engine has its own queue. A stuck engine stops reading,
    /// its pipe fills up and the next write waits; on `queue` that would also
    /// hold up the timeout that ends a stuck engine, and `pid` on the main thread.
    private let writer = DispatchQueue(label: "rinsewrite.engine.write")
    private var restarts = 0
    private var stopping = false

    /// How long a rinse may take before the engine counts as stuck and is
    /// restarted: far longer than a slow Mac needs, loading the model included.
    var timeout: (_ characters: Int) -> TimeInterval = { 30 + Double($0) / 40 }
    /// The same for starting, which takes a second or two, or up to a minute
    /// when the Mac has just started and reads the model from a slow disk.
    var loadTimeout: TimeInterval = 180
    /// The wait before each restart after a crash. Six in a row, and it's given up.
    var restartDelay: (_ restarts: Int) -> TimeInterval = { Double($0) }
    /// How long an engine that was asked to end gets before it's made to.
    var endTime: TimeInterval = 2

    static var supportDirectory: URL {
        if let path = ProcessInfo.processInfo.environment["RINSEWRITE_SUPPORT"] { return URL(fileURLWithPath: path) }
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Rinsewrite")
    }

    static var pythonPath: String {
        ProcessInfo.processInfo.environment["RINSEWRITE_PYTHON"]
            ?? supportDirectory.appendingPathComponent("venv/bin/python").path
    }

    static var engineScript: String {
        ProcessInfo.processInfo.environment["RINSEWRITE_ENGINE"]
            ?? Bundle.main.resourceURL!.appendingPathComponent("engine/main.py").path
    }

    /// Python is there and setup_engine.sh has finished adding packages to it
    /// (it leaves an `installing` marker until the install is complete).
    static var isInstalled: Bool {
        FileManager.default.isExecutableFile(atPath: pythonPath)
            && !FileManager.default.fileExists(atPath: installMarker.path)
    }

    private static var installMarker: URL { supportDirectory.appendingPathComponent("installing") }

    /// The engine found other versions of its packages than this version of
    /// the app needs (see `outdated` in main.py); the installer updates them.
    static var isOutdated: Bool { (try? String(contentsOf: installMarker, encoding: .utf8)) == "outdated" }

    /// Runs the bundled setup_engine.sh in Terminal, where its progress and
    /// any error stay visible. The app starts the engine once it's done.
    static func openInstaller() {
        guard let script = Bundle.main.resourceURL?.appendingPathComponent("engine/setup_engine.sh"),
              FileManager.default.isExecutableFile(atPath: script.path),
              let terminal = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.Terminal") else {
            NSWorkspace.shared.open(URL(string: "https://github.com/Bruno-Alumn/Rinsewrite#install")!)
            return
        }
        NSWorkspace.shared.open([script], withApplicationAt: terminal, configuration: NSWorkspace.OpenConfiguration())
    }

    private static var logPath: URL {
        if let path = ProcessInfo.processInfo.environment["RINSEWRITE_LOG"] { return URL(fileURLWithPath: path) }
        return FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Logs/Rinsewrite.log")
    }

    static var hasLog: Bool {
        FileManager.default.fileExists(atPath: logPath.path)
    }

    static var logURL: URL {
        let url = logPath
        try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        return url
    }

    /// The engine's process ID while it runs, for the memory readout.
    var pid: Int32? { queue.sync { process?.processIdentifier } }

    func start(grammar: Double, humanize: Double) {
        signal(SIGPIPE, SIG_IGN)
        queue.async { self.launch(grammar: grammar, humanize: humanize) }
    }

    func stop() {
        queue.sync {
            stopping = true
            if process?.isRunning == true { process?.terminate() }
        }
    }

    /// Try Again, after the engine failed: starts it as if for the first time.
    func restart() {
        queue.async {
            self.forgetProcess()
            self.restarts = 0
            let (g, h) = self.lastSliders
            self.launch(grammar: g, humanize: h, keepingLog: true) // it says what went wrong
        }
    }

    /// For an engine that still won't start: removes its Python environment
    /// and opens the installer, which builds a new one. The model is kept.
    func reinstall() {
        queue.async {
            self.forgetProcess()
            self.launches += 1
            // Moved first: deleting its thousands of files takes a while.
            let removed = Self.supportDirectory.appendingPathComponent("removed-\(UUID().uuidString)")
            try? FileManager.default.moveItem(at: Self.supportDirectory.appendingPathComponent("venv"), to: removed)
            DispatchQueue.global(qos: .utility).async { Self.deleteRemoved() }
            self.state = .notInstalled
            DispatchQueue.main.async { Self.openInstaller() }
        }
    }

    /// Old Python environments, also one that quitting kept from being deleted.
    private static func deleteRemoved() {
        let files = FileManager.default
        for name in (try? files.contentsOfDirectory(atPath: supportDirectory.path)) ?? [] where name.hasPrefix("removed-") {
            try? files.removeItem(at: supportDirectory.appendingPathComponent(name))
        }
    }

    /// Ends the engine, if one runs, without the restart `handleExit` would
    /// give it, and fails what was waiting for it.
    private func forgetProcess() {
        process.map(end)
        process = nil
        stdin = nil
        for (_, callback) in pending { callback(.failure(EngineError.stopped)) }
        pending.removeAll()
    }

    /// One that's stuck may not answer the polite request, and while it lives
    /// a write to it waits, and every write to the next engine behind that one.
    private func end(_ engine: Process) {
        guard engine.isRunning else { return }
        engine.terminate()
        queue.asyncAfter(deadline: .now() + endTime) {
            guard engine.isRunning else { return }
            rlog.error("the engine didn't end when asked")
            kill(engine.processIdentifier, SIGKILL)
        }
    }

    private var lastSliders = (0.5, 0.5)

    private func launch(grammar: Double, humanize: Double, keepingLog: Bool = false) {
        lastSliders = (grammar, humanize)
        buffer.removeAll()
        launches += 1
        let launch = launches
        guard Self.isInstalled else {
            state = .notInstalled
            return
        }
        state = .starting
        let p = Process()
        p.executableURL = URL(fileURLWithPath: Self.pythonPath)
        p.arguments = ["-u", Self.engineScript, String(grammar), String(humanize)]
        var env = ProcessInfo.processInfo.environment
        env["TOKENIZERS_PARALLELISM"] = "false"
        env["TRANSFORMERS_VERBOSITY"] = "error"
        env["PYTHONWARNINGS"] = "ignore"
        // Python would write __pycache__ next to the engine, inside the app,
        // which breaks the app's code signature.
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        // Accents and emoji, whatever the language settings.
        env["PYTHONUTF8"] = "1"
        // Only Install Engine… downloads the model.
        env["HF_HUB_OFFLINE"] = "1"
        p.environment = env
        let input = Pipe(), output = Pipe()
        p.standardInput = input
        p.standardOutput = output
        let logURL = Self.logURL
        if restarts == 0 && !keepingLog || !FileManager.default.fileExists(atPath: logURL.path) {
            FileManager.default.createFile(atPath: logURL.path, contents: nil)
        }
        let log = try? FileHandle(forWritingTo: logURL)
        _ = try? log?.seekToEnd()
        p.standardError = log ?? FileHandle.nullDevice

        // Its last words may come after its end: a reply, or why it failed.
        var isDrained = false, hasExited = false // both used on `queue`
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty else {
                handle.readabilityHandler = nil
                self?.queue.async {
                    isDrained = true
                    if hasExited { self?.handleExit(p) }
                }
                return
            }
            self?.queue.async { if self?.launches == launch { self?.consume(data) } }
        }
        p.terminationHandler = { [weak self] proc in
            self?.queue.async {
                hasExited = true
                if isDrained { return self?.handleExit(proc) ?? () }
                // Something it started may keep its output open.
                self?.queue.asyncAfter(deadline: .now() + 0.5) { self?.handleExit(proc) }
            }
        }
        do {
            try p.run()
            process = p
            stdin = input.fileHandleForWriting
            queue.asyncAfter(deadline: .now() + loadTimeout) {
                guard self.launches == launch, self.state == .starting else { return }
                rlog.error("the engine didn't finish loading")
                self.state = .failed("The engine took too long to load.")
                self.end(p)
            }
        } catch {
            state = .failed("Couldn't start the engine: \(error.localizedDescription)")
        }
    }

    private func handleExit(_ exited: Process) {
        guard exited === process else { return } // one that restart() or reinstall() ended
        let status = exited.terminationStatus
        forgetProcess()
        if stopping { return }
        if case .failed = state { return } // a fatal error was already reported
        if state == .notInstalled { return }
        restarts += 1
        rlog.error("engine exited with status \(status), restart \(self.restarts)")
        if restarts > 5 {
            state = .failed("The engine keeps stopping. See the log.")
            return
        }
        state = .starting
        let launch = launches
        queue.asyncAfter(deadline: .now() + restartDelay(restarts)) {
            // Unless Try Again got there first, whatever became of that.
            guard self.launches == launch, self.process == nil, !self.stopping, self.state != .notInstalled else { return }
            let (g, h) = self.lastSliders // as they are now
            self.launch(grammar: g, humanize: h)
        }
    }

    private func consume(_ data: Data) {
        buffer.append(data)
        while let newline = buffer.firstIndex(of: 0x0A) {
            let line = buffer.subdata(in: buffer.startIndex..<newline)
            buffer.removeSubrange(buffer.startIndex...newline)
            guard let object = try? JSONSerialization.jsonObject(with: line) as? [String: Any] else { continue }
            if let event = object["event"] as? String {
                switch event {
                case "ready": state = .ready
                case "warmed": restarts = 0; state = .ready
                case "unloaded": state = .unloaded
                case "fatal" where object["unfinished"] as? Bool == true:
                    // Python is there but not all its packages, or not the
                    // versions this app needs: back to Install Engine….
                    let why = object["outdated"] as? Bool == true ? "outdated" : ""
                    FileManager.default.createFile(atPath: Self.installMarker.path, contents: Data(why.utf8))
                    state = .notInstalled
                case "fatal": state = .failed(object["error"] as? String ?? "The engine couldn't start")
                default: break
                }
                continue
            }
            guard let id = object["id"] as? Int, let callback = pending.removeValue(forKey: id) else { continue }
            if let text = object["text"] as? String {
                restarts = 0 // it works; "ready" alone doesn't say so
                if state == .unloaded { state = .ready } // it reloaded for this request
                callback(.success(Rinsed(text: text, otherLanguage: object["other"] as? String)))
            } else {
                callback(.failure(EngineError(message: object["error"] as? String ?? "Unknown engine error")))
            }
        }
    }

    /// `failed` runs on `queue` when the engine isn't there to read this.
    private func send(_ request: [String: Any], failed: @escaping () -> Void = {}) {
        guard let stdin, let data = try? JSONSerialization.data(withJSONObject: request) else { return failed() }
        var line = data
        line.append(0x0A)
        writer.async {
            // Waits while the pipe is full; ending the engine ends the wait with an error.
            do { try stdin.write(contentsOf: line) } catch {
                rlog.error("engine write failed: \(error.localizedDescription, privacy: .public)")
                self.queue.async(execute: failed)
            }
        }
    }

    /// Rinses `text`, leaving `words` exactly as given. The completion runs
    /// on the main queue.
    func rinse(_ text: String, grammar: Double, humanize: Double, words: [String] = [],
               completion: @escaping (Result<Rinsed, Error>) -> Void) {
        queue.async {
            let done: (Result<Rinsed, Error>) -> Void = { result in DispatchQueue.main.async { completion(result) } }
            guard self.state == .ready || self.state == .unloaded else {
                done(.failure(EngineError(message: "The engine was still loading, so nothing was changed. Try again")))
                return
            }
            let id = self.nextID
            self.nextID += 1
            self.pending[id] = done
            self.send(["id": id, "text": text, "grammar": grammar, "humanize": humanize, "words": words]) {
                self.pending.removeValue(forKey: id)?(.failure(EngineError.stopped))
            }
            let asked = self.process
            self.queue.asyncAfter(deadline: .now() + self.timeout(text.count)) {
                guard let callback = self.pending.removeValue(forKey: id) else { return }
                rlog.error("no answer to a rinse in time, restarting the engine")
                callback(.failure(EngineError(message: "The engine got stuck, so nothing was changed. Try again")))
                asked.map(self.end) // handleExit starts a new one
            }
        }
    }

    /// Pre-fills the prompt for these slider values, so the next rinse is instant.
    func warm(grammar: Double, humanize: Double) {
        queue.async {
            self.lastSliders = (grammar, humanize)
            self.send(["cmd": "warm", "grammar": grammar, "humanize": humanize])
        }
    }

    /// Frees the model's memory; the next rinse loads it again.
    func unload() {
        queue.async { self.send(["cmd": "unload"]) }
    }
}
