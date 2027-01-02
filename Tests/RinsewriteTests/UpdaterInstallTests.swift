import AppKit
import Combine
import XCTest
@testable import Rinsewrite

/// Answers the updater's requests in order, without the network.
private final class StubProtocol: URLProtocol {
    /// One entry per request: GitHub's JSON, or nil for a failure.
    static var answers: [Data?] = []
    static var error: Error = URLError(.notConnectedToInternet)
    static var requests = 0

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.requests += 1
        guard !Self.answers.isEmpty, let body = Self.answers.removeFirst(), let url = request.url,
              let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: nil, headerFields: nil) else {
            client?.urlProtocol(self, didFailWithError: Self.error)
            return
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

final class UpdaterInstallTests: XCTestCase {
    override func setUp() {
        super.setUp()
        StubProtocol.answers = []
        StubProtocol.error = URLError(.notConnectedToInternet)
        StubProtocol.requests = 0
    }

    override func tearDown() {
        StubProtocol.answers = []
        StubProtocol.error = URLError(.notConnectedToInternet)
        StubProtocol.requests = 0
        super.tearDown()
    }
    /// The daily check often runs as a Mac wakes, before it's back online.
    /// That failure mustn't take away an update an earlier check found.
    @MainActor
    func testFailedBackgroundCheckKeepsTheUpdateOnOffer() async throws {
        let json = """
        {"tag_name": "v9.0.0", "html_url": "https://github.com/Bruno-Alumn/Rinsewrite/releases/tag/v9.0.0",
         "body": null, "assets": []}
        """
        StubProtocol.answers = [Data(json.utf8), nil]
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterInstallTests"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration),
                              currentVersion: "1.0.0")

        var seen: [Updater.Status] = []
        let updates = updater.$status.dropFirst().sink { seen.append($0) }
        defer { updates.cancel() }
        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.availableRelease?.version, "9.0.0")
        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.availableRelease?.version, "9.0.0")
        // Nor does the offer go away while it checks, and an open menu with it.
        XCTAssertEqual(seen.count, 1)
    }

    /// Switching the daily check off and on asks GitHub once, and finding
    /// nothing new again isn't news: it would redraw an open menu.
    @MainActor
    func testTheDailyCheckRunsOnce() async throws {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterOnceTests"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration), currentVersion: "9.0.0")
        let current = Data(#"{"tag_name": "v9.0.0", "html_url": "https://github.com", "body": null, "assets": []}"#.utf8)
        StubProtocol.answers = [current, current, current]
        StubProtocol.requests = 0
        var published = 0
        let updates = updater.$status.dropFirst().sink { _ in published += 1 }
        defer { updates.cancel() }
        async let first: Void = updater.check(userInitiated: false)
        async let second: Void = updater.check(userInitiated: false)
        _ = await (first, second)
        XCTAssertEqual(StubProtocol.requests, 1)
        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.status, .upToDate)
        XCTAssertEqual(published, 1)
    }

    /// Check Now while the daily check runs: its failure isn't what's shown.
    @MainActor
    func testCheckNowDuringTheDailyCheck() async throws {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterCheckNowTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration), currentVersion: "1.0.0")
        StubProtocol.answers = [nil, nil]
        let daily = Task { await updater.check(userInitiated: false) }
        await Task.yield()
        await updater.check(userInitiated: true)
        await daily.value
        XCTAssertEqual(updater.status, .failed("Your Mac isn't connected to the internet."))
    }

    /// What the daily check found while an update installs isn't shown, so it doesn't
    /// count as today's check: the next one is in an hour, not in a day.
    @MainActor
    func testADroppedAnswerIsAskedForAgain() async throws {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterDroppedTests"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration), currentVersion: "1.0.0")
        StubProtocol.answers = [Data(#"{"tag_name": "v9.0.0", "html_url": "https://github.com", "body": null, "assets": []}"#.utf8)]
        let daily = Task { await updater.check(userInitiated: false) }
        await Task.yield()
        updater.showForSnapshot(.downloading)
        await daily.value
        XCTAssertEqual(updater.status, .downloading)
        XCTAssertNil(defaults.object(forKey: "lastUpdateCheck"))
    }

    /// A Mac whose clock was set back has a last check in the future, and
    /// would otherwise wait for that date before it checks again.
    func testCheckIsDueAfterADayOrWhenTheClockWentBack() {
        let now = Date()
        XCTAssertFalse(Updater.isCheckDue(last: now.addingTimeInterval(-3600), now: now))
        XCTAssertTrue(Updater.isCheckDue(last: now.addingTimeInterval(-86_400), now: now))
        XCTAssertTrue(Updater.isCheckDue(last: now.addingTimeInterval(30 * 86_400), now: now))
    }

    /// An app that can't be replaced where it is says so before downloading.
    func testAppThatCannotBeReplacedIsRefusedUpFront() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer {
            try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: folder.path)
            try? FileManager.default.removeItem(at: folder)
        }
        let app = folder.appendingPathComponent("Rinsewrite.app")
        XCTAssertNil(Updater.cannotReplace(app))
        try FileManager.default.setAttributes([.posixPermissions: 0o555], ofItemAtPath: folder.path)
        XCTAssertEqual(Updater.cannotReplace(app)?.hasSuffix("replace itself in \(folder.lastPathComponent)."), true)
        // Where macOS runs an app opened straight from Downloads.
        let moved = URL(fileURLWithPath: "/private/var/folders/xx/T/AppTranslocation/\(UUID().uuidString)/d/Rinsewrite.app")
        XCTAssertEqual(Updater.cannotReplace(moved)?.contains("Applications folder"), true)
    }

    @MainActor
    func testBackgroundCheckDefersStatusChangeWhileMenuIsOpen() async throws {
        MenuOpening.startObserving()
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterMenuTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration), currentVersion: "1.0.0")
        updater.menuRetryDelay = 0.05

        let menu = NSMenu()
        NotificationCenter.default.post(name: NSMenu.didBeginTrackingNotification, object: menu)
        defer { NotificationCenter.default.post(name: NSMenu.didEndTrackingNotification, object: menu) }

        let newer = Data(#"{"tag_name": "v9.0.0", "html_url": "https://github.com", "body": null, "assets": []}"#.utf8)
        StubProtocol.error = URLError(.notConnectedToInternet)
        StubProtocol.answers = [newer]
        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.status, .idle)

        NotificationCenter.default.post(name: NSMenu.didEndTrackingNotification, object: menu)
        let releaseDeadline = Date().addingTimeInterval(2)
        while updater.availableRelease?.version != "9.0.0", Date() < releaseDeadline {
            try await Task.sleep(nanoseconds: 25_000_000)
        }
        XCTAssertEqual(updater.availableRelease?.version, "9.0.0")

        // A manual check started while a deferred background result is pending cancels the deferred one.
        let updater2 = Updater(defaults: defaults, session: URLSession(configuration: configuration), currentVersion: "1.0.0")
        updater2.menuRetryDelay = 0.05
        NotificationCenter.default.post(name: NSMenu.didBeginTrackingNotification, object: menu)
        StubProtocol.answers = [newer, nil]
        await updater2.check(userInitiated: false)
        XCTAssertEqual(updater2.status, .idle)
        await updater2.check(userInitiated: true)
        NotificationCenter.default.post(name: NSMenu.didEndTrackingNotification, object: menu)
        try await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertEqual(updater2.status, .failed("Your Mac isn't connected to the internet."))
    }

    @MainActor
    func testInstallIgnoresConcurrentCallWhenBusy() async throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let app = folder.appendingPathComponent("Rinsewrite.app")

        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterBusyTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration),
                              currentVersion: "1.0.0", bundleURL: app)
        let release = Release(tagName: "v9.0.0", pageURL: URL(string: "https://github.com")!, notes: nil,
                              assets: [.init(name: "Rinsewrite-9.0.0.dmg", downloadURL: URL(string: "https://example.com/app.dmg")!)])
        StubProtocol.requests = 0
        updater.showForSnapshot(.downloading)
        await updater.install(release)
        XCTAssertEqual(StubProtocol.requests, 0)
        XCTAssertEqual(updater.status, .downloading)
    }

    @MainActor
    func testDownloadURLErrorClassification() async throws {
        XCTAssertEqual(Updater.installFailure(URLError(.notConnectedToInternet)), "Your Mac isn't connected to the internet.")
        XCTAssertEqual(Updater.installFailure(URLError(.dataNotAllowed)), "Your Mac isn't connected to the internet.")
        XCTAssertEqual(Updater.installFailure(URLError(.timedOut)), "The download timed out. Try again.")
        XCTAssertEqual(Updater.installFailure(URLError(.networkConnectionLost)), "The connection dropped during the download. Try again.")
        XCTAssertEqual(Updater.installFailure(URLError(.cannotConnectToHost)), "The download failed. Try again.")
        XCTAssertEqual(Updater.installFailure(UpdateError("Custom")), "Custom")
        XCTAssertEqual(Updater.installFailure(NSError(domain: "test", code: 1)), "The update couldn't be installed.")

        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let app = folder.appendingPathComponent("Rinsewrite.app")

        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubProtocol.self]
        let suite = "RinsewriteUpdaterErrorTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer {
            defaults.removePersistentDomain(forName: suite)
            StubProtocol.error = URLError(.notConnectedToInternet)
        }
        let updater = Updater(defaults: defaults, session: URLSession(configuration: configuration),
                              currentVersion: "1.0.0", bundleURL: app)
        let release = Release(tagName: "v9.0.0", pageURL: URL(string: "https://github.com")!, notes: nil,
                              assets: [.init(name: "Rinsewrite-9.0.0.dmg", downloadURL: URL(string: "https://example.com/app.dmg")!)])
        StubProtocol.answers = [nil]
        StubProtocol.error = URLError(.timedOut)
        await updater.install(release)
        XCTAssertEqual(updater.status, .installFailed(release, "The download timed out. Try again."))
    }

    func testDetachFallsBackToDiskutilEject() {
        let mount = URL(fileURLWithPath: "/Volumes/TestMount")
        var calls: [(String, [String])] = []
        Updater.detach(mount) { tool, args in
            calls.append((tool, args))
        }
        XCTAssertEqual(calls.count, 1)
        XCTAssertEqual(calls.first?.0, "/usr/bin/hdiutil")
        XCTAssertEqual(calls.first?.1, ["detach", "/Volumes/TestMount", "-force"])

        calls.removeAll()
        Updater.detach(mount) { tool, args in
            calls.append((tool, args))
            if tool == "/usr/bin/hdiutil" { throw UpdateError("busy") }
        }
        XCTAssertEqual(calls.count, 2)
        XCTAssertEqual(calls[1].0, "/usr/sbin/diskutil")
        XCTAssertEqual(calls[1].1, ["eject", "/Volumes/TestMount"])
    }

    @MainActor
    func testRelaunchShutsDownBeforeOpeningNewApp() throws {
        let suite = "RinsewriteUpdaterRelaunchTests-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        let updater = Updater(defaults: defaults, currentVersion: "1.0.0")
        var events: [String] = []
        var createdNewInstance = false
        let done = expectation(description: "relaunch")
        // A rinse that's under way is finished first.
        var looks = 0
        updater.isMidRinse = {
            looks += 1
            if looks == 3 { events.append("rinsed") }
            return looks < 3
        }
        updater.prepareForRelaunch = { events.append("shutdown") }
        updater.openApplication = { _, config, completion in
            createdNewInstance = config.createsNewApplicationInstance
            events.append("open")
            completion(nil, nil)
        }
        updater.terminate = {
            events.append("terminate")
            done.fulfill()
        }
        updater.relaunch(URL(fileURLWithPath: "/Applications/Rinsewrite.app"))
        wait(for: [done], timeout: 5)
        XCTAssertEqual(events, ["rinsed", "shutdown", "open", "terminate"])
        XCTAssertTrue(createdNewInstance)

        // Failure case: shuts down, tries to open, reports status without calling terminate.
        events.removeAll()
        let failed = expectation(description: "relaunch failed")
        let updater2 = Updater(defaults: defaults, currentVersion: "1.0.0")
        updater2.isMidRinse = { true } // one that never ends isn't waited for
        updater2.prepareForRelaunch = { events.append("shutdown") }
        updater2.openApplication = { _, _, completion in
            events.append("open")
            completion(nil, NSError(domain: "test", code: 1))
            DispatchQueue.main.async { failed.fulfill() }
        }
        updater2.terminate = { events.append("terminate") }
        updater2.relaunch(URL(fileURLWithPath: "/Applications/Rinsewrite.app"), waitingUntil: Date().addingTimeInterval(0.3))
        wait(for: [failed], timeout: 5)
        XCTAssertEqual(events, ["shutdown", "open"])
        XCTAssertEqual(updater2.status, .needsReopening)
        // Its engine has stopped: no other check or update may start from here.
        Task { @MainActor in await updater2.check(userInitiated: true) }
        let waited = expectation(description: "a moment")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { waited.fulfill() }
        wait(for: [waited], timeout: 5)
        XCTAssertEqual(updater2.status, .needsReopening)
    }

    @MainActor
    func testCheckFailureClassificationAndAttachFallback() throws {
        XCTAssertEqual(Updater.checkFailure(URLError(.notConnectedToInternet)), "Your Mac isn't connected to the internet.")
        XCTAssertEqual(Updater.checkFailure(URLError(.timedOut)), "GitHub took too long to answer. Try again later.")
        XCTAssertEqual(Updater.checkFailure(HTTPStatusError(code: 403)), "GitHub is limiting update checks from your network. Try again in an hour.")
        XCTAssertEqual(Updater.checkFailure(HTTPStatusError(code: 429)), "GitHub is limiting update checks from your network. Try again in an hour.")
        XCTAssertEqual(Updater.checkFailure(HTTPStatusError(code: 503)), "GitHub isn't working right now. Try again later.")
        XCTAssertEqual(Updater.checkFailure(HTTPStatusError(code: 418)), "GitHub returned an error (418). Try again later.")
        XCTAssertEqual(Updater.checkFailure(NSError(domain: "test", code: 1)), "GitHub's answer couldn't be read. Try again later.")

        // Multi-entity plist (first entity has no mount-point) + diskutil fallback.
        let plist = try PropertyListSerialization.data(fromPropertyList: [
            "system-entities": [
                ["content-hint": "GUID_partition_scheme"],
                ["mount-point": "/Volumes/Rinsewrite"],
            ],
        ], format: .xml, options: 0)
        var calls: [String] = []
        let mounted = try Updater.attach(URL(fileURLWithPath: "/tmp/test.dmg")) { tool, _ in
            calls.append(tool)
            if tool == "/usr/bin/hdiutil" { throw UpdateError("deprecated") }
            return plist
        }
        XCTAssertEqual(mounted.path, "/Volumes/Rinsewrite")
        XCTAssertEqual(calls, ["/usr/bin/hdiutil", "/usr/sbin/diskutil"])

        XCTAssertThrowsError(try Updater.attach(URL(fileURLWithPath: "/tmp/test.dmg")) { _, _ in
            throw UpdateError("failed")
        })
    }
}
