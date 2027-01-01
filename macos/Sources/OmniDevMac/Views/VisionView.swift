import Foundation
import SwiftUI
import UniformTypeIdentifiers

enum VisionImageLoader {
    static let maxBytes = 10 * 1024 * 1024
    static let supportedContentTypes: [String: String] = [
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
    ]

    struct LoadedImage: Equatable {
        let data: Data
        let contentType: String
        let filename: String
    }

    enum LoadError: LocalizedError, Equatable {
        case unreadable
        case oversized(actualBytes: Int)
        /// The file was read only up to the limit, so its size is not known: it is at least `minBytes`.
        case oversizedAtLeast(minBytes: Int)
        case unsupportedType(String)
        case empty

        var errorDescription: String? {
            switch self {
            case .unreadable:
                return "Could not read the selected image file."
            case .oversized(let actualBytes):
                return VisionImageLoader.oversizeMessage(actualBytes: actualBytes)
            case .oversizedAtLeast(let minBytes):
                return "The image is larger than the 10 MB limit: at least \(byteCount(minBytes)) bytes were read."
            case .unsupportedType(let ext):
                return "Unsupported image type \".\(ext)\". Choose a PNG, JPEG, WebP, or GIF."
            case .empty:
                return "The selected image file is empty."
            }
        }
    }

    /// One-decimal megabytes round to the same value as the limit for a file
    /// only a few bytes over it, so "10.0 MB, which exceeds the 10 MB limit"
    /// reads as a contradiction. Report the byte counts in that case.
    static func oversizeMessage(actualBytes: Int) -> String {
        let limit = maxBytes
        let mb = String(format: "%.1f", Double(actualBytes) / (1024 * 1024))
        let limitMB = String(format: "%.1f", Double(limit) / (1024 * 1024))
        guard mb == limitMB else {
            return "Image is \(mb) MB, which exceeds the 10 MB limit."
        }
        return "Image is \(byteCount(actualBytes)) bytes, which exceeds the 10 MB limit (\(byteCount(limit)) bytes)."
    }

    static func byteCount(_ bytes: Int) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.usesGroupingSeparator = true
        formatter.groupingSeparator = ","
        formatter.locale = Locale(identifier: "en_US_POSIX")
        return formatter.string(from: NSNumber(value: bytes)) ?? String(bytes)
    }

    static func fileSize(at url: URL) throws -> Int {
        // FileManager, not URL.resourceValues: URL caches the values it has read, so a file replaced after an earlier
        // check (an atomic write replaces it) can still answer with its old size. That stale answer is what let a
        // grown file through the check in `load`.
        let attributes: [FileAttributeKey: Any]
        do {
            attributes = try FileManager.default.attributesOfItem(atPath: url.path)
        } catch {
            throw LoadError.unreadable
        }
        guard attributes[.type] as? FileAttributeType == .typeRegular,
              let size = attributes[.size] as? NSNumber else {
            throw LoadError.unreadable
        }
        return size.intValue
    }

    static func load(url: URL, maxBytes: Int = Self.maxBytes) throws -> LoadedImage {
        let ext = url.pathExtension.lowercased()
        guard let contentType = supportedContentTypes[ext] else {
            throw LoadError.unsupportedType(ext.isEmpty ? "unknown" : ext)
        }

        // Check size before allocating the full data buffer.
        let size = try fileSize(at: url)
        guard size <= maxBytes else {
            throw LoadError.oversized(actualBytes: size)
        }

        let data: Data
        do {
            // Bounded read so a file that grows after the size check cannot
            // allocate an unbounded buffer.
            let handle = try FileHandle(forReadingFrom: url)
            defer { try? handle.close() }
            data = try handle.read(upToCount: maxBytes + 1) ?? Data()
        } catch let error as LoadError {
            throw error
        } catch {
            throw LoadError.unreadable
        }

        guard !data.isEmpty else { throw LoadError.empty }
        guard data.count <= maxBytes else {
            // The read stopped at maxBytes + 1, so its count is a lower bound and never the size of a file that grew
            // after the check above. Ask once more for the size it has now; when that answer is over the limit too it
            // is the exact size, and only when it is not is the read all that is known.
            let measured = (try? fileSize(at: url)) ?? data.count
            throw measured > maxBytes ? LoadError.oversized(actualBytes: measured)
                                      : LoadError.oversizedAtLeast(minBytes: data.count)
        }
        guard NSImage(data: data) != nil else {
            throw LoadError.unreadable
        }

        return LoadedImage(data: data, contentType: contentType, filename: url.lastPathComponent)
    }
}

