import AppKit
import Foundation
import WebKit

/// Dedicated read-only student presentation window for dual-screen tutoring on macOS.
/// Renders ONLY scrubbed student-facing stem, choices, SVG diagram, and teacher-revealed hints.
/// Automatically clears and closes if an external display disconnects.
final class PresentationWindowController: NSWindowController, NSWindowDelegate, WKNavigationDelegate {
    private let webView: WKWebView
    private let onClosed: () -> Void
    private var onSecondaryScreen = false
    private var screenObserver: NSObjectProtocol?
    private var closedNotified = false

    init(onClosed: @escaping () -> Void) {
        self.onClosed = onClosed

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        self.webView = WKWebView(frame: .zero, configuration: config)

        let win = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1120, height: 720),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        win.title = "理析学情 · 学生讲解屏（只读）"
        win.minSize = NSSize(width: 640, height: 480)
        win.backgroundColor = NSColor(srgbRed: 244 / 255, green: 247 / 255, blue: 250 / 255, alpha: 1)
        win.titlebarAppearsTransparent = true
        win.contentView = webView

        super.init(window: win)
        win.delegate = self
        webView.navigationDelegate = self
        positionOnBestScreen()
        clearContent("等待教师选择待讲解题目…")

        screenObserver = NotificationCenter.default.addObserver(
            forName: NSApplication.didChangeScreenParametersNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            guard let self = self else { return }
            if self.onSecondaryScreen && NSScreen.screens.count <= 1 {
                self.clearContent("外接屏幕已断开，已自动暂停投屏以保护教学隐私。")
                self.window?.close()
            }
        }
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func positionOnBestScreen() {
        guard let win = window else { return }
        let screens = NSScreen.screens
        if screens.count > 1, let secondary = screens.first(where: { $0 != NSScreen.main }) ?? screens.last {
            onSecondaryScreen = true
            win.setFrame(secondary.visibleFrame, display: true)
        } else {
            onSecondaryScreen = false
            win.center()
        }
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        let urlStr = navigationAction.request.url?.absoluteString.lowercased() ?? ""
        if urlStr.isEmpty || urlStr.hasPrefix("about:blank") || urlStr.hasPrefix("data:") {
            decisionHandler(.allow)
        } else {
            decisionHandler(.cancel)
        }
    }

