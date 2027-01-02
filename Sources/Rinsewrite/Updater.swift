import AppKit
import Foundation
import Security

/// A GitHub release, as much of it as the updater needs.
struct Release: Decodable, Equatable {
    struct Asset: Decodable, Equatable {
        let name: String
        let downloadURL: URL

        enum CodingKeys: String, CodingKey {
            case name
            case downloadURL = "browser_download_url"
        }
    }

    let tagName: String
    let pageURL: URL
    let notes: String?
    let assets: [Asset]

    enum CodingKeys: String, CodingKey {
        case tagName = "tag_name"
        case pageURL = "html_url"
        case notes = "body"
        case assets
    }

    /// "v1.2.0" → "1.2.0".
    var version: String {
        tagName.hasPrefix("v") ? String(tagName.dropFirst()) : tagName
    }

    /// What changed, one plain text per change, for Settings. Release notes
    /// are the version's CHANGELOG.md section: "- " bullets that wrap onto
    /// indented lines, with **bold** lead-ins, under headings.
    var changes: [String] {
        var items: [String] = []
        var wraps = false, isNumbered = false
        for raw in (notes ?? "").split(omittingEmptySubsequences: false, whereSeparator: \.isNewline) { // GitHub's own editor saves "\r\n"
            var line = raw.trimmingCharacters(in: .whitespaces)
            // An empty line, a rule ("---", "***"), a heading.
            guard !line.allSatisfy("-*_ ".contains), !line.hasPrefix("#"), !line.hasPrefix("**Full Changelog**") else {
                wraps = false
                continue
            }
            if let by = line.range(of: " by @", options: .backwards) { line = String(line[..<by.lowerBound]) }
            line = line.replacingOccurrences(of: "**", with: "").replacingOccurrences(of: "`", with: "")
            // "15. Now faster." may also be the rest of a line that ends in "macOS".
            let isNumber = raw.first?.isNumber == true && (!wraps || isNumbered)
            let marker = isNumber ? #"^\d{1,2}[.)](\s+|$)"# : #"^[-*+](\s+|$)"#
            if let bullet = line.range(of: marker, options: .regularExpression) {
                items.append(line[bullet.upperBound...].trimmingCharacters(in: .whitespaces))
                isNumbered = isNumber
            } else if wraps, let last = items.last {
                items[items.count - 1] = last.isEmpty ? line : last + " " + line
            } else {
                items.append(line)
                isNumbered = false
            }
            wraps = true
        }
        return items.filter { !$0.isEmpty }
    }

    /// The app's download: the disk image `make release` publishes
    /// (Rinsewrite-<version>.dmg), or a zip.
    var appArchive: Asset? {
        let ours = assets.filter { $0.name.hasPrefix("Rinsewrite") }
        return ours.first { $0.name.hasSuffix(".dmg") } ?? ours.first { $0.name.hasSuffix(".zip") }
    }
}

enum AppVersion {
    /// The running app's version, from Info.plist.
    static var current: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0"
    }

    /// Compares dotted version numbers: "1.10" is newer than "1.9", and
    /// "1.0" equals "1.0.0". Anything after a "-" is ignored.
    static func isNewer(_ candidate: String, than current: String) -> Bool {
        let a = components(candidate), b = components(current)
        for i in 0..<max(a.count, b.count) {
            let x = i < a.count ? a[i] : 0, y = i < b.count ? b[i] : 0
            if x != y { return x > y }
        }
        return false
    }

    private static func components(_ version: String) -> [Int] {
        let core = version.split(separator: "-", maxSplits: 1).first ?? ""
        return core.split(separator: ".").map { Int($0) ?? 0 }
    }
}

/// Checks GitHub for a newer release and installs it in place: download the
/// disk image, check it's Rinsewrite of the expected version signed with
/// Rinsewrite's own Developer ID, swap it in for the running app and relaunch.
/// The engine (Python and the model) lives in Application Support, so it
/// carries over.
@MainActor
final class Updater: ObservableObject {
    static let shared = Updater()

    enum Status: Equatable {
        case idle
        case checking
        case upToDate
        case available(Release)
        case downloading
        case installing
        case failed(String)
        /// Installing didn't work; the release is kept so the user can
        /// retry or download it by hand.
        case installFailed(Release, String)
        /// Installed, but the new version didn't open. This one's engine has
        /// stopped, so all that's left is to quit.
        case needsReopening
    }