/// Native Vision Lab: analyze, OCR, or custom-prompt a local image with
/// the on-device vision model.
struct VisionView: View {
    @ObservedObject var manager: LocalStackManager
    @StateObject private var run = ModuleRun<BackendClient.VisionResult>()
    @State private var imageURL: URL?
    @State private var image: NSImage?
    @State private var mode = "analyze"
    @State private var prompt = ""
    @State private var showImporter = false
    @State private var loadError: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                ModuleCard {
                    VStack(alignment: .leading, spacing: 12) {
                        HStack(spacing: 12) {
                            Button("Choose Image…") {
                                showImporter = true
                            }

                            if let imageURL {
                                Text(imageURL.lastPathComponent)
                                    .font(.callout.monospaced())
                                    .foregroundStyle(.secondary)
                            }

                            Spacer()

                            Picker("Mode", selection: $mode) {
                                Text("Analyze").tag("analyze")
                                Text("OCR").tag("ocr")
                                Text("Custom").tag("custom")
                            }
                            .frame(width: 220)

                            Button {
                                analyze()
                            } label: {
                                if run.isRunning {
                                    ProgressView().controlSize(.small)
                                } else {
                                    Text("Analyze")
                                }
                            }
                            .buttonStyle(.borderedProminent)
                            .tint(.omniAccent)
                            .disabled(imageURL == nil || run.isRunning)
                        }

                        if mode == "custom" {
                            TextField("Ask about the image…", text: $prompt)
                                .textFieldStyle(.roundedBorder)
                                .onSubmit(analyze)
                        }

                        if let image {
                            Image(nsImage: image)
                                .resizable()
                                .aspectRatio(contentMode: .fit)
                                .frame(maxHeight: 260)
                                .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
                        }
                    }
                }

                if let message = loadError ?? run.error {
                    ErrorBanner(message: message)
                }

                if let result = run.output {
                    ModuleCard(title: "Result — \(result.model)") {
                        MonoResult(text: result.result, maxHeight: 420)
                    }
                }
            }
            .padding(22)
        }
        .background(.background)
        .navigationTitle("Vision Lab")
        .navigationSubtitle("Image analysis and OCR — the image never leaves your Mac.")
        .fileImporter(
            isPresented: $showImporter,
            allowedContentTypes: [.png, .jpeg, .webP, .gif]
        ) { result in
            loadError = nil
            run.reset()
            guard case .success(let url) = result else { return }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            do {
                let loaded = try VisionImageLoader.load(url: url)
                imageURL = url
                image = NSImage(data: loaded.data)
            } catch {
                imageURL = nil
                image = nil
                loadError = error.localizedDescription
            }
        }
    }

    private func analyze() {
        guard let imageURL else { return }
        loadError = nil
        let scoped = imageURL.startAccessingSecurityScopedResource()
        defer { if scoped { imageURL.stopAccessingSecurityScopedResource() } }
        let loaded: VisionImageLoader.LoadedImage
        do {
            // Enforce the same limit when analysis begins; the file may have
            // changed after selection.
            loaded = try VisionImageLoader.load(url: imageURL)
        } catch {
            loadError = error.localizedDescription
            return
        }
        let mode = mode
        let prompt = mode == "custom" ? prompt : ""
        let client = manager.backendClient
        run.run {
            try await client.analyzeImage(
                data: loaded.data,
                filename: loaded.filename,
                contentType: loaded.contentType,
                mode: mode,
                prompt: prompt
            )
        }
    }
}
