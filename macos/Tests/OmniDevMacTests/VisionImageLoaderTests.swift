import AppKit
import XCTest
@testable import OmniDevMac

final class VisionImageLoaderTests: XCTestCase {
    private func temporaryDirectory() throws -> URL {
        let directory = FileManager.default.temporaryDirectory
            .appendingPathComponent("omnidev-vision-tests-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        addTeardownBlock {
            try? FileManager.default.removeItem(at: directory)
        }
        return directory
    }

    private func makePNGData() throws -> Data {
        let size = NSSize(width: 2, height: 2)
        let image = NSImage(size: size, flipped: false) { rect in
            NSColor.systemBlue.setFill()
            rect.fill()
            return true
        }
        guard let tiff = image.tiffRepresentation,
              let rep = NSBitmapImageRep(data: tiff),
              let data = rep.representation(using: .png, properties: [:]) else {
            throw NSError(domain: "VisionImageLoaderTests", code: 1)
        }
        return data
    }

    private func writeFixture(named name: String, data: Data, in directory: URL? = nil) throws -> URL {
        let dir: URL
        if let directory {
            dir = directory
        } else {
            dir = try temporaryDirectory()
        }
        let url = dir.appendingPathComponent(name)
        try data.write(to: url, options: .atomic)
        return url
    }

    /// Fake importer/analyze seam: only "calls the model" when loading succeeds.
    private final class FakeImporter {
        private(set) var modelCalls = 0
        private(set) var loaded: VisionImageLoader.LoadedImage?

        @discardableResult
        func importImage(at url: URL, maxBytes: Int = VisionImageLoader.maxBytes) throws -> VisionImageLoader.LoadedImage {
            let image = try VisionImageLoader.load(url: url, maxBytes: maxBytes)
            loaded = image
            return image
        }

        func analyzeSelected(url: URL, maxBytes: Int = VisionImageLoader.maxBytes) throws -> VisionImageLoader.LoadedImage {
            // Mirrors VisionView.analyze(): re-validate at analysis time, then
            // only call the model when the file is valid.
            let image = try VisionImageLoader.load(url: url, maxBytes: maxBytes)
            modelCalls += 1
            return image
        }
    }

    func testDefaultLimitIsTenMegabytes() {
        XCTAssertEqual(VisionImageLoader.maxBytes, 10 * 1024 * 1024)
    }

    func testLoadsValidImageJustBelowLimit() throws {
        let png = try makePNGData()
        let limit = png.count + 1
        let url = try writeFixture(named: "below.png", data: png)

        let loaded = try VisionImageLoader.load(url: url, maxBytes: limit)

        XCTAssertEqual(loaded.contentType, "image/png")
        XCTAssertEqual(loaded.filename, "below.png")
        XCTAssertEqual(loaded.data, png)
    }

    func testLoadsValidImageAtLimit() throws {
        let png = try makePNGData()
        let url = try writeFixture(named: "exact.png", data: png)

        let loaded = try VisionImageLoader.load(url: url, maxBytes: png.count)

        XCTAssertEqual(loaded.data.count, png.count)
    }

    func testRejectsOversizeImageBeforeModelCall() throws {
        let png = try makePNGData()
        let url = try writeFixture(named: "above.png", data: png)
        let importer = FakeImporter()

        XCTAssertThrowsError(try importer.importImage(at: url, maxBytes: png.count - 1)) { error in
            XCTAssertEqual(
                error as? VisionImageLoader.LoadError,
                .oversized(actualBytes: png.count)
            )
        }
        XCTAssertNil(importer.loaded)
        XCTAssertEqual(importer.modelCalls, 0)
    }

    func testRejectsFileThatGrowsAfterSelection() throws {
        let small = try makePNGData()
        let dir = try temporaryDirectory()
        let url = try writeFixture(named: "changes.png", data: small, in: dir)
        let importer = FakeImporter()
        let limit = small.count

        let selected = try importer.importImage(at: url, maxBytes: limit)
        XCTAssertEqual(selected.data.count, small.count)

        // File changes after selection and before analysis.
        var grown = small
        grown.append(Data(repeating: 0, count: 16))
        try grown.write(to: url, options: .atomic)

        XCTAssertThrowsError(try importer.analyzeSelected(url: url, maxBytes: limit)) { error in
            XCTAssertEqual(
                error as? VisionImageLoader.LoadError,
                .oversized(actualBytes: grown.count)
            )
        }
        XCTAssertEqual(importer.modelCalls, 0, "No model call when the selected file becomes oversized.")
    }

    func testBoundedReadIsReportedAsALowerBoundNotAsTheSize() {
        let error = VisionImageLoader.LoadError.oversizedAtLeast(minBytes: VisionImageLoader.maxBytes + 1)
        let message = error.errorDescription ?? ""
        XCTAssertTrue(message.contains("larger than the 10 MB limit"), message)
        XCTAssertTrue(message.contains("at least"), message)
        XCTAssertTrue(message.contains("10,485,761"), message)
    }

    func testOversizeMessageShowsBytesWhenRoundingMatchesTheLimit() {
        let error = VisionImageLoader.LoadError.oversized(actualBytes: VisionImageLoader.maxBytes + 1)

        XCTAssertEqual(
            error.errorDescription,
            "Image is 10,485,761 bytes, which exceeds the 10 MB limit (10,485,760 bytes)."
        )
    }

    func testOversizeMessageKeepsMegabytesWhenRoundingDiffers() {
        let error = VisionImageLoader.LoadError.oversized(actualBytes: VisionImageLoader.maxBytes * 2)

        XCTAssertEqual(error.errorDescription, "Image is 20.0 MB, which exceeds the 10 MB limit.")
    }

    func testRejectsUnreadableOrInvalidImage() throws {
        let url = try writeFixture(named: "broken.png", data: Data("not an image".utf8))
        let importer = FakeImporter()

        XCTAssertThrowsError(try importer.importImage(at: url, maxBytes: 1024)) { error in
            XCTAssertEqual(error as? VisionImageLoader.LoadError, .unreadable)
        }
        XCTAssertEqual(importer.modelCalls, 0)
    }

    func testRejectsEmptyFile() throws {
        let url = try writeFixture(named: "empty.png", data: Data())
        let importer = FakeImporter()

        XCTAssertThrowsError(try importer.importImage(at: url, maxBytes: 1024)) { error in
            XCTAssertEqual(error as? VisionImageLoader.LoadError, .empty)
        }
        XCTAssertEqual(importer.modelCalls, 0)
    }

    func testRejectsUnsupportedType() throws {
        let png = try makePNGData()
        let url = try writeFixture(named: "image.bmp", data: png)

        XCTAssertThrowsError(try VisionImageLoader.load(url: url, maxBytes: 1024)) { error in
            XCTAssertEqual(error as? VisionImageLoader.LoadError, .unsupportedType("bmp"))
        }
    }
}
