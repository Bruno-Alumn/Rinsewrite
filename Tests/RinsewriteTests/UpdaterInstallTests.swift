import XCTest
@testable import Rinsewrite

/// Answers the updater's requests in order, without the network.
private final class StubProtocol: URLProtocol {
    /// One entry per request: GitHub's JSON, or nil for a Mac that's offline.
    static var answers: [Data?] = []

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        guard !Self.answers.isEmpty, let body = Self.answers.removeFirst(), let url = request.url,
              let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: nil, headerFields: nil) else {
            client?.urlProtocol(self, didFailWithError: URLError(.notConnectedToInternet))
            return
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

final class UpdaterInstallTests: XCTestCase {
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

        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.availableRelease?.version, "9.0.0")
        await updater.check(userInitiated: false)
        XCTAssertEqual(updater.availableRelease?.version, "9.0.0")
    }
}
