import Cocoa
import WebKit

@MainActor
final class Desk: NSObject, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    let view: WKWebView
    private let entry: URL
    private var stopped = false
    private lazy var engine = Engine { [weak self] line in
        DispatchQueue.main.async {
            self?.deliver("window.hootReceive(JSON.parse(value))", line)
        }
    }
    private lazy var media = Media(view: view)

    init(resources: URL) throws {
        let web = resources.appendingPathComponent("web")
        entry = web.appendingPathComponent("index.html")
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.mediaTypesRequiringUserActionForPlayback = []
        let controller = config.userContentController
        for name in ["bridge.js", "window.js"] {
            let script = try String(contentsOf: resources.appendingPathComponent(name), encoding: .utf8)
            controller.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentStart,
                                                   forMainFrameOnly: true))
        }
        view = WKWebView(frame: .zero, configuration: config)
        super.init()
        view.uiDelegate = self
        view.navigationDelegate = self
        for name in ["hoot", "voice", "windowShare"] { controller.add(self, name: name) }
        // A failed launch is reported when the web client sends its first hello.
        try? engine.start(in: resources.appendingPathComponent("runtime"))
        view.loadFileURL(entry, allowingReadAccessTo: web)
    }

    private func deliver(_ script: String, _ value: Any) {
        guard !stopped else { return }
        view.callAsyncJavaScript(script, arguments: ["value": value], in: nil, in: .page,
                                 completionHandler: nil)
    }

    private func trusted(_ frame: WKFrameInfo) -> Bool {
        frame.isMainFrame && frame.request.url?.standardizedFileURL == entry.standardizedFileURL
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard !stopped, trusted(message.frameInfo), let line = message.body as? String else { return }
        if message.name == "hoot" { engine.send(line) }
        else { media.receive(message.name, line) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let allowed = action.targetFrame?.isMainFrame == true
            && action.request.url?.standardizedFileURL == entry.standardizedFileURL
        decisionHandler(allowed ? .allow : .cancel)
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(trusted(frame) ? .prompt : .deny)
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard trusted(frame), let window = view.window else { return completionHandler(nil) }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { result in completionHandler(result == .OK ? panel.urls : nil) }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        stop()
        let alert = NSAlert()
        alert.messageText = "The desk closed unexpectedly. Reopen Hootorial to start a new session."
        alert.runModal()
        NSApp.terminate(nil)
    }

    func stop() {
        guard !stopped else { return }
        stopped = true
        view.configuration.userContentController.removeAllScriptMessageHandlers()
        view.setCameraCaptureState(.none, completionHandler: nil)
        view.setMicrophoneCaptureState(.none, completionHandler: nil)
        media.stop()
        engine.stop()
    }
}
