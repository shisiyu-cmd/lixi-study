import AppKit
import Foundation
import WebKit

final class StudyWindowController: NSWindowController,
    NSWindowDelegate,
    WKNavigationDelegate,
    WKUIDelegate,
    WKScriptMessageHandler,
    WKDownloadDelegate {

    private static let protocolName = "lixi-desktop-v1"
    private static let bridgeHandlerName = "lixiDesktop"

    private let service: LocalService
    private let settings: WindowSettings
    private let previousUncleanShutdown: Bool
    private var closeCoordinator: CloseCoordinator!
    private let webView: WKWebView
    private let splashView: NSView
    private let statusLabel: NSTextField
    private let retryButton: NSButton

    private var presentationController: PresentationWindowController?
    private var activeOrigin: String = ""
    private var webReady = false
    private var closing = false
    private var failed = false
    private var restartRequested = false

    private var registeredFiles: [String: URL] = [:]
    private var activeDownloads: [ObjectIdentifier: (downloadId: String, fileName: String, destination: URL?)] = [:]

    var onRequestRestart: (() -> Void)?

    init(service: LocalService) {
        self.service = service
        self.settings = WindowSettings.load(home: service.home)
        self.previousUncleanShutdown = settings.uncleanShutdown
        self.settings.uncleanShutdown = true
        self.settings.save(home: service.home)

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false

        // Expose exact window.chrome.webview bridge over WKScriptMessageHandler so frontend/src/desktop/bridge.ts works identically.
        let bridgeSource = """
        (function() {
          if (window.chrome && window.chrome.webview) return;
          var listeners = [];
          window.__lixiDesktopReceive = function(payload) {
            var ev = { data: payload };
            for (var i = 0; i < listeners.length; i++) {
              try { listeners[i](ev); } catch (e) {}
            }
          };
          window.chrome = window.chrome || {};
          window.chrome.webview = {
            postMessage: function(msg) {
              try {
                window.webkit.messageHandlers.\(StudyWindowController.bridgeHandlerName).postMessage(msg);
              } catch (e) {}
            },
            addEventListener: function(type, fn) {
              if (type === 'message' && typeof fn === 'function' && listeners.indexOf(fn) === -1) {
                listeners.push(fn);
              }
            },
            removeEventListener: function(type, fn) {
              if (type !== 'message') return;
              var idx = listeners.indexOf(fn);
              if (idx >= 0) listeners.splice(idx, 1);
            }
          };
        })();
        """
        let userScript = WKUserScript(source: bridgeSource, injectionTime: .atDocumentStart, forMainFrameOnly: true)
        config.userContentController.addUserScript(userScript)

        self.webView = WKWebView(frame: .zero, configuration: config)
        self.webView.allowsBackForwardNavigationGestures = false

        let win = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1280, height: 840),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        win.title = "理析学情"
        win.minSize = NSSize(width: 760, height: 560)
        win.backgroundColor = NSColor(srgbRed: 244 / 255, green: 247 / 255, blue: 250 / 255, alpha: 1)
        win.titlebarAppearsTransparent = true

        // Build airy cool-slate splash screen matching the React workspace.
        let container = NSView(frame: win.contentView?.bounds ?? .zero)
        container.autoresizingMask = [.width, .height]

        self.webView.frame = container.bounds
        self.webView.autoresizingMask = [.width, .height]
        container.addSubview(self.webView)

        let splash = NSView(frame: container.bounds)
        splash.autoresizingMask = [.width, .height]
        splash.wantsLayer = true
        splash.layer?.backgroundColor = NSColor(srgbRed: 244 / 255, green: 247 / 255, blue: 250 / 255, alpha: 1).cgColor

        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.spacing = 14
        stack.translatesAutoresizingMaskIntoConstraints = false

        let iconView = NSImageView()
        iconView.image = NSApp.applicationIconImage
        iconView.imageScaling = .scaleProportionallyUpOrDown
        iconView.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            iconView.widthAnchor.constraint(equalToConstant: 72),
            iconView.heightAnchor.constraint(equalToConstant: 72)
        ])

        let titleField = NSTextField(labelWithString: "理析学情")
        titleField.font = NSFont.systemFont(ofSize: 22, weight: .bold)
        titleField.textColor = NSColor(srgbRed: 15 / 255, green: 23 / 255, blue: 42 / 255, alpha: 1)

        let statusField = NSTextField(labelWithString: "正在启动本机服务并加载题库…")
        statusField.font = NSFont.systemFont(ofSize: 13, weight: .regular)
        statusField.textColor = NSColor(srgbRed: 15 / 255, green: 118 / 255, blue: 110 / 255, alpha: 1)
        statusField.alignment = .center
        statusField.maximumNumberOfLines = 4
        statusField.preferredMaxLayoutWidth = 440

        let retryBtn = NSButton(title: "重新启动", target: nil, action: nil)
        retryBtn.bezelStyle = .rounded
        retryBtn.isHidden = true
        retryBtn.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            retryBtn.widthAnchor.constraint(equalToConstant: 128),
            retryBtn.heightAnchor.constraint(equalToConstant: 34)
        ])

        stack.addArrangedSubview(iconView)
        stack.addArrangedSubview(titleField)
        stack.addArrangedSubview(statusField)
        stack.addArrangedSubview(retryBtn)

        splash.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: splash.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: splash.centerYAnchor)
        ])

        container.addSubview(splash)
        win.contentView = container

        self.splashView = splash
        self.statusLabel = statusField
        self.retryButton = retryBtn

        super.init(window: win)

        config.userContentController.add(self, name: StudyWindowController.bridgeHandlerName)
        self.webView.navigationDelegate = self
        self.webView.uiDelegate = self
        win.delegate = self

        self.retryButton.target = self
        self.retryButton.action = #selector(onRetryClicked)

        self.settings.apply(to: win)
        self.closeCoordinator = CloseCoordinator(
            window: win,
            sendCloseRequest: { [weak self] reqId in
                self?.postMessage(["type": "close.request", "requestId": reqId])
            },
            finalizeCleanClose: { [weak self] in
                self?.finalizeCleanClose()
            },
            onApprovedTerminate: { [weak self] in
                self?.cleanupBeforeExit()
            }
        )

        service.onStageChanged = { [weak self] stage in
            guard let self = self, !self.closing, !self.failed, !self.splashView.isHidden else { return }
            self.statusLabel.stringValue = stage
        }
        service.onStopped = { [weak self] in
            self?.fail("本机服务已停止，请点击重新启动。")
        }
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func startServiceAndLoad() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 8.0) { [weak self] in
            guard let self = self, !self.closing, !self.failed, !self.webReady else { return }
            self.statusLabel.stringValue = "正在准备本机运行环境，首次启动可能需要一些时间…"
        }

        service.start { [weak self] result in
            guard let self = self, !self.closing else { return }
            switch result {
            case .failure(let err):
                self.fail(err.localizedDescription)
            case .success(let origin):
                self.activeOrigin = origin
                self.statusLabel.stringValue = "正在打开工作台…"
                self.injectSessionCookieAndNavigate(origin: origin)
            }
        }
    }

    private func injectSessionCookieAndNavigate(origin: String) {
        let props: [HTTPCookiePropertyKey: Any] = [
            .name: "lixi_desktop_session",
            .value: service.sessionToken,
            .domain: "127.0.0.1",
            .path: "/",
            .version: 0,
            HTTPCookiePropertyKey("HttpOnly"): "TRUE",
            .sameSitePolicy: HTTPCookieStringPolicy.sameSiteStrict
        ]
        guard let cookie = HTTPCookie(properties: props),
              let targetURL = URL(string: origin + "/") else {
            fail("本机服务地址初始化失败，请重新启动。")
            return
        }
        webView.configuration.websiteDataStore.httpCookieStore.setCookie(cookie) { [weak self] in
            DispatchQueue.main.async {
                guard let self = self, !self.closing else { return }
                var req = URLRequest(url: targetURL)
                req.setValue(self.service.sessionToken, forHTTPHeaderField: "X-Lixi-Session")
                self.webView.load(req)
            }
        }
    }

    @objc private func onRetryClicked() {
        restartRequested = true
        closeCoordinator.forceAllowAndClose()
    }

    private func fail(_ message: String) {
        if closing || failed { return }
        failed = true
        webReady = false
        closePresentationWindow()
        statusLabel.stringValue = message
        splashView.isHidden = false
        retryButton.isHidden = false
    }

    private func finalizeCleanClose() {
        if let win = window {
            settings.capture(from: win)
        }
        settings.uncleanShutdown = false
        settings.save(home: service.home)
    }

    func handleApplicationShouldTerminate() -> NSApplication.TerminateReply {
        if closeCoordinator.shouldAllowClose(webReady: webReady, failed: failed, forAppTerminate: true) {
            cleanupBeforeExit()
            return .terminateNow
        }
        return .terminateLater
    }

    private func cleanupBeforeExit() {
        if closing { return }
        closing = true
        closePresentationWindow()
        webView.configuration.userContentController.removeScriptMessageHandler(forName: StudyWindowController.bridgeHandlerName)
        service.stop()
    }

    // MARK: - NSWindowDelegate

    func windowDidResize(_ notification: Notification) {
        if !closing, let win = window {
            settings.capture(from: win)
        }
    }

    func windowDidMove(_ notification: Notification) {
        if !closing, let win = window {
            settings.capture(from: win)
        }
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        return closeCoordinator.shouldAllowClose(webReady: webReady, failed: failed, forAppTerminate: false)
    }

    func windowWillClose(_ notification: Notification) {
        let shouldRestart = restartRequested
        cleanupBeforeExit()
        if shouldRestart {
            onRequestRestart?()
        } else {
            NSApp.terminate(nil)
        }
    }

    // MARK: - Bridge Messaging

    private func postMessage(_ payload: [String: Any]) {
        if closing || failed { return }
        var full = payload
        full["protocol"] = StudyWindowController.protocolName
        guard let data = try? JSONSerialization.data(withJSONObject: full),
              let jsonStr = String(data: data, encoding: .utf8) else { return }
        let js = "window.__lixiDesktopReceive && window.__lixiDesktopReceive(\(jsonStr));"
        DispatchQueue.main.async { [weak self] in
            self?.webView.evaluateJavaScript(js, completionHandler: nil)
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard !closing, !activeOrigin.isEmpty else { return }
        let originHost = URL(string: activeOrigin)?.host ?? "127.0.0.1"
        let originPort = URL(string: activeOrigin)?.port ?? 0
        if message.frameInfo.securityOrigin.host != originHost || message.frameInfo.securityOrigin.port != originPort {
            return
        }
        guard let body = message.body as? [String: Any],
              (body["protocol"] as? String) == StudyWindowController.protocolName,
              let type = body["type"] as? String else { return }

        switch type {
        case "shell.ready":
            webReady = true
            postMessage([
                "type": "shell.ready",
                "version": 1,
                "uncleanShutdown": previousUncleanShutdown,
                "screenCount": NSScreen.screens.count,
                "capabilities": [
                    "nativeMenu": false,
                    "closeNegotiation": true,
                    "downloadEvents": true,
                    "registeredFileOpen": true,
                    "presentationWindow": true,
                    "windowMemory": true
                ]
            ])

        case "editor.state":
            let auth = (body["authenticated"] as? Bool) ?? false
            if !auth {
                registeredFiles.removeAll()
                closePresentationWindow()
            }
            if let suffix = (body["title"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !suffix.isEmpty {
                let clipped = suffix.count > 72 ? String(suffix.prefix(72)) : suffix
                window?.title = "理析学情 · \(clipped)"
            } else {
                window?.title = "理析学情"
            }

        case "close.result":
            let reqId = (body["requestId"] as? String) ?? ""
            let act = (body["action"] as? String) ?? "cancel"
            closeCoordinator.handleCloseResult(requestId: reqId, action: act)

        case "file.open":
            handleRegisteredFileAction(downloadId: (body["downloadId"] as? String) ?? "", reveal: false)

        case "file.reveal":
            handleRegisteredFileAction(downloadId: (body["downloadId"] as? String) ?? "", reveal: true)

        case "presentation.sync":
            if let slide = body["slide"] as? [String: Any] {
                showOrUpdatePresentation(slide: slide)
            }

        case "presentation.close":
            closePresentationWindow()

        case "service.restart":
            restartRequested = true
            window?.performClose(nil)

        default:
            break
        }
    }

    private func showOrUpdatePresentation(slide: [String: Any]) {
        if presentationController == nil {
            let ctrl = PresentationWindowController { [weak self] in
                guard let self = self else { return }
                self.presentationController = nil
                if !self.closing {
                    self.postMessage([
                        "type": "presentation.state",
                        "open": false
                    ])
                }
            }
            presentationController = ctrl
            ctrl.showWindow(nil)
            postMessage([
                "type": "presentation.state",
                "open": true,
                "screenCount": NSScreen.screens.count
            ])
        }
        presentationController?.renderSlide(slide)
    }

    private func closePresentationWindow() {
        let ctrl = presentationController
        presentationController = nil
        if let ctrl = ctrl {
            ctrl.clearContent("讲解已结束")
            ctrl.close()
        }
    }

    private func handleRegisteredFileAction(downloadId: String, reveal: Bool) {
        guard !downloadId.isEmpty, let url = registeredFiles[downloadId] else { return }
        if !FileManager.default.fileExists(atPath: url.path) {
            postMessage([
                "type": "download.state",
                "downloadId": downloadId,
                "state": "missing",
                "fileName": url.lastPathComponent
            ])
            return
        }
        if reveal {
            NSWorkspace.shared.activateFileViewerSelecting([url])
        } else {
            NSWorkspace.shared.open(url)
        }
    }

    // MARK: - WKNavigationDelegate

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }
        guard let url = navigationAction.request.url else {
            decisionHandler(.cancel)
            return
        }
        let s = url.absoluteString
        if s.hasPrefix(activeOrigin + "/") || s == activeOrigin || s == "about:blank" || s.hasPrefix("blob:" + activeOrigin + "/") {
            decisionHandler(.allow)
            return
        }
        // Open external HTTPS links in the user's default browser when user-clicked.
        if navigationAction.navigationType == .linkActivated,
           url.scheme?.lowercased() == "https",
           let host = url.host?.lowercased(),
           host != "localhost" && host != "127.0.0.1" {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
    ) {
        if !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        attachDownloadDelegate(download)
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        attachDownloadDelegate(download)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if closing || failed { return }
        webReady = true
        splashView.isHidden = true
        window?.makeFirstResponder(webView)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        fail("页面加载失败，请重新启动。\n\(error.localizedDescription)")
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        fail("无法连接本机工作台，请重新启动。\n\(error.localizedDescription)")
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        fail("显示进程已关闭，请点击重新启动。")
    }

    // MARK: - WKDownloadDelegate

    private func attachDownloadDelegate(_ download: WKDownload) {
        let dlId = UUID().uuidString.replacingOccurrences(of: "-", with: "")
        activeDownloads[ObjectIdentifier(download)] = (downloadId: dlId, fileName: "理析学情导出文件", destination: nil)
        download.delegate = self
    }

    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping (URL?) -> Void
    ) {
        let key = ObjectIdentifier(download)
        let dlId = activeDownloads[key]?.downloadId ?? UUID().uuidString.replacingOccurrences(of: "-", with: "")
        let name = suggestedFilename.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? "理析学情导出文件" : suggestedFilename

        DispatchQueue.main.async { [weak self] in
            guard let self = self, !self.closing else {
                completionHandler(nil)
                return
            }
            let panel = NSSavePanel()
            panel.title = "保存导出文件"
            panel.nameFieldStringValue = name
            panel.canCreateDirectories = true

            let handleChoice: (NSApplication.ModalResponse) -> Void = { resp in
                if resp == .OK, let dest = panel.url {
                    // WKDownload fails if destination file already exists; remove user-confirmed overwrite target first.
                    if FileManager.default.fileExists(atPath: dest.path) {
                        try? FileManager.default.removeItem(at: dest)
                    }
                    let savedName = dest.lastPathComponent
                    self.activeDownloads[key] = (downloadId: dlId, fileName: savedName, destination: dest)
                    self.postMessage([
                        "type": "download.state",
                        "downloadId": dlId,
                        "state": "started",
                        "fileName": savedName
                    ])
                    completionHandler(dest)
                } else {
                    self.activeDownloads.removeValue(forKey: key)
                    self.postMessage([
                        "type": "download.state",
                        "downloadId": dlId,
                        "state": "cancelled",
                        "fileName": name
                    ])
                    completionHandler(nil)
                }
            }

            if let win = self.window {
                panel.beginSheetModal(for: win, completionHandler: handleChoice)
            } else {
                handleChoice(panel.runModal())
            }
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        let key = ObjectIdentifier(download)
        guard let meta = activeDownloads.removeValue(forKey: key), let dest = meta.destination else { return }
        registeredFiles[meta.downloadId] = dest
        postMessage([
            "type": "download.state",
            "downloadId": meta.downloadId,
            "state": "completed",
            "fileName": meta.fileName
        ])
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        let key = ObjectIdentifier(download)
        guard let meta = activeDownloads.removeValue(forKey: key) else { return }
        postMessage([
            "type": "download.state",
            "downloadId": meta.downloadId,
            "state": "interrupted",
            "fileName": meta.fileName,
            "reason": error.localizedDescription
        ])
    }

    // MARK: - WKUIDelegate

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url,
           url.scheme?.lowercased() == "https",
           let host = url.host?.lowercased(),
           host != "localhost" && host != "127.0.0.1" {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        if let win = window {
            panel.beginSheetModal(for: win) { resp in
                completionHandler(resp == .OK ? panel.urls : nil)
            }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping () -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = "理析学情"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.runModal()
        completionHandler()
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (Bool) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = "理析学情"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        completionHandler(alert.runModal() == .alertFirstButtonReturn)
    }
}
