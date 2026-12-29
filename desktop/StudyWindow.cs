using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class StudyWindow : Form
{
    private const string Protocol = "lixi-desktop-v1";
    private const int DWMWA_BORDER_COLOR = 34;
    private const int DWMWA_CAPTION_COLOR = 35;
    private const int DWMWA_TEXT_COLOR = 36;

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 };

    private readonly LocalService service;
    private readonly WindowSettings settings;
    private readonly bool previousUncleanShutdown;
    private readonly CloseCoordinator closeCoordinator;
    private readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    private readonly Panel splash = new Panel { Dock = DockStyle.Fill };
    private readonly Label status = new Label();
    private readonly Button retry = new Button();
    private readonly Timer monitor = new Timer { Interval = 1500 };
    private readonly Dictionary<string, string> registeredFiles = new Dictionary<string, string>();

    private PresentationWindow presentationWindow;
    private string activeOrigin;
    private bool webReady;
    private bool closing;
    private bool failed;
    private bool restartRequested;
    private bool relaunchUpdatedRequested;

    public StudyWindow(LocalService service)
    {
        this.service = service;
        settings = WindowSettings.Load(service.Home);
        previousUncleanShutdown = settings.UncleanShutdown;
        settings.UncleanShutdown = true;
        settings.Save(service.Home);

        Text = "理析学情";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        MinimumSize = new Size(720, 540);
        settings.ApplyTo(this);

        closeCoordinator = new CloseCoordinator(this, SendCloseRequest, FinalizeCleanClose);

        // Crisp workbench splash matching the desktop titlebar (#F6F8FA) and using true 256px PNG icon.
        BackColor = Color.FromArgb(246, 248, 250);
        splash.BackColor = Color.FromArgb(246, 248, 250);
        var content = new TableLayoutPanel
        {
            Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 6, ForeColor = Color.FromArgb(15, 23, 42),
            BackColor = Color.FromArgb(246, 248, 250)
        };
        content.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        content.RowStyles.Add(new RowStyle(SizeType.Percent, 50));
        foreach (int h in new[] { 84, 50, 44, 56 }) content.RowStyles.Add(new RowStyle(SizeType.Absolute, h));
        content.RowStyles.Add(new RowStyle(SizeType.Percent, 50));
        Image splashIcon = null;
        try
        {
            var pngPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "app-icon.png");
            if (File.Exists(pngPath))
            {
                using (var raw = Image.FromFile(pngPath))
                    splashIcon = new Bitmap(raw);
            }
        }
        catch { }
        if (splashIcon == null && Icon != null)
            splashIcon = new Icon(Icon, 64, 64).ToBitmap();
        content.Controls.Add(new PictureBox
        {
            Anchor = AnchorStyles.None, Size = new Size(64, 64), SizeMode = PictureBoxSizeMode.Zoom,
            Image = splashIcon
        }, 0, 1);
        content.Controls.Add(new Label
        {
            Text = Text, Font = new Font("Microsoft YaHei UI", 20, FontStyle.Bold),
            ForeColor = Color.FromArgb(15, 23, 42),
            TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill
        }, 0, 2);
        status.Dock = DockStyle.Fill;
        status.TextAlign = ContentAlignment.MiddleCenter;
        status.Font = new Font("Microsoft YaHei UI", 10.5F);
        status.ForeColor = Color.FromArgb(15, 118, 110);
        status.Text = "正在启动本机服务并加载题库…";
        content.Controls.Add(status, 0, 3);
        retry.Text = "重新启动";
        retry.Size = new Size(128, 38);
        retry.Font = new Font("Microsoft YaHei UI", 10F, FontStyle.Bold);
        retry.FlatStyle = FlatStyle.Flat;
        retry.BackColor = Color.FromArgb(15, 118, 110);
        retry.ForeColor = Color.White;
        retry.FlatAppearance.BorderSize = 0;
        retry.Anchor = AnchorStyles.None;
        retry.Visible = false;
        retry.Click += delegate
        {
            restartRequested = true;
            closeCoordinator.ForceAllowAndClose();
        };
        content.Controls.Add(retry, 0, 4);
        splash.Controls.Add(content);

        // Clean modern chrome: NO WinForms MenuStrip; all commands live inside the in-app liquid-glass Settings popover.
        Controls.Add(view);
        Controls.Add(splash);
        splash.BringToFront();

        service.StageChanged += delegate(string stageText)
        {
            if (IsDisposed || !IsHandleCreated) return;
            try
            {
                BeginInvoke((Action)delegate
                {
                    if (!closing && !failed && splash.Visible) status.Text = stageText;
                });
            }
            catch { }
        };

        monitor.Tick += delegate
        {
            if (service.Stopped) Fail("本机服务已停止。请重新启动。");
        };
        ResizeEnd += delegate { if (!closing) settings.CaptureFrom(this); };
        HandleCreated += delegate { ApplyModernTitleBar(); };
        Shown += Start;
    }

    private void ApplyModernTitleBar()
    {
        try
        {
            // COLORREF is 0x00BBGGRR. Match crisp workbench header (#F6F8FA), slate ink (#0F172A), hairline border (#D8E0EA).
            int captionColor = 0x00FAF8F6;
            int textColor = 0x002A170F;
            int borderColor = 0x00EAE0D8;
            DwmSetWindowAttribute(Handle, DWMWA_CAPTION_COLOR, ref captionColor, sizeof(int));
            DwmSetWindowAttribute(Handle, DWMWA_TEXT_COLOR, ref textColor, sizeof(int));
            DwmSetWindowAttribute(Handle, DWMWA_BORDER_COLOR, ref borderColor, sizeof(int));
        }
        catch
        {
            // Gracefully ignored on Windows 10 builds prior to DWMWA_CAPTION_COLOR support.
        }
    }

    public bool RestartRequested { get { return restartRequested; } }
    public bool RelaunchUpdatedRequested { get { return relaunchUpdatedRequested; } }

    protected override void OnFormClosing(FormClosingEventArgs args)
    {
        if (closeCoordinator.InterceptClose(args, webReady, failed))
        {
            base.OnFormClosing(args);
            return;
        }
        closing = true;
        ClosePresentationWindow();
        monitor.Dispose();
        closeCoordinator.Dispose();
        base.OnFormClosing(args);
    }

    private void FinalizeCleanClose()
    {
        settings.CaptureFrom(this);
        settings.UncleanShutdown = false;
        settings.Save(service.Home);
    }

    private void Fail(string message)
    {
        if (closing || failed) return;
        failed = true;
        webReady = false;
        monitor.Stop();
        ClosePresentationWindow();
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
            activeOrigin = origin;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = true;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsPinchZoomEnabled = false;
            core.Settings.IsSwipeNavigationEnabled = false;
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
            core.WebMessageReceived += OnWebMessageReceived;
            core.DownloadStarting += SaveDownload;
            core.NavigationCompleted += delegate(object s, CoreWebView2NavigationCompletedEventArgs e)
            {
                if (closing || failed) return;
                if (!e.IsSuccess || e.HttpStatusCode >= 400)
                {
                    Fail("页面加载失败，请重新启动。\n" + e.WebErrorStatus + " / " + e.HttpStatusCode);
                    return;
                }
                webReady = true;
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

    private void PostMessage(Dictionary<string, object> payload)
    {
        if (closing || failed || view.CoreWebView2 == null) return;
        payload["protocol"] = Protocol;
        try
        {
            view.CoreWebView2.PostWebMessageAsJson(Json.Serialize(payload));
        }
        catch { }
    }

    private void SendCloseRequest(string requestId)
    {
        PostMessage(new Dictionary<string, object>
        {
            { "type", "close.request" },
            { "requestId", requestId }
        });
    }

    private void OnWebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (closing || String.IsNullOrEmpty(activeOrigin)) return;
        if (e.Source == null || !e.Source.StartsWith(activeOrigin + "/", StringComparison.Ordinal)) return;

        Dictionary<string, object> msg;
        try { msg = Json.DeserializeObject(e.WebMessageAsJson) as Dictionary<string, object>; }
        catch { return; }
        if (msg == null) return;
        if (!String.Equals(ReadStr(msg, "protocol"), Protocol, StringComparison.Ordinal)) return;

        string type = ReadStr(msg, "type");
        switch (type)
        {
            case "shell.ready":
                webReady = true;
                PostMessage(new Dictionary<string, object>
                {
                    { "type", "shell.ready" },
                    { "version", 1 },
                    { "uncleanShutdown", previousUncleanShutdown },
                    { "screenCount", Screen.AllScreens.Length },
                    {
                        "capabilities", new Dictionary<string, object>
                        {
                            { "nativeMenu", false },
                            { "closeNegotiation", true },
                            { "downloadEvents", true },
                            { "registeredFileOpen", true },
                            { "presentationWindow", true },
                            { "windowMemory", true },
                            { "inAppUpdater", true }
                        }
                    }
                });
                break;

            case "editor.state":
                {
                    bool auth = ReadBool(msg, "authenticated", false);
                    if (!auth)
                    {
                        registeredFiles.Clear();
                        ClosePresentationWindow();
                    }
                    string titleSuffix = ReadStr(msg, "title");
                    if (!String.IsNullOrWhiteSpace(titleSuffix))
                    {
                        if (titleSuffix.Length > 72) titleSuffix = titleSuffix.Substring(0, 72);
                        Text = "理析学情 · " + titleSuffix;
                    }
                    else
                    {
                        Text = "理析学情";
                    }
                }
                break;

            case "close.result":
                closeCoordinator.HandleCloseResult(ReadStr(msg, "requestId"), ReadStr(msg, "action"));
                break;

            case "file.open":
                HandleRegisteredFileAction(ReadStr(msg, "downloadId"), false);
                break;

            case "file.reveal":
                HandleRegisteredFileAction(ReadStr(msg, "downloadId"), true);
                break;

            case "presentation.sync":
                {
                    var slide = msg.ContainsKey("slide") ? msg["slide"] as Dictionary<string, object> : null;
                    if (slide != null) ShowOrUpdatePresentation(slide);
                }
                break;

            case "presentation.close":
                ClosePresentationWindow();
                break;

            case "service.restart":
                restartRequested = true;
                Close();
                break;

            case "app.relaunch_updated":
                relaunchUpdatedRequested = true;
                Close();
                break;
        }
    }

    private void ShowOrUpdatePresentation(Dictionary<string, object> slide)
    {
        if (presentationWindow == null || presentationWindow.IsDisposed)
        {
            presentationWindow = new PresentationWindow(service.Home, Icon, delegate
            {
                if (!closing && !IsDisposed)
                {
                    PostMessage(new Dictionary<string, object>
                    {
                        { "type", "presentation.state" },
                        { "open", false }
                    });
                }
            });
            presentationWindow.Show();
            PostMessage(new Dictionary<string, object>
            {
                { "type", "presentation.state" },
                { "open", true },
                { "screenCount", Screen.AllScreens.Length }
            });
        }
        presentationWindow.RenderSlide(slide);
    }

    private void ClosePresentationWindow()
    {
        var win = presentationWindow;
        presentationWindow = null;
        if (win != null && !win.IsDisposed)
        {
            try
            {
                win.ClearContent("讲解已结束");
                win.Close();
            }
            catch { }
        }
    }

    private void HandleRegisteredFileAction(string downloadId, bool reveal)
    {
        string path;
        if (String.IsNullOrEmpty(downloadId) || !registeredFiles.TryGetValue(downloadId, out path)) return;
        if (!File.Exists(path))
        {
            PostMessage(new Dictionary<string, object>
            {
                { "type", "download.state" },
                { "downloadId", downloadId },
                { "state", "missing" },
                { "fileName", Path.GetFileName(path) }
            });
            return;
        }
        try
        {
            if (reveal)
            {
                Process.Start(new ProcessStartInfo("explorer.exe", "/select,\"" + path + "\"") { UseShellExecute = true });
            }
            else
            {
                Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
            }
        }
        catch { }
    }

    private void SaveDownload(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        var deferral = e.GetDeferral();
        string downloadId = Guid.NewGuid().ToString("N");
        string suggestedName = Path.GetFileName(e.ResultFilePath);
        if (String.IsNullOrWhiteSpace(suggestedName)) suggestedName = "理析学情导出文件";

        BeginInvoke((Action)delegate
        {
            try
            {
                string ext = Path.GetExtension(suggestedName);
                string filter = "所有文件 (*.*)|*.*";
                if (String.Equals(ext, ".pdf", StringComparison.OrdinalIgnoreCase)) filter = "PDF 文档 (*.pdf)|*.pdf|所有文件 (*.*)|*.*";
                else if (String.Equals(ext, ".docx", StringComparison.OrdinalIgnoreCase)) filter = "Word 文档 (*.docx)|*.docx|所有文件 (*.*)|*.*";
                else if (String.Equals(ext, ".xlsx", StringComparison.OrdinalIgnoreCase)) filter = "Excel 表格 (*.xlsx)|*.xlsx|所有文件 (*.*)|*.*";
                else if (String.Equals(ext, ".zip", StringComparison.OrdinalIgnoreCase)) filter = "ZIP 压缩包 (*.zip)|*.zip|所有文件 (*.*)|*.*";

                using (var dialog = new SaveFileDialog
                {
                    FileName = suggestedName,
                    Filter = filter,
                    Title = "保存导出文件",
                    RestoreDirectory = true,
                    OverwritePrompt = true
                })
                {
                    if (!closing && dialog.ShowDialog(this) == DialogResult.OK)
                    {
                        string targetPath = dialog.FileName;
                        string savedName = Path.GetFileName(targetPath);
                        e.ResultFilePath = targetPath;
                        e.Handled = true;

                        var op = e.DownloadOperation;
                        PostMessage(new Dictionary<string, object>
                        {
                            { "type", "download.state" },
                            { "downloadId", downloadId },
                            { "state", "started" },
                            { "fileName", savedName }
                        });

                        op.StateChanged += delegate
                        {
                            if (op.State == CoreWebView2DownloadState.Completed)
                            {
                                registeredFiles[downloadId] = targetPath;
                                PostMessage(new Dictionary<string, object>
                                {
                                    { "type", "download.state" },
                                    { "downloadId", downloadId },
                                    { "state", "completed" },
                                    { "fileName", savedName }
                                });
                            }
                            else if (op.State == CoreWebView2DownloadState.Interrupted)
                            {
                                PostMessage(new Dictionary<string, object>
                                {
                                    { "type", "download.state" },
                                    { "downloadId", downloadId },
                                    { "state", "interrupted" },
                                    { "fileName", savedName },
                                    { "reason", op.InterruptReason.ToString() }
                                });
                            }
                        };
                    }
                    else
                    {
                        e.Cancel = true;
                        PostMessage(new Dictionary<string, object>
                        {
                            { "type", "download.state" },
                            { "downloadId", downloadId },
                            { "state", "cancelled" },
                            { "fileName", suggestedName }
                        });
                    }
                }
            }
            finally { deferral.Complete(); }
        });
    }

    private static string ReadStr(Dictionary<string, object> map, string key)
    {
        object val;
        if (map == null || !map.TryGetValue(key, out val) || val == null) return String.Empty;
        return Convert.ToString(val) ?? String.Empty;
    }

    private static bool ReadBool(Dictionary<string, object> map, string key, bool fallback)
    {
        object val;
        if (map == null || !map.TryGetValue(key, out val) || val == null) return fallback;
        try { return Convert.ToBoolean(val); }
        catch { return fallback; }
    }
}
