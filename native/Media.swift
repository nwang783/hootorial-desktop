import WebKit

/// Both hosts pass only commands from the local main frame to this object.
@MainActor
final class Media {
    private weak var view: WKWebView?
    private lazy var voice = Voice { [weak self] line in
        self?.emit("window.dispatchEvent(new CustomEvent('native-voice', {detail: JSON.parse(value)}))", line)
    }
    private var share: WindowShare?
    private var scheduling: WKPreferences.InactiveSchedulingPolicy?

    init(view: WKWebView) {
        self.view = view
    }

    private func emit(_ script: String, _ value: Any) {
        view?.callAsyncJavaScript(script, arguments: ["value": value], in: nil, in: .page,
                                  completionHandler: nil)
    }

    func receive(_ channel: String, _ line: String) {
        guard line.utf8.count <= 32_768 else { return }
        switch channel {
        case "voice":
            voice.receive(line)
        case "windowShare":
            guard let id = Int(line) else { return }
            if id < 0 {
                if id == -(share?.id ?? 0) { share?.stop(); share = nil }
                return
            }
            guard id > 0 else { return }
            share?.stop()
            // Continue processing the shared window while another app covers the desk.
            scheduling = view?.configuration.preferences.inactiveSchedulingPolicy
            view?.configuration.preferences.inactiveSchedulingPolicy = .none
            share = WindowShare(id: id) { [weak self] frame in
                if frame["jpeg"] == nil, let previous = self?.scheduling {
                    self?.view?.configuration.preferences.inactiveSchedulingPolicy = previous
                    self?.scheduling = nil
                }
                self?.emit("window.hootWindowFrame(value)", frame)
            }
            share?.present()
        default: break
        }
    }

    func stop() {
        view = nil
        share?.stop()
        share = nil
        voice.stop()
    }
}
