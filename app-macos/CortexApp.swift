import Cocoa
import WebKit

private let inkColor = NSColor(calibratedRed: 0.843, green: 0.843, blue: 0.878, alpha: 1.0)
private let dimColor = NSColor(calibratedRed: 0.42, green: 0.42, blue: 0.50, alpha: 1.0)
private let violetColor = NSColor(calibratedRed: 0.655, green: 0.545, blue: 0.980, alpha: 1.0)
private let panelColor = NSColor(calibratedRed: 0.059, green: 0.051, blue: 0.090, alpha: 1.0)
private let lineColor = NSColor(calibratedRed: 0.141, green: 0.141, blue: 0.196, alpha: 1.0)

private func mono(_ size: CGFloat, weight: NSFont.Weight = .regular) -> NSFont {
    NSFont.monospacedSystemFont(ofSize: size, weight: weight)
}

private let numberFormatter: NumberFormatter = {
    let formatter = NumberFormatter()
    formatter.numberStyle = .decimal
    return formatter
}()

private func grouped(_ value: Int) -> String {
    numberFormatter.string(from: NSNumber(value: value)) ?? "\(value)"
}

final class MenuController: NSViewController {
    weak var delegate: AppDelegate?
    private var statusLabel: NSTextField!

    override func loadView() {
        let width: CGFloat = 320
        let height: CGFloat = 269
        let root = NSView(frame: NSRect(x: 0, y: 0, width: width, height: height))
        root.wantsLayer = true
        root.layer?.backgroundColor = panelColor.cgColor
        root.layer?.borderColor = lineColor.cgColor
        root.layer?.borderWidth = 1
        root.layer?.cornerRadius = 0

        let title = NSTextField(labelWithString: "CORTEX")
        title.frame = NSRect(x: 14, y: height - 32, width: 180, height: 16)
        title.font = mono(11, weight: .medium)
        title.textColor = inkColor
        root.addSubview(title)

        statusLabel = NSTextField(labelWithString: "snapshot · read-only")
        statusLabel.frame = NSRect(x: 14, y: height - 52, width: width - 28, height: 16)
        statusLabel.font = mono(9.5)
        statusLabel.textColor = dimColor
        statusLabel.lineBreakMode = .byTruncatingTail
        root.addSubview(statusLabel)

        let actions: [(String, String)] = [
            ("open brain", "brain"),
            ("open constellation", "constellation"),
            ("start sleep cycle", "sleep"),
            ("prune preview", "prune"),
            ("sync sources", "sync"),
        ]
        var y = height - 88
        for (index, action) in actions.enumerated() {
            if index > 0 {
                let rule = NSBox(frame: NSRect(x: 12, y: y + 30, width: width - 24, height: 1))
                rule.boxType = .separator
                root.addSubview(rule)
            }
            let button = NSButton(title: action.0, target: self, action: #selector(actionPressed(_:)))
            button.identifier = NSUserInterfaceItemIdentifier(action.1)
            button.frame = NSRect(x: 14, y: y, width: width - 28, height: 28)
            button.isBordered = false
            button.alignment = .left
            button.font = mono(12)
            button.contentTintColor = inkColor
            button.focusRingType = .none
            button.wantsLayer = true
            root.addSubview(button)
            y -= 31
        }

        let footer = NSTextField(labelWithString: "sandbox prune · live snapshot untouched")
        footer.frame = NSRect(x: 14, y: 10, width: width - 28, height: 14)
        footer.font = mono(9)
        footer.textColor = dimColor
        root.addSubview(footer)
        self.view = root
        self.preferredContentSize = NSSize(width: width, height: height)
    }

    @objc private func actionPressed(_ sender: NSButton) {
        guard let key = sender.identifier?.rawValue else { return }
        delegate?.performMenuAction(key)
        delegate?.closePopover()
    }

    func refreshSummary() {
        guard let url = URL(string: "http://127.0.0.1:\(AppDelegate.port)/api/summary") else { return }
        URLSession.shared.dataTask(with: url) { [weak self] data, _, _ in
            guard let data = data,
                  let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
            let active = object["memories_active"] as? Int ?? 0
            let edges = object["edges"] as? Int ?? 0
            DispatchQueue.main.async {
                self?.statusLabel.stringValue = "\(grouped(active)) active · \(grouped(edges)) edges"
            }
        }.resume()
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate, WKScriptMessageHandler {
    static let port = ProcessInfo.processInfo.environment["CORTEX_APP_PORT"] ?? "8787"
    static var baseURL: URL { URL(string: "http://127.0.0.1:\(port)/")! }

    var window: NSWindow!
    var webView: WKWebView!
    var brainWindow: NSWindow?
    var brainWebView: WKWebView?
    var statusItem: NSStatusItem!
    var popover: NSPopover!
    var menuController: MenuController!
    var pendingAction: String?
    var retries = 0
    var brainRetries = 0
    var allowTermination = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        buildMainMenu()
        buildWindow()
        buildStatusItem()
        showBrainWindow()
        scheduleDebugSnapshots()
        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(systemWillPowerOff),
            name: NSWorkspace.willPowerOffNotification,
            object: nil
        )
        if ProcessInfo.processInfo.environment["CORTEX_UI_OPEN_BRAIN"] == "1" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { [weak self] in
                self?.showBrainWindow()
            }
        }
    }