    @Published private(set) var status: Status = .idle
    @Published var checksAutomatically: Bool {
        didSet {
            defaults.set(checksAutomatically, forKey: "checkForUpdates")
            scheduleChecks()
        }
    }

    var availableRelease: Release? {
        switch status {
        case .available(let release), .installFailed(let release, _): return release
        default: return nil
        }
    }

    private let defaults: UserDefaults
    private let session: URLSession
    private let currentVersion: String
    private let bundleURL: URL
    private var timer: Timer?
    private var deferredStatus: DispatchWorkItem?
    var menuRetryDelay: TimeInterval = 1
    var isMidRinse: () -> Bool = { AppState.shared.isMidRinse }
    var prepareForRelaunch: () -> Void = { AppState.shared.shutDown() }
    var openApplication: (URL, NSWorkspace.OpenConfiguration, @escaping @Sendable (NSRunningApplication?, Error?) -> Void) -> Void = {
        NSWorkspace.shared.openApplication(at: $0, configuration: $1, completionHandler: $2)
    }
    var terminate: () -> Void = { NSApp.terminate(nil) }

    /// The GitHub API. Debug builds can point it elsewhere with the
    /// `updateFeedURL` default, for testing against a local server; release
    /// builds ignore it, so another program can't redirect updates.
    private var feedURL: URL {
        #if DEBUG
        if let custom = defaults.string(forKey: "updateFeedURL").flatMap(URL.init(string:)) {
            return custom
        }
        #endif
        return URL(string: "https://api.github.com/repos/Bruno-Alumn/Rinsewrite/releases/latest")!
    }

    init(defaults: UserDefaults = .app, session: URLSession = .shared,
         currentVersion: String = AppVersion.current, bundleURL: URL = Bundle.main.bundleURL) {
        self.defaults = defaults
        self.session = session
        self.currentVersion = currentVersion
        self.bundleURL = bundleURL
        defaults.register(defaults: ["checkForUpdates": true])
        checksAutomatically = defaults.bool(forKey: "checkForUpdates")
    }

    func startUp() {
        scheduleChecks()
    }

    /// For `--snapshot`.
    func showForSnapshot(_ status: Status) {
        deferredStatus?.cancel()
        deferredStatus = nil
        self.status = status
    }

