import WebKit

// Only the main desk webview can control media.
@MainActor private var media: Media?

@_cdecl("hoot_media")
@MainActor public func receive(_ view: UnsafeMutableRawPointer,
                               _ channel: UnsafePointer<CChar>, _ line: UnsafePointer<CChar>) {
    if media == nil {
        let web = Unmanaged<WKWebView>.fromOpaque(view).takeUnretainedValue()
        media = Media(view: web)
    }
    media?.receive(String(cString: channel), String(cString: line))
}

@_cdecl("hoot_stop_media")
@MainActor public func stopMedia() {
    floatingPad?.detach()
    media?.stop()
    media = nil
}

// Tauri keeps its hidden owner window and sandbox. A nonactivating NSPanel can
// join another application's full-screen Space without activating the main desk.
@MainActor private var floatingPad: ScratchpadPanel?

private final class PadGrip: NSView {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .openHand) }
}

private final class ScratchpadPanel: NSPanel {
    private weak var host: NSView?
    private weak var web: WKWebView?

    init(web: WKWebView) {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 416, height: 346),
                   styleMask: [.titled, .resizable, .nonactivatingPanel, .fullSizeContentView],
                   backing: .buffered, defer: false)
        self.web = web
        host = web.superview
        title = "Hootorial Scratchpad"
        titleVisibility = .hidden
        titlebarAppearsTransparent = true
        isReleasedWhenClosed = false
        isFloatingPanel = true
        becomesKeyOnlyIfNeeded = true
        hidesOnDeactivate = false
        isExcludedFromWindowsMenu = true
        tabbingMode = .disallowed
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .canJoinAllApplications, .fullScreenAuxiliary, .ignoresCycle]
        animationBehavior = .none
        for button in [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton] {
            standardWindowButton(button)?.isHidden = true
        }
        guard let content = contentView else { return }
        web.removeFromSuperview()
        web.autoresizingMask = [.width, .height]
        web.frame = content.bounds
        content.addSubview(web)
        let grip = PadGrip(frame: NSRect(x: 0, y: content.bounds.height-40,
                                         width: content.bounds.width-96, height: 40))
        grip.autoresizingMask = [.width, .minYMargin]
        content.addSubview(grip)
    }

    func detach() {
        orderOut(nil)
        if let web, let host {
            web.removeFromSuperview()
            web.frame = host.bounds
            host.addSubview(web)
        }
        close()
        floatingPad = nil
    }
}

@_cdecl("hoot_pad_layout")
@MainActor public func padLayout(_ view: UnsafeMutableRawPointer, _ mode: Int32) {
    let web = Unmanaged<WKWebView>.fromOpaque(view).takeUnretainedValue()
    if mode == 0 {
        floatingPad?.detach()
        floatingPad = ScratchpadPanel(web: web)
    }
    guard let panel = floatingPad, web.window === panel else { return }
    if mode == 4 { panel.detach(); return }
    let screen = mode == 0 ? NSScreen.screens.first(where: { $0.frame.contains(NSEvent.mouseLocation) }) : panel.screen
    guard let bounds = (screen ?? NSScreen.main)?.visibleFrame.insetBy(dx: 16, dy: 16) else { return }
    let old = panel.frame
    let collapsed = mode == 1
    let size = collapsed ? NSSize(width: 246, height: 40) :
        mode == 2 ? NSSize(width: 680, height: 530) : NSSize(width: 416, height: 346)
    panel.minSize = collapsed ? size : NSSize(width: 324, height: 228)
    panel.maxSize = collapsed ? size : NSSize(width: 10000, height: 10000)
    let width = min(bounds.width, size.width), height = min(bounds.height, size.height)
    let left = mode == 0 ? bounds.maxX - width : old.midX > bounds.midX ? old.maxX - width : old.minX
    let bottom = mode == 0 ? bounds.minY : old.midY < bounds.midY ? old.minY : old.maxY - height
    let frame = NSRect(x: min(max(left, bounds.minX), bounds.maxX - width),
                       y: min(max(bottom, bounds.minY), bounds.maxY - height), width: width, height: height)
    panel.setFrame(frame, display: true)
    if mode == 0 { panel.orderFrontRegardless() }
}