    func showBrainWindow() {
        if brainWindow == nil {
            let frame = NSRect(x: 0, y: 0, width: 1392, height: 852)
            let brain = NSWindow(
                contentRect: frame,
                styleMask: [.titled, .closable, .miniaturizable, .resizable],
                backing: .buffered,
                defer: false
            )
            brain.title = "cortex brain"
            brain.titleVisibility = .hidden
            brain.titlebarAppearsTransparent = true
            brain.backgroundColor = NSColor(calibratedRed: 0.039, green: 0.039, blue: 0.059, alpha: 1.0)
            brain.minSize = NSSize(width: 900, height: 600)
            brain.isReleasedWhenClosed = false
            brain.center()
            brain.setFrameAutosaveName("CortexBrainWindow")

            let config = WKWebViewConfiguration()
            config.websiteDataStore = .default()
            config.userContentController.add(self, name: "cortex")
            let view = WKWebView(frame: brain.contentView?.bounds ?? frame, configuration: config)
            view.autoresizingMask = [.width, .height]
            view.underPageBackgroundColor = brain.backgroundColor
            view.allowsMagnification = false
            view.navigationDelegate = self
            brain.delegate = self
            brain.contentView?.addSubview(view)
            brainWindow = brain
            brainWebView = view
            loadBrain()
        } else if brainWebView?.url == nil {
            loadBrain()
        }
        brainWindow?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func scheduleDebugSnapshots() {
        let env = ProcessInfo.processInfo.environment
        guard env["CORTEX_UI_SNAPSHOT"] != nil || env["CORTEX_UI_SNAPSHOT_POPOVER"] != nil
            || env["CORTEX_UI_SNAPSHOT_BRAIN"] != nil else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.0) { [weak self] in
            guard let self else { return }
            if let path = env["CORTEX_UI_SNAPSHOT"] {
                self.webView.takeSnapshot(with: nil) { image, _ in
                    guard let image,
                          let tiff = image.tiffRepresentation,
                          let rep = NSBitmapImageRep(data: tiff),
                          let data = rep.representation(using: .png, properties: [:]) else { return }
                    try? data.write(to: URL(fileURLWithPath: path))
                }
            }
            if let path = env["CORTEX_UI_SNAPSHOT_BRAIN"] {
                self.showBrainWindow()
                DispatchQueue.main.asyncAfter(deadline: .now() + 3.0) {
                    self.brainWebView?.takeSnapshot(with: nil) { image, _ in
                        guard let image,
                              let tiff = image.tiffRepresentation,
                              let rep = NSBitmapImageRep(data: tiff),
                              let data = rep.representation(using: .png, properties: [:]) else { return }
                        try? data.write(to: URL(fileURLWithPath: path))
                    }
                }
            }
            if let path = env["CORTEX_UI_SNAPSHOT_POPOVER"] {
                self.showPopover()
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                    let view = self.menuController.view
                    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
                    view.cacheDisplay(in: view.bounds, to: rep)
                    if let data = rep.representation(using: .png, properties: [:]) {
                        try? data.write(to: URL(fileURLWithPath: path))
                    }
                    self.closePopover()
                }
            }
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showBrainWindow()
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    @objc private func systemWillPowerOff(_ notification: Notification) {
        allowTermination = true
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if allowTermination {
            return .terminateNow
        }
        hideAllWindows()
        return .terminateCancel
    }

    @objc private func hideCortex() {
        hideAllWindows()
    }

    private func hideAllWindows() {
        window?.orderOut(nil)
        brainWindow?.orderOut(nil)
    }

    private func buildMainMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        main.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Cortex", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        let brainItem = NSMenuItem(title: "Open Brain", action: #selector(openBrainMenu), keyEquivalent: "b")
        brainItem.keyEquivalentModifierMask = [.command, .shift]
        brainItem.target = self
        appMenu.addItem(brainItem)
        appMenu.addItem(NSMenuItem.separator())
        let hideItem = NSMenuItem(title: "Hide Cortex", action: #selector(hideCortex), keyEquivalent: "q")
        hideItem.target = self
        appMenu.addItem(hideItem)
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        main.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(NSMenuItem.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        NSApp.mainMenu = main
    }

    private func buildWindow() {
        let frame = NSRect(x: 0, y: 0, width: 1392, height: 852)
        window = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "cortex"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.backgroundColor = NSColor(calibratedRed: 0.039, green: 0.039, blue: 0.059, alpha: 1.0)
        window.minSize = NSSize(width: 960, height: 600)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("CortexMainWindow")

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.userContentController.add(self, name: "cortex")
        webView = WKWebView(frame: window.contentView?.bounds ?? frame, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.underPageBackgroundColor = window.backgroundColor
        webView.allowsMagnification = false
        window.contentView?.addSubview(webView)
    }

    private func loadApp() {
        retries += 1
        webView.load(URLRequest(url: AppDelegate.baseURL))
    }

    private func loadBrain() {
        brainRetries += 1
        brainWebView?.load(URLRequest(url: AppDelegate.baseURL.appendingPathComponent("brain")))
    }

    private func buildStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        guard let button = statusItem.button else { return }
        button.image = statusGlyph()
        button.imagePosition = .imageOnly
        button.toolTip = "cortex"
        button.target = self
        button.action = #selector(statusClicked(_:))
        button.sendAction(on: [.leftMouseUp, .rightMouseUp])

        menuController = MenuController()
        menuController.delegate = self
        popover = NSPopover()
        popover.behavior = .transient
        popover.animates = false
        popover.contentViewController = menuController
    }

    private func statusGlyph() -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let image = NSImage(size: size, flipped: false) { _ in
            let center = NSPoint(x: 9, y: 9)
            let radius: CGFloat = 6.0
            let lines = NSBezierPath()
            for index in 0..<6 {
                let angle = -CGFloat.pi / 2 + CGFloat(index) * CGFloat.pi / 3
                let point = NSPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius)
                lines.move(to: center)
                lines.line(to: point)
            }
            NSColor.black.setStroke()
            lines.lineWidth = 0.8
            lines.stroke()

            NSColor.black.setFill()
            for index in 0..<6 {
                let angle = -CGFloat.pi / 2 + CGFloat(index) * CGFloat.pi / 3
                let point = NSPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius)
                NSBezierPath(ovalIn: NSRect(x: point.x - 1.5, y: point.y - 1.5, width: 3, height: 3)).fill()
            }
            let outer = NSBezierPath(ovalIn: NSRect(x: 6.0, y: 6.0, width: 6, height: 6))
            outer.fill()
            if let context = NSGraphicsContext.current {
                context.compositingOperation = .clear
                NSBezierPath(ovalIn: NSRect(x: 7.6, y: 7.6, width: 2.8, height: 2.8)).fill()
                context.compositingOperation = .sourceOver
            }
            return true
        }
        image.isTemplate = true
        return image
    }

    @objc private func statusClicked(_ sender: Any?) {
        let event = NSApp.currentEvent
        if event?.type == .rightMouseUp || event?.modifierFlags.contains(.control) == true {
            showPopover()
        } else {
            showBrainWindow()
        }
    }

    private func showPopover() {
        guard let button = statusItem.button else { return }
        if popover.isShown {
            popover.performClose(nil)
            return
        }
        menuController.refreshSummary()
        popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
    }

    func closePopover() {
        if popover.isShown { popover.performClose(nil) }
    }

    func showWindow(path: String? = nil) {
        if window == nil { buildWindow() }
        if webView.url == nil { loadApp() }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        if let path, !path.isEmpty {
            pendingAction = path
            runPendingAction()
        }
    }

    @objc private func openBrainMenu() {
        showBrainWindow()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "cortex" else { return }
        let action = message.body as? String
        if action == "brain" {
            showBrainWindow()
        } else if action == "constellation" {
            showWindow(path: "constellation")
        }
    }

    func performMenuAction(_ action: String) {
        if action == "brain" {
            showBrainWindow()
            return
        }
        showWindow(path: action)
    }

    private func runPendingAction() {
        guard let action = pendingAction, webView.url != nil else { return }
        let js = "window.cortexMenuAction && window.cortexMenuAction('\(action)')"
        webView.evaluateJavaScript(js) { [weak self] _, _ in
            self?.pendingAction = nil
        }
    }

    private func showServerUnavailable() {
        let html = """
        <!doctype html><html><head><meta charset="utf-8"></head>
        <body style="margin:0;background:#0a0a0f;color:#d7d7e0;font-family:ui-monospace,Menlo,monospace">
        <div style="padding:56px">
          <p style="letter-spacing:.22em;color:#a78bfa;font-size:11px">CORTEX</p>
          <p style="font-size:14px">the local server is not answering on 127.0.0.1:\(AppDelegate.port)</p>
          <p style="color:#6a6a80;font-size:11px;line-height:1.7">the launch agent com.jacoby.cortex.app starts it.<br>
          check ~/Library/Logs/cortex/app.log, then reopen this window.</p>
        </div></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    // MARK: - WKNavigationDelegate

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if webView === brainWebView {
            brainRetries = 0
            return
        }
        retries = 0
        runPendingAction()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        if webView === brainWebView {
            retryBrain()
            return
        }
        retryOrExplain()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if webView === brainWebView {
            retryBrain()
            return
        }
        retryOrExplain()
    }

    private func retryBrain() {
        guard brainRetries < 30 else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
            self?.loadBrain()
        }
    }

    private func retryOrExplain() {
        if retries < 30 {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
                self?.loadApp()
            }
        } else {
            showServerUnavailable()
        }
    }

    // MARK: - NSWindowDelegate

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        sender.orderOut(nil)
        return false
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.run()
