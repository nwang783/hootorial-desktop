import CoreImage
@preconcurrency import ScreenCaptureKit

/// The macOS picker grants access to one selected window. No system audio.
@MainActor
final class WindowShare: NSObject, SCContentSharingPickerObserver,
                         SCStreamDelegate, SCStreamOutput {
    private let send: ([String: Any]) -> Void
    private let picker = SCContentSharingPicker.shared
    private let frames = DispatchQueue(label: "Hootorial.frames", qos: .userInitiated)
    private nonisolated static let context = CIContext()
    private var current: SCStream?
    let id: Int
    private var active = false

    init(id: Int, send: @escaping ([String: Any]) -> Void) {
        self.id = id
        self.send = send
    }

    func present() {
        active = true
        var config = SCContentSharingPickerConfiguration()
        config.allowedPickerModes = .singleWindow
        config.allowsChangingSelectedContent = false
        if let ownID = Bundle.main.bundleIdentifier { config.excludedBundleIDs = [ownID] }
        picker.defaultConfiguration = config
        picker.add(self)
        picker.isActive = true
        picker.present()
    }

    func stop() {
        guard active else { return }
        active = false
        picker.remove(self)
        picker.isActive = false
        current?.stopCapture(completionHandler: nil)
        current = nil
        send(["id": id])
    }

    nonisolated func contentSharingPicker(_ picker: SCContentSharingPicker, didCancelFor stream: SCStream?) {
        Task { @MainActor in self.stop() }
    }

    nonisolated func contentSharingPickerStartDidFailWithError(_ error: Error) {
        Task { @MainActor in self.stop() }
    }

    nonisolated func contentSharingPicker(_ picker: SCContentSharingPicker,
                                          didUpdateWith filter: SCContentFilter, for stream: SCStream?) {
        Task { @MainActor in self.start(filter) }
    }

    private func start(_ filter: SCContentFilter) {
        guard active, current == nil else { return }
        let size = filter.contentRect.size
        let scale = min(CGFloat(filter.pointPixelScale), 1536 / max(size.width, size.height, 1))
        let config = SCStreamConfiguration()
        config.width = max(2, Int(size.width * scale))
        config.height = max(2, Int(size.height * scale))
        config.minimumFrameInterval = CMTime(value: 1, timescale: 12)
        config.showsCursor = false
        config.capturesAudio = false
        let stream = SCStream(filter: filter, configuration: config, delegate: self)
        current = stream
        do {
            try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: frames)
            stream.startCapture { error in
                guard error != nil else { return }
                Task { @MainActor in if self.current === stream { self.stop() } }
            }
        } catch { stop() }
    }

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        Task { @MainActor in if self.current === stream { self.stop() } }
    }

    // Encode on the stream queue. Ignore any late frame after stop or a new selection.
    nonisolated func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer,
                            of type: SCStreamOutputType) {
        guard sampleBuffer.isValid, let pixels = sampleBuffer.imageBuffer else { return }
        let image = CIImage(cvPixelBuffer: pixels)
        guard let jpeg = Self.context.jpegRepresentation(of: image, colorSpace: CGColorSpaceCreateDeviceRGB())
        else { return }
        let base64 = jpeg.base64EncodedString()
        Task { @MainActor in
            guard self.current === stream else { return }
            self.send(["id": self.id, "jpeg": base64])
        }
    }
}