    func renderSlide(_ payload: [String: Any]) {
        if (payload["cleared"] as? Bool) == true {
            clearContent("讲解屏幕已临时清屏")
            return
        }

        let title = escapeHtml(stringVal(payload["title"]))
        let subtitle = escapeHtml(stringVal(payload["subtitle"]))
        let qLabel = escapeHtml(stringVal(payload["questionLabel"]))
        let stem = escapeHtml(stringVal(payload["stem"])).replacingOccurrences(of: "\n", with: "<br/>")
        let caption = escapeHtml(stringVal(payload["figureCaption"]))
        let rawSvg = stringVal(payload["figureSvg"])

        var safeSvg = ""
        let lowerSvg = rawSvg.lowercased()
        if rawSvg.trimmingCharacters(in: .whitespacesAndNewlines).lowercased().hasPrefix("<svg")
            && !lowerSvg.contains("<script")
            && !lowerSvg.contains("onload=")
            && !lowerSvg.contains("onerror=")
            && !lowerSvg.contains("javascript:") {
            safeSvg = rawSvg
        }

        var choicesHtml = ""
        if let choices = payload["choices"] as? [Any], !choices.isEmpty {
            let letters = ["A", "B", "C", "D", "E", "F"]
            choicesHtml = "<div class='choices'>"
            for (idx, item) in choices.enumerated() {
                let prefix = idx < letters.count ? "\(letters[idx]). " : ""
                choicesHtml += "<div class='choice'><span class='opt'>\(prefix)</span><span>\(escapeHtml(stringVal(item)))</span></div>"
            }
            choicesHtml += "</div>"
        }

        var subHtml = ""
        if let subs = payload["subQuestions"] as? [[String: Any]], !subs.isEmpty {
            subHtml = "<div class='subs'>"
            for sub in subs {
                let sl = escapeHtml(stringVal(sub["label"]))
                let sp = escapeHtml(stringVal(sub["prompt"]))
                subHtml += "<div class='sub'><strong>\(sl)</strong> \(sp)</div>"
            }
            subHtml += "</div>"
        }

        var hintsHtml = ""
        if let hints = payload["revealedHints"] as? [Any], !hints.isEmpty {
            hintsHtml = "<div class='hints'><div class='hint-title'>思路引导</div>"
            for (idx, item) in hints.enumerated() {
                hintsHtml += "<div class='hint-item'>\(idx + 1). \(escapeHtml(stringVal(item)))</div>"
            }
            hintsHtml += "</div>"
        }

        var figBlock = ""
        if !safeSvg.isEmpty {
            figBlock = "<div class='fig'>\(safeSvg)"
            if !caption.isEmpty {
                figBlock += "<div class='cap'>\(caption)</div>"
            }
            figBlock += "</div>"
        }

        let html = """
        <!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>
        body{margin:0;background:#f4f7fa;color:#0f172a;font-family:'PingFang SC',-apple-system,system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center;padding:32px;box-sizing:border-box;}
        .sheet{background:#fff;border:1px solid #d9e2ec;border-radius:20px;box-shadow:0 20px 50px -20px rgba(15,23,42,.16);max-width:1100px;width:100%;padding:40px 48px;box-sizing:border-box;}
        .meta{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:16px;margin-bottom:28px;color:#475569;font-size:15px;}
        .badge{background:#f0fdfa;color:#0f766e;border:1px solid #99f6e4;border-radius:999px;padding:4px 14px;font-weight:700;font-size:14px;}
        .stem{font-size:24px;line-height:1.75;color:#0f172a;margin-bottom:24px;}
        .fig{display:flex;flex-direction:column;align-items:center;margin:20px 0 24px;}.fig svg{max-width:560px;max-height:320px;height:auto;}.cap{font-size:14px;color:#64748b;margin-top:8px;}
        .choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin-top:20px;}
        .choice{background:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;padding:14px 18px;font-size:20px;line-height:1.5;}
        .opt{color:#0f766e;font-weight:700;margin-right:6px;}
        .subs{margin-top:18px;display:grid;gap:12px;}.sub{font-size:21px;line-height:1.65;background:#f8fafc;border-left:4px solid #0f766e;padding:12px 16px;border-radius:0 12px 12px 0;}
        .hints{margin-top:26px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:14px;padding:18px 22px;}
        .hint-title{font-size:15px;font-weight:700;color:#0f766e;margin-bottom:8px;}.hint-item{font-size:19px;line-height:1.6;color:#134e4a;margin-top:6px;}
        </style></head><body><div class='sheet'>
        <div class='meta'><div><strong>\(title)</strong> · \(subtitle)</div><span class='badge'>\(qLabel)</span></div>
        <div class='stem'>\(stem)</div>
        \(figBlock)\(choicesHtml)\(subHtml)\(hintsHtml)
        </div></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    func clearContent(_ message: String) {
        let safe = escapeHtml(message)
        let html = """
        <!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>
        body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#0f2e30;color:#ccfbf1;font-family:'PingFang SC',-apple-system,sans-serif;font-size:22px;}
        </style></head><body><div>\(safe)</div></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    func windowWillClose(_ notification: Notification) {
        if let obs = screenObserver {
            NotificationCenter.default.removeObserver(obs)
            screenObserver = nil
        }
        if !closedNotified {
            closedNotified = true
            onClosed()
        }
    }

    private func stringVal(_ raw: Any?) -> String {
        guard let raw = raw else { return "" }
        if let s = raw as? String { return s }
        return "\(raw)"
    }

    private func escapeHtml(_ text: String) -> String {
        return text
            .replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
            .replacingOccurrences(of: "\"", with: "&quot;")
            .replacingOccurrences(of: "'", with: "&#39;")
    }
}
