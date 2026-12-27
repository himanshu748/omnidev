import AppKit
import Foundation

/// Lightweight update check against GitHub Releases — no framework, no
/// background daemon. Invoked from the OmniDev menu and the menu-bar extra.
@MainActor
enum UpdateChecker {
    private struct Release: Decodable {
        let tagName: String
        let htmlUrl: String

        enum CodingKeys: String, CodingKey {
            case tagName = "tag_name"
            case htmlUrl = "html_url"
        }
    }

    enum Outcome: Equatable {
        case updateAvailable(version: String, url: URL)
        case upToDate
        case noRelease
        case unavailable
    }

    static func checkForUpdates() async {
        switch await fetchOutcome() {
        case let .updateAvailable(version, url):
            presentUpdateAvailable(version: version, url: url)
        case .upToDate:
            presentNotice(
                title: "You're up to date",
                note: "OmniDev \(AppInfo.version) is the latest version."
            )
        case .noRelease:
            presentNotice(
                title: "No published release",
                note: "GitHub has no published OmniDev release to compare with this build."
            )
        case .unavailable:
            presentNotice(
                title: "Couldn't check for updates",
                note: "GitHub did not return a usable release. Try Check for Updates again later."
            )
        }
    }

    static func fetchOutcome(
        load: (URL) async throws -> (Data, URLResponse) = { try await URLSession.shared.data(from: $0) }
    ) async -> Outcome {
        let url = URL(string: "https://api.github.com/repos/\(AppInfo.repository)/releases/latest")!
        do {
            let (data, response) = try await load(url)
            guard let http = response as? HTTPURLResponse else { return .unavailable }
            if http.statusCode == 404 { return .noRelease }
            guard http.statusCode == 200 else { return .unavailable }

            let release = try JSONDecoder().decode(Release.self, from: data)
            let latest = release.tagName.hasPrefix("v") ? String(release.tagName.dropFirst()) : release.tagName
            let versionCore = latest.prefix(while: { $0 != "-" && $0 != "+" })
            guard versionCore.split(separator: ".", omittingEmptySubsequences: false)
                .allSatisfy({ !$0.isEmpty && $0.allSatisfy(\.isNumber) && Int($0) != nil }),
                !versionCore.isEmpty
            else { return .unavailable }
            if isNewer(String(versionCore), than: AppInfo.version) {
                return .updateAvailable(version: latest, url: URL(string: release.htmlUrl) ?? AppInfo.releasesURL)
            }
            return .upToDate
        } catch {
            return .unavailable
        }
    }

    static func isNewer(_ candidate: String, than current: String) -> Bool {
        let lhs = candidate.split(separator: ".").compactMap { Int($0.prefix(while: \.isNumber)) }
        let rhs = current.split(separator: ".").compactMap { Int($0.prefix(while: \.isNumber)) }
        for index in 0..<max(lhs.count, rhs.count) {
            let a = index < lhs.count ? lhs[index] : 0
            let b = index < rhs.count ? rhs[index] : 0
            if a != b { return a > b }
        }
        return false
    }

    private static func presentUpdateAvailable(version: String, url: URL) {
        let alert = NSAlert()
        alert.messageText = "OmniDev \(version) is available"
        alert.informativeText = "You are running \(AppInfo.version). Open the release page to download the update."
        alert.addButton(withTitle: "View Release")
        alert.addButton(withTitle: "Later")
        if alert.runModal() == .alertFirstButtonReturn {
            NSWorkspace.shared.open(url)
        }
    }

    private static func presentNotice(title: String, note: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = note
        alert.addButton(withTitle: "Close")
        alert.runModal()
    }
}