    /// At most one automatic check a day. The hourly timer only looks at
    /// when the last check was, so a Mac that sleeps a lot still checks.
    private func scheduleChecks() {
        timer?.invalidate()
        timer = nil
        guard checksAutomatically else { return }
        checkIfDue()
        timer = Timer.scheduledTimer(withTimeInterval: 3600, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.checkIfDue() }
        }
        timer?.tolerance = 600
    }

    private func checkIfDue() {
        let last = defaults.object(forKey: "lastUpdateCheck") as? Date ?? .distantPast
        guard Self.isCheckDue(last: last, now: Date()) else { return }
        Task { await check(userInitiated: false) }
    }

    /// A last check in the future means the clock was set back since.
    /// Waiting for that date to pass could mean no checks for years.
    nonisolated static func isCheckDue(last: Date, now: Date) -> Bool {
        let since = now.timeIntervalSince(last)
        return since >= 86_400 || since < 0
    }

    private var isCheckingDaily = false
    private var checkGeneration = 0

    private var isBusy: Bool {
        switch status {
        case .checking, .downloading, .installing, .needsReopening: true
        default: false
        }
    }

    /// Waits for the menu to close before publishing a background check result,
    /// so it never snaps an open menu shut.
    private func applyBackgroundStatus(_ next: Status) {
        deferredStatus?.cancel()
        deferredStatus = nil
        guard !isBusy else { return }
        if MenuOpening.isOpen {
            let work = DispatchWorkItem { [weak self] in self?.applyBackgroundStatus(next) }
            deferredStatus = work
            DispatchQueue.main.asyncAfter(deadline: .now() + menuRetryDelay, execute: work)
            return
        }
        if status != next { status = next }
    }

    /// The daily check shows only what it finds. "Checking…" would take away
    /// an update found earlier for a moment, and close an open menu.
    func check(userInitiated: Bool) async {
        guard !isBusy, userInitiated || !isCheckingDaily else { return }
        let generation: Int
        if userInitiated {
            checkGeneration += 1
            generation = checkGeneration
            deferredStatus?.cancel()
            deferredStatus = nil
            status = .checking
        } else {
            generation = checkGeneration
            isCheckingDaily = true
        }
        defer { if !userInitiated { isCheckingDaily = false } }
        do {
            let release = try await fetchLatest()
            // You asked for a check or an update meanwhile: that one is shown.
            // If it fails, this one is tried again within the hour.
            if !userInitiated, isBusy || generation != checkGeneration { return }
            defaults.set(Date(), forKey: "lastUpdateCheck")
            if let release, AppVersion.isNewer(release.version, than: currentVersion) {
                if release != availableRelease {
                    if userInitiated { status = .available(release) } else { applyBackgroundStatus(.available(release)) }
                }
            } else if status != .upToDate {
                if userInitiated { status = .upToDate } else { applyBackgroundStatus(.upToDate) }
            }
        } catch {
            rlog.error("update check failed: \(error.localizedDescription, privacy: .public)")
            if userInitiated { status = .failed(Self.checkFailure(error)) }
        }
    }

    /// What a failed manual check says, by what actually went wrong.
    static func checkFailure(_ error: Error) -> String {
        if let error = error as? URLError {
            switch error.code {
            case .notConnectedToInternet, .dataNotAllowed:
                return "Your Mac isn't connected to the internet."
            case .timedOut:
                return "GitHub took too long to answer. Try again later."
            default:
                return "Couldn't reach GitHub. Try again later."
            }
        }
        if let error = error as? HTTPStatusError {
            switch error.code {
            case 403, 429:
                return "GitHub is limiting update checks from your network. Try again in an hour."
            case 500...:
                return "GitHub isn't working right now. Try again later."
            default:
                return "GitHub returned an error (\(error.code)). Try again later."
            }
        }
        return "GitHub's answer couldn't be read. Try again later."
    }

    /// The latest published release, or nil when the repo has none yet.
    private func fetchLatest() async throws -> Release? {
        var request = URLRequest(url: feedURL, timeoutInterval: 20)
        request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        request.setValue("Rinsewrite/\(currentVersion)", forHTTPHeaderField: "User-Agent")
        let (data, response) = try await session.data(for: request)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if code == 404 { return nil }
        guard code == 200 else { throw HTTPStatusError(code: code) }
        return try JSONDecoder().decode(Release.self, from: data)
    }

    /// What a failed install says, by what actually went wrong.
    nonisolated static func installFailure(_ error: Error) -> String {
        if let error = error as? UpdateError { return error.message }
        if let error = error as? URLError {
            switch error.code {
            case .notConnectedToInternet, .dataNotAllowed:
                return "Your Mac isn't connected to the internet."
            case .timedOut:
                return "The download timed out. Try again."
            case .networkConnectionLost:
                return "The connection dropped during the download. Try again."
            default:
                return "The download failed. Try again."
            }
        }
        return "The update couldn't be installed."
    }

    func install(_ release: Release) async {
        guard !isBusy else { return }
        deferredStatus?.cancel()
        deferredStatus = nil
        let target = bundleURL
        // Without a download to install, or when not running from an app
        // bundle (`swift run`), send the user to the release page instead.
        guard let archive = release.appArchive, target.pathExtension == "app" else {
            NSWorkspace.shared.open(release.pageURL)
            return
        }
        if let reason = Self.cannotReplace(target) {
            status = .installFailed(release, reason)
            return
        }
        status = .downloading
        do {
            let (download, response) = try await session.download(from: archive.downloadURL)
            // URLSession leaves the file for the caller to remove; it's
            // still there when a step before the move below fails.
            defer { try? FileManager.default.removeItem(at: download) }
            guard (response as? HTTPURLResponse)?.statusCode == 200 else {
                throw UpdateError("The download failed.")
            }
            // A scratch folder on the same volume as the app, so the final
            // swap is a rename rather than a copy.
            let work = try FileManager.default.url(for: .itemReplacementDirectory, in: .userDomainMask,
                                                   appropriateFor: target, create: true)
            defer { try? FileManager.default.removeItem(at: work) }
            let file = work.appendingPathComponent("update." + (archive.name as NSString).pathExtension)
            try FileManager.default.moveItem(at: download, to: file)
            status = .installing
            // hdiutil, ditto and codesign take seconds: off the main thread.
            let version = release.version
            let (newApp, signedByUs) = try await Task.detached {
                let app = try Self.unpack(file, in: work, expecting: version)
                return (app, Self.satisfiesOwnRequirement(app))
            }.value
            guard signedByUs || Self.isAdHocSigned else {
                throw UpdateError("The download isn't signed with Rinsewrite's Developer ID.")
            }
            do {
                _ = try FileManager.default.replaceItemAt(target, withItemAt: newApp)
            } catch CocoaError.fileWriteNoPermission {
                throw UpdateError(Self.noPermission(target))
            }
            rlog.notice("updated to \(release.version, privacy: .public)")
            relaunch(target)
        } catch {
            rlog.error("update failed: \(error.localizedDescription, privacy: .public)")
            status = .installFailed(release, Self.installFailure(error))
        }
    }

    /// Why the app can't be replaced where it is, or nil when it can. Asked
    /// before the download, so nobody waits for one that can't be installed.
    nonisolated static func cannotReplace(_ app: URL) -> String? {
        let folder = app.deletingLastPathComponent()
        // Opened from the disk image, or from Downloads without being moved
        // first: macOS then runs it from a read-only copy elsewhere.
        if (try? folder.resourceValues(forKeys: [.volumeIsReadOnlyKey]))?.volumeIsReadOnly == true
            || app.path.contains("/AppTranslocation/") {
            return "Rinsewrite can't update itself from where it is. Move it to the Applications folder, open it from there and update again."
        }
        return FileManager.default.isWritableFile(atPath: folder.path) ? nil : noPermission(app)
    }

    nonisolated private static func noPermission(_ app: URL) -> String {
        "Rinsewrite doesn't have permission to replace itself in \(app.deletingLastPathComponent().lastPathComponent)."
    }

    /// Ways to mount a disk image, tried in order. hdiutil works on every
    /// supported macOS; macOS 27 marks `hdiutil attach` deprecated in favor
    /// of `diskutil image attach` (which older versions lack), so that's the
    /// fallback. Both print the same plist.
    nonisolated static let attachCommands: [(tool: String, arguments: [String])] = [
        ("/usr/bin/hdiutil", ["attach", "-nobrowse", "-readonly", "-noautoopen", "-plist"]),
        ("/usr/sbin/diskutil", ["image", "attach", "--plist", "--readOnly", "--nobrowse"]),
    ]

    /// Mounts `image` read-only and out of sight in Finder, and returns where.
    nonisolated static func attach(_ image: URL, output: (String, [String]) throws -> Data = output) throws -> URL {
        for (tool, arguments) in attachCommands where FileManager.default.isExecutableFile(atPath: tool) {
            guard let info = try? output(tool, arguments + [image.path]) else { continue }
            let entities = (try? PropertyListSerialization.propertyList(from: info, format: nil)
                as? [String: Any])?["system-entities"] as? [[String: Any]] ?? []
            if let mountPath = entities.lazy.compactMap({ $0["mount-point"] as? String }).first {
                return URL(fileURLWithPath: mountPath)
            }
        }
        throw UpdateError("The download couldn't be opened.")
    }

    nonisolated static let detachCommands: [(tool: String, arguments: (String) -> [String])] = [
        ("/usr/bin/hdiutil", { ["detach", $0, "-force"] }),
        ("/usr/sbin/diskutil", { ["eject", $0] }), // `unmount` would leave the image attached
    ]

    nonisolated static func detach(_ mount: URL, runner: (String, [String]) throws -> Void = run) {
        for (tool, arguments) in detachCommands where FileManager.default.isExecutableFile(atPath: tool) {
            if (try? runner(tool, arguments(mount.path))) != nil { return }
        }
    }

    /// Takes the app out of the download (a disk image or a zip) and checks
    /// it's a validly signed Rinsewrite of the version the release says,
    /// before anything touches the installed app.
    nonisolated static func unpack(_ download: URL, in work: URL, expecting version: String) throws -> URL {
        let out = work.appendingPathComponent("unpacked")
        do {
            if download.pathExtension == "dmg" {
                let mount = try attach(download)
                defer { detach(mount) }
                let apps = try FileManager.default.contentsOfDirectory(at: mount, includingPropertiesForKeys: nil)
                    .filter { $0.pathExtension == "app" }
                try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
                for app in apps {
                    try run("/usr/bin/ditto", [app.path, out.appendingPathComponent(app.lastPathComponent).path])
                }
            } else {
                try run("/usr/bin/ditto", ["-x", "-k", download.path, out.path])
            }
        } catch let error as UpdateError where error.message == "The download couldn't be opened." {
            throw error
        } catch {
            throw UpdateError("The download couldn't be unpacked.")
        }
        let apps = try FileManager.default.contentsOfDirectory(at: out, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "app" }
        guard apps.count == 1, let app = apps.first, let bundle = Bundle(url: app) else {
            throw UpdateError("The download doesn't contain the app.")
        }
        guard bundle.bundleIdentifier == Bundle.main.bundleIdentifier,
              bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String == version else {
            throw UpdateError("The download doesn't match the release.")
        }
        do {
            try run("/usr/bin/codesign", ["--verify", "--deep", "--strict", app.path])
        } catch {
            throw UpdateError("The download's signature is invalid.")
        }
        return app
    }

    /// Releases the hotkey and stops the engine before opening the new copy,
    /// so the new instance never races on the shortcut or doubles model memory.
    /// A rinse that's under way is finished first, within reason.
    func relaunch(_ app: URL, waitingUntil end: Date = Date().addingTimeInterval(60)) {
        if isMidRinse(), Date() < end {
            return DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { self.relaunch(app, waitingUntil: end) }
        }
        timer?.invalidate()
        timer = nil
        deferredStatus?.cancel()
        deferredStatus = nil
        prepareForRelaunch()
        let config = NSWorkspace.OpenConfiguration()
        config.createsNewApplicationInstance = true
        openApplication(app, config) { _, error in
            DispatchQueue.main.async {
                if let error {
                    rlog.error("relaunch failed: \(error.localizedDescription, privacy: .public)")
                    self.status = .needsReopening
                } else {
                    self.terminate()
                }
            }
        }
    }

    /// Whether `app` meets the running app's designated requirement (the
    /// bundle ID and the Developer ID team, packaging/designated_requirement.txt).
    /// It's the same check macOS uses to decide whether the Accessibility
    /// grant still applies, so an update that passes keeps it.
    nonisolated static func satisfiesOwnRequirement(_ app: URL) -> Bool {
        var me: SecCode?
        var staticMe: SecStaticCode?
        var requirement: SecRequirement?
        var other: SecStaticCode?
        guard SecCodeCopySelf([], &me) == errSecSuccess, let me,
              SecCodeCopyStaticCode(me, [], &staticMe) == errSecSuccess, let staticMe,
              SecCodeCopyDesignatedRequirement(staticMe, [], &requirement) == errSecSuccess, let requirement,
              SecStaticCodeCreateWithPath(app as CFURL, [], &other) == errSecSuccess, let other else {
            return false
        }
        return SecStaticCodeCheckValidity(other, [], requirement) == errSecSuccess
    }

    /// Whether this build is ad-hoc signed (built without the Developer ID),
    /// so it has no identity to compare an update against and the update
    /// will ask for Accessibility again. Fails closed: if the signature
    /// can't be read it answers no, so the Developer ID is required.
    static var isAdHocSigned: Bool {
        var me: SecCode?
        var staticMe: SecStaticCode?
        var info: CFDictionary?
        guard SecCodeCopySelf([], &me) == errSecSuccess, let me,
              SecCodeCopyStaticCode(me, [], &staticMe) == errSecSuccess, let staticMe,
              SecCodeCopySigningInformation(staticMe, SecCSFlags(rawValue: kSecCSSigningInformation),
                                            &info) == errSecSuccess,
              let flags = (info as? [String: Any])?[kSecCodeInfoFlags as String] as? UInt32 else {
            return false
        }
        return flags & SecCodeSignatureFlags.adhoc.rawValue != 0
    }

    /// Runs a tool and returns what it printed.
    nonisolated static func output(_ tool: String, _ arguments: [String]) throws -> Data {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = arguments
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        try process.run()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            throw UpdateError("\((tool as NSString).lastPathComponent) failed")
        }
        return data
    }

    nonisolated static func run(_ tool: String, _ arguments: [String]) throws {
        _ = try output(tool, arguments)
    }
}

struct UpdateError: Error {
    let message: String
    init(_ message: String) { self.message = message }
}

struct HTTPStatusError: LocalizedError {
    let code: Int
    var errorDescription: String? { "GitHub returned HTTP \(code)" }
}
