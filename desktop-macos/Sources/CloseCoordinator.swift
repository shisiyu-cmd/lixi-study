import AppKit
import Foundation

/// Non-destructive asynchronous close negotiation between AppKit NSWindow/NSApplication
/// and the React desktop workbench (lixi-desktop-v1 protocol).
final class CloseCoordinator {
    private weak var window: NSWindow?
    private let sendCloseRequest: (String) -> Void
    private let finalizeCleanClose: () -> Void
    private let onApprovedTerminate: (() -> Void)?

    private var watchdog: Timer?
    private var negotiating = false
    private var allowImmediate = false
    private var pendingAppTerminate = false
    private var activeRequestId: String?

    init(
        window: NSWindow,
        sendCloseRequest: @escaping (String) -> Void,
        finalizeCleanClose: @escaping () -> Void,
        onApprovedTerminate: (() -> Void)? = nil
    ) {
        self.window = window
        self.sendCloseRequest = sendCloseRequest
        self.finalizeCleanClose = finalizeCleanClose
        self.onApprovedTerminate = onApprovedTerminate
    }

    func forceAllowAndClose() {
        negotiating = false
        stopWatchdog()
        allowImmediate = true
        finalizeCleanClose()
        if pendingAppTerminate {
            pendingAppTerminate = false
            onApprovedTerminate?()
            NSApp.reply(toApplicationShouldTerminate: true)
        } else {
            window?.close()
        }
    }

    /// Returns true if closing/quitting can proceed immediately; false if deferred to React negotiation.
    func shouldAllowClose(webReady: Bool, failed: Bool, forAppTerminate: Bool) -> Bool {
        if allowImmediate {
            return true
        }
        if !webReady || failed {
            allowImmediate = true
            finalizeCleanClose()
            return true
        }

        if forAppTerminate {
            pendingAppTerminate = true
        }

        if negotiating {
            window?.makeKeyAndOrderFront(nil)
            return false
        }

        negotiating = true
        let reqId = UUID().uuidString.replacingOccurrences(of: "-", with: "")
        activeRequestId = reqId
        startWatchdog()
        sendCloseRequest(reqId)
        return false
    }

    func handleCloseResult(requestId: String, action: String) {
        guard negotiating else { return }
        if let expected = activeRequestId, !requestId.isEmpty, expected != requestId {
            return
        }

        stopWatchdog()
        if action == "allow" {
            negotiating = false
            allowImmediate = true
            finalizeCleanClose()
            DispatchQueue.main.async { [weak self] in
                guard let self = self else { return }
                if self.pendingAppTerminate {
                    self.pendingAppTerminate = false
                    self.onApprovedTerminate?()
                    NSApp.reply(toApplicationShouldTerminate: true)
                } else {
                    self.window?.close()
                }
            }
            return
        }

        if action == "wait" {
            // Frontend confirmed it opened an interactive confirmation dialog or is saving.
            return
        }

        // Cancelled by user or failed save — keep app open and interactive.
        negotiating = false
        activeRequestId = nil
        if pendingAppTerminate {
            pendingAppTerminate = false
            NSApp.reply(toApplicationShouldTerminate: false)
        }
    }

    private func startWatchdog() {
        stopWatchdog()
        watchdog = Timer.scheduledTimer(withTimeInterval: 5.0, repeats: false) { [weak self] _ in
            self?.onWatchdogTimeout()
        }
    }

    private func stopWatchdog() {
        watchdog?.invalidate()
        watchdog = nil
    }

    private func onWatchdogTimeout() {
        stopWatchdog()
        guard negotiating else { return }

        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "理析学情 · 退出保护"
        alert.informativeText =
            "工作台暂未响应退出前保存检查（可能仍在处理大文件或页面繁忙）。\n\n" +
            "• 点击「继续等待」再等待 5 秒\n" +
            "• 点击「立即退出」强制关闭（上次已落盘的恢复点将保留）\n" +
            "• 点击「返回工作台」取消退出"
        alert.addButton(withTitle: "继续等待")
        alert.addButton(withTitle: "返回工作台")
        alert.addButton(withTitle: "立即退出")

        let resp = alert.runModal()
        if resp == .alertFirstButtonReturn {
            startWatchdog()
        } else if resp == .alertThirdButtonReturn {
            negotiating = false
            allowImmediate = true
            // Do not clear uncleanShutdown on forced exit so crash recovery runs next launch.
            if pendingAppTerminate {
                pendingAppTerminate = false
                onApprovedTerminate?()
                NSApp.reply(toApplicationShouldTerminate: true)
            } else {
                window?.close()
            }
        } else {
            negotiating = false
            activeRequestId = nil
            if pendingAppTerminate {
                pendingAppTerminate = false
                NSApp.reply(toApplicationShouldTerminate: false)
            }
        }
    }

    deinit {
        stopWatchdog()
    }
}
