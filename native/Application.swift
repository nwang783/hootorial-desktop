import Cocoa
import WebKit

@main @MainActor
final class Application: NSObject, NSApplicationDelegate {
    static func main() {
        signal(SIGPIPE, SIG_IGN)
        let app = NSApplication.shared
        let delegate = Application()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.mainMenu = menu()
        withExtendedLifetime(delegate) { app.run() }
    }

    private var window: NSWindow!
    private var desk: Desk!

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let resources = Bundle.main.resourceURL, let desk = try? Desk(resources: resources) else {
            let alert = NSAlert()
            alert.messageText = "Hootorial is missing files. Rebuild the app and open it again."
            alert.runModal()
            NSApp.terminate(nil)
            return
        }
        self.desk = desk
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1250, height: 805),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Hootorial"
        window.isReleasedWhenClosed = false
        window.contentMinSize = NSSize(width: 780, height: 580)
        window.contentView = desk.view
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        desk?.stop()
    }

    private static func menu() -> NSMenu {
        let bar = NSMenu()
        let app = NSMenu()
        bar.addItem(withTitle: "Hootorial", action: nil, keyEquivalent: "").submenu = app
        app.addItem(withTitle: "Hide Hootorial", action: #selector(NSApplication.hide), keyEquivalent: "h")
        app.addItem(withTitle: "Quit Hootorial", action: #selector(NSApplication.terminate), keyEquivalent: "q")
        let edit = NSMenu(title: "Edit")
        bar.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu = edit
        for (title, action, key) in [("Undo", "undo:", "z"), ("Redo", "redo:", "Z"),
                                     ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
                                     ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] {
            edit.addItem(withTitle: title, action: Selector(action), keyEquivalent: key)
        }
        let file = NSMenu(title: "Window")
        bar.addItem(withTitle: "Window", action: nil, keyEquivalent: "").submenu = file
        file.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize), keyEquivalent: "m")
        file.addItem(withTitle: "Close", action: #selector(NSWindow.performClose), keyEquivalent: "w")
        return bar
    }
}
