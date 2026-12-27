import XCTest
@testable import OmniDevMac

final class UpdateCheckerTests: XCTestCase {
    @MainActor
    func testPublishedReleaseIsComparedWithInstalledVersion() async {
        let newRelease = await outcome(200, release(tag: "v99.0.0"))
        XCTAssertEqual(newRelease, .updateAvailable(
            version: "99.0.0",
            url: URL(string: "https://github.com/himanshu748/omnidev/releases/tag/v99.0.0")!
        ))
        let currentRelease = await outcome(200, release(tag: AppInfo.version))
        XCTAssertEqual(currentRelease, .upToDate)
    }

    @MainActor
    func testMissingReleaseIsDistinctFromUnavailableService() async {
        let noRelease = await outcome(404)
        XCTAssertEqual(noRelease, .noRelease)
        for status in [403, 429, 500, 503] {
            let result = await outcome(status)
            XCTAssertEqual(result, .unavailable, "HTTP \(status)")
        }
    }

    @MainActor
    func testOfflineAndInvalidResponsesAreUnavailable() async {
        let offline = await UpdateChecker.fetchOutcome { _ in
            throw URLError(.notConnectedToInternet)
        }
        XCTAssertEqual(offline, .unavailable)
        let nonHTTP = await UpdateChecker.fetchOutcome { url in
            (Data(), URLResponse(url: url, mimeType: nil, expectedContentLength: 0, textEncodingName: nil))
        }
        XCTAssertEqual(nonHTTP, .unavailable)
        for body in ["bad JSON", "{}", release(tag: ""), release(tag: "vlatest"), release(tag: "v1..0")] {
            let result = await outcome(200, body)
            XCTAssertEqual(result, .unavailable, body)
        }
    }

    func testNumericComponentOrdering() async {
        await MainActor.run {
            for (candidate, current, expected) in [
                ("0.7.10", "0.7.9", true),
                ("0.7.9", "0.7.10", false),
                ("1.0.0", "0.99.99", true),
                ("0.8.0", "0.7.99", true),
                ("0.7.1", "0.7.1", false),
            ] {
                XCTAssertEqual(UpdateChecker.isNewer(candidate, than: current), expected,
                               "\(candidate) compared with \(current)")
            }
        }
    }

    func testMissingComponentsAreZero() async {
        await MainActor.run {
            XCTAssertFalse(UpdateChecker.isNewer("1.2", than: "1.2.0"))
            XCTAssertFalse(UpdateChecker.isNewer("1.2.0", than: "1.2"))
            XCTAssertTrue(UpdateChecker.isNewer("1.2.1", than: "1.2"))
        }
    }

    @MainActor
    private func outcome(_ status: Int, _ body: String = "{}") async -> UpdateChecker.Outcome {
        await UpdateChecker.fetchOutcome { url in
            XCTAssertEqual(url.absoluteString, "https://api.github.com/repos/himanshu748/omnidev/releases/latest")
            let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil)!
            return (Data(body.utf8), response)
        }
    }

    private func release(tag: String) -> String {
        """
        {"tag_name":"\(tag)","html_url":"https://github.com/himanshu748/omnidev/releases/tag/\(tag)"}
        """
    }
}
