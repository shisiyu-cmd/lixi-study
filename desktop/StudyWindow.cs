using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class StudyWindow : Form
{
    private readonly LocalService service;
    private readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    private readonly Panel splash = new Panel { Dock = DockStyle.Fill };
    private readonly Label status = new Label();
    private readonly Button retry = new Button();
    private readonly Timer monitor = new Timer { Interval = 1500 };
    private bool closing;
    private bool failed;

    public StudyWindow(LocalService service)
    {
        this.service = service;
        Text = "理析学情";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        MinimumSize = new Size(720, 540);
        var area = Screen.PrimaryScreen.WorkingArea;
        Size = new Size(Math.Min(1480, area.Width - 60), Math.Min(970, area.Height - 60));
        if (area.Height < 940 || area.Width < 1400) WindowState = FormWindowState.Maximized;

        BackColor = Color.FromArgb(13, 59, 62);
        var content = new TableLayoutPanel {
            Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6, ForeColor = Color.White,
        };
        content.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        content.RowStyles.Add(new RowStyle(SizeType.Percent, 50));
        foreach (int h in new[] { 82, 55, 66, 58 }) content.RowStyles.Add(new RowStyle(SizeType.Absolute, h));
        content.RowStyles.Add(new RowStyle(SizeType.Percent, 50));
        content.Controls.Add(new PictureBox {
            Anchor = AnchorStyles.None, Size = new Size(72, 72), SizeMode = PictureBoxSizeMode.Zoom,
            Image = new Icon(Icon, 64, 64).ToBitmap()
        }, 0, 1);
        content.Controls.Add(new Label {
            Text = Text, Font = new Font("Microsoft YaHei UI", 21, FontStyle.Bold),
            TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill
        }, 0, 2);
        status.Dock = DockStyle.Fill;
        status.TextAlign = ContentAlignment.MiddleCenter;
        status.Font = new Font("Microsoft YaHei UI", 11);
        status.ForeColor = Color.FromArgb(187, 231, 221);
        status.Text = "正在启动本机服务并加载题库…";
        content.Controls.Add(status, 0, 3);
        retry.Text = "重新启动";
        retry.Size = new Size(124, 38);
        retry.Font = status.Font;
        retry.FlatStyle = FlatStyle.Flat;
        retry.Anchor = AnchorStyles.None;
        retry.Visible = false;
        retry.Click += delegate { restartRequested = true; Close(); };
        content.Controls.Add(retry, 0, 4);
        splash.Controls.Add(content);
        Controls.Add(splash);
        Controls.Add(view);
        splash.BringToFront();
        monitor.Tick += delegate
        {
            if (service.Stopped) Fail("本机服务已停止。请重新启动。");
        };
        Shown += Start;
    }

    private bool restartRequested;
    public bool RestartRequested { get { return restartRequested; } }

    protected override void OnFormClosing(FormClosingEventArgs args)
    {
        closing = true;
        monitor.Dispose();
        base.OnFormClosing(args);
    }

    private void Fail(string message)
    {
        if (closing || failed) return;
        failed = true;
        monitor.Stop();
        status.Text = message;
        splash.Visible = true;
        splash.BringToFront();
        retry.Visible = true;
    }

    private async Task PrepareView()
    {
        var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(service.Home, "WebView"));
        if (!closing) await view.EnsureCoreWebView2Async(env);
    }

    private async void Start(object sender, EventArgs args)
    {
        try
        {
            var ready = service.StartAsync();
            var browser = PrepareView();
            var startup = Task.WhenAll(ready, browser);
            if (await Task.WhenAny(startup, Task.Delay(8000)) != startup && !closing)
                status.Text = "正在准备本机运行环境，首次启动可能需要一些时间…";
            await startup;
            if (closing) return;
            string origin = await ready;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.AddWebResourceRequestedFilter(origin + "/*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += delegate(object s, CoreWebView2WebResourceRequestedEventArgs e)
            {
                if (e.Request.Uri.StartsWith(origin + "/", StringComparison.Ordinal))
                    e.Request.Headers.SetHeader("X-Lixi-Session", service.Session);
            };
            core.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e)
            {
                if (!e.Uri.StartsWith(origin + "/", StringComparison.Ordinal)) e.Cancel = true;
            };
            core.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e)
            {
                // Allow full-size local exam images in WebView2's own popup.
                if (e.IsUserInitiated && e.Uri.StartsWith("blob:" + origin + "/", StringComparison.Ordinal)) return;
                e.Handled = true;
                Uri link;
                if (e.IsUserInitiated && Uri.TryCreate(e.Uri, UriKind.Absolute, out link)
                    && link.Scheme == Uri.UriSchemeHttps && !link.IsLoopback)
                {
                    try { Process.Start(new ProcessStartInfo(link.AbsoluteUri) { UseShellExecute = true }); }
                    catch (System.ComponentModel.Win32Exception) { status.Text = "请先设置默认浏览器。"; }
                }
            };
            core.DownloadStarting += SaveDownload;
            core.NavigationCompleted += delegate(object s, CoreWebView2NavigationCompletedEventArgs e)
            {
                if (closing || failed) return;
                if (!e.IsSuccess || e.HttpStatusCode >= 400)
                {
                    Fail("页面加载失败，请重新启动。\n" + e.WebErrorStatus + " / " + e.HttpStatusCode);
                    return;
                }
                splash.Visible = false;
                view.Focus();
            };
            core.ProcessFailed += delegate(object s, CoreWebView2ProcessFailedEventArgs e)
            {
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                    e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                    Fail("显示进程已关闭，请重新启动。");
            };
            monitor.Start();
            status.Text = "正在打开工作台…";
            core.Navigate(origin + "/");
        }
        catch (WebView2RuntimeNotFoundException) { Fail("未找到 Microsoft Edge WebView2 运行时。请安装后重试。"); }
        catch (Exception ex)
        {
            string kind = ex is InvalidOperationException && ex.Message.Length < 65
                ? ex.Message : ex.GetType().Name;
            Fail("无法启动，请检查本机数据目录和安装文件。\n" + kind);
        }
    }

    private void SaveDownload(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        var deferral = e.GetDeferral();
        // WebView2 callbacks cannot show modal UI synchronously.
        BeginInvoke((Action)delegate
        {
            try
            {
                using (var dialog = new SaveFileDialog {
                    FileName = Path.GetFileName(e.ResultFilePath), Title = "保存导出文件",
                    RestoreDirectory = true, OverwritePrompt = true
                })
                {
                    if (!closing && dialog.ShowDialog(this) == DialogResult.OK)
                        e.ResultFilePath = dialog.FileName;
                    else e.Cancel = true;
                }
            }
            finally { deferral.Complete(); }
        });
    }
}
