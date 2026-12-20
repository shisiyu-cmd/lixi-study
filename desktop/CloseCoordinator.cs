using System;
using System.Windows.Forms;

/// <summary>
/// Non-destructive asynchronous close negotiation between the WinForms window and React workbench.
/// Prevents silent data loss on X / Alt+F4 / File->Exit while keeping LocalService alive during confirmation.
/// </summary>
internal sealed class CloseCoordinator : IDisposable
{
    private readonly Form owner;
    private readonly Action<string> sendCloseRequest;
    private readonly Action allowFinalizeClose;
    private readonly Timer watchdog;
    private bool negotiating;
    private bool allowImmediate;
    private string activeRequestId;

    public CloseCoordinator(Form owner, Action<string> sendCloseRequest, Action allowFinalizeClose)
    {
        this.owner = owner;
        this.sendCloseRequest = sendCloseRequest;
        this.allowFinalizeClose = allowFinalizeClose;
        watchdog = new Timer { Interval = 5000 };
        watchdog.Tick += OnWatchdogTimeout;
    }

    public bool IsAllowed { get { return allowImmediate; } }

    public void ForceAllowAndClose()
    {
        negotiating = false;
        watchdog.Stop();
        allowImmediate = true;
        allowFinalizeClose();
        if (!owner.IsDisposed) owner.Close();
    }

    /// <summary>
    /// Returns true if OnFormClosing should cancel closing for now while negotiation runs.
    /// </summary>
    public bool InterceptClose(FormClosingEventArgs args, bool webReady, bool crashed)
    {
        if (allowImmediate) return false;

        // Never stall OS shutdown or explicit Task Manager termination.
        if (args.CloseReason == CloseReason.WindowsShutDown ||
            args.CloseReason == CloseReason.TaskManagerClosing)
        {
            return false;
        }

        if (!webReady || crashed)
        {
            allowImmediate = true;
            allowFinalizeClose();
            return false;
        }

        args.Cancel = true;

        if (negotiating)
        {
            owner.Activate();
            return true;
        }

        negotiating = true;
        activeRequestId = Guid.NewGuid().ToString("N");
        watchdog.Stop();
        watchdog.Start();
        sendCloseRequest(activeRequestId);
        return true;
    }

    public void HandleCloseResult(string requestId, string action)
    {
        if (!negotiating) return;
        if (!String.IsNullOrEmpty(activeRequestId) && !String.Equals(requestId, activeRequestId, StringComparison.Ordinal))
            return;

        watchdog.Stop();
        if (String.Equals(action, "allow", StringComparison.Ordinal))
        {
            negotiating = false;
            allowImmediate = true;
            allowFinalizeClose();
            owner.BeginInvoke((Action)delegate
            {
                if (!owner.IsDisposed) owner.Close();
            });
            return;
        }

        if (String.Equals(action, "wait", StringComparison.Ordinal))
        {
            // Frontend confirmed it opened an interactive confirmation modal or is saving.
            // Stop the unresponsive watchdog while the user interacts with the in-app modal.
            return;
        }

        // Cancelled by user or failed save — keep window open and interactive.
        negotiating = false;
        activeRequestId = null;
    }

    private void OnWatchdogTimeout(object sender, EventArgs e)
    {
        watchdog.Stop();
        if (!negotiating || owner.IsDisposed) return;

        var result = MessageBox.Show(
            owner,
            "工作台暂未响应退出前保存检查（可能仍在处理大文件或页面繁忙）。\n\n" +
            "• 点击「重试」继续等待 5 秒\n" +
            "• 点击「终止」立即退出（上次已落盘的恢复点将保留）\n" +
            "• 点击「忽略」返回工作台",
            "理析学情 · 退出保护",
            MessageBoxButtons.AbortRetryIgnore,
            MessageBoxIcon.Warning,
            MessageBoxDefaultButton.Button2
        );

        if (result == DialogResult.Retry)
        {
            watchdog.Start();
        }
        else if (result == DialogResult.Abort)
        {
            negotiating = false;
            allowImmediate = true;
            // Do NOT clear uncleanShutdown on forced abort so recovery triggers next time.
            owner.Close();
        }
        else
        {
            negotiating = false;
            activeRequestId = null;
        }
    }

    public void Dispose()
    {
        watchdog.Dispose();
    }
}
