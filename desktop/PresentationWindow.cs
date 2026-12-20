using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Win32;

/// <summary>
/// Dedicated read-only student presentation window for dual-screen tutoring.
/// Renders ONLY scrubbed student-facing stem, choices, SVG diagram, and teacher-revealed hints.
/// Never loads teacher keys, solutions, grades, student names, file paths, or notifications.
/// Automatically clears and notifies the main window if an external display disconnects.
/// </summary>
internal sealed class PresentationWindow : Form
{
    private readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    private readonly string userDataFolder;
    private readonly Action onDisconnectedOrClosed;
    private bool ready;
    private bool onSecondaryScreen;
    private string pendingHtml;

    public PresentationWindow(string home, Icon appIcon, Action onDisconnectedOrClosed)
    {
        this.userDataFolder = Path.Combine(home, "WebView");
        this.onDisconnectedOrClosed = onDisconnectedOrClosed;

        Text = "理析学情 · 学生讲解屏（只读）";
        if (appIcon != null) Icon = appIcon;
        BackColor = Color.FromArgb(248, 250, 252);
        MinimumSize = new Size(640, 480);
        Controls.Add(view);

        PositionOnBestScreen();
        SystemEvents.DisplaySettingsChanged += OnDisplaySettingsChanged;
        Shown += OnShownInit;
    }

    private void PositionOnBestScreen()
    {
        Screen target = null;
        foreach (Screen s in Screen.AllScreens)
        {
            if (!s.Primary) { target = s; break; }
        }
        if (target != null)
        {
            onSecondaryScreen = true;
            StartPosition = FormStartPosition.Manual;
            Bounds = target.WorkingArea;
            WindowState = FormWindowState.Maximized;
        }
        else
        {
            onSecondaryScreen = false;
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(1120, 720);
        }
    }

    private void OnDisplaySettingsChanged(object sender, EventArgs e)
    {
        if (IsDisposed) return;
        if (onSecondaryScreen && Screen.AllScreens.Length <= 1)
        {
            // External projector/screen disconnected: immediately wipe screen and pause presentation.
            BeginInvoke((Action)delegate
            {
                if (IsDisposed) return;
                ClearContent("外接屏幕已断开，已自动暂停投屏以保护教学隐私。");
                Close();
            });
        }
    }

    private async void OnShownInit(object sender, EventArgs e)
    {
        try
        {
            var env = await CoreWebView2Environment.CreateAsync(null, userDataFolder);
            if (IsDisposed) return;
            await view.EnsureCoreWebView2Async(env);
            if (IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs args)
            {
                if (!args.Uri.StartsWith("about:blank", StringComparison.OrdinalIgnoreCase) &&
                    !args.Uri.StartsWith("data:", StringComparison.OrdinalIgnoreCase))
                {
                    args.Cancel = true;
                }
            };
            ready = true;
            if (!String.IsNullOrEmpty(pendingHtml))
            {
                core.NavigateToString(pendingHtml);
                pendingHtml = null;
            }
            else
            {
                ClearContent("等待教师选择待讲解题目…");
            }
        }
        catch
        {
            // Ignore WebView initialization failures on closed window.
        }
    }

    public void RenderSlide(Dictionary<string, object> payload)
    {
        if (IsDisposed) return;
        bool cleared = ReadBool(payload, "cleared", false);
        if (cleared)
        {
            ClearContent("讲解屏幕已临时清屏");
            return;
        }
        string title = WebUtility.HtmlEncode(ReadStr(payload, "title"));
        string subtitle = WebUtility.HtmlEncode(ReadStr(payload, "subtitle"));
        string qLabel = WebUtility.HtmlEncode(ReadStr(payload, "questionLabel"));
        string stem = WebUtility.HtmlEncode(ReadStr(payload, "stem")).Replace("\n", "<br/>");
        string caption = WebUtility.HtmlEncode(ReadStr(payload, "figureCaption"));
        string rawSvg = ReadStr(payload, "figureSvg");
        // Only allow pure <svg ...>...</svg> without <script> tags.
        string safeSvg = "";
        if (!String.IsNullOrEmpty(rawSvg) &&
            rawSvg.TrimStart().StartsWith("<svg", StringComparison.OrdinalIgnoreCase) &&
            rawSvg.IndexOf("<script", StringComparison.OrdinalIgnoreCase) < 0 &&
            rawSvg.IndexOf("onload=", StringComparison.OrdinalIgnoreCase) < 0 &&
            rawSvg.IndexOf("onerror=", StringComparison.OrdinalIgnoreCase) < 0)
        {
            safeSvg = rawSvg;
        }

        var choicesHtml = new StringBuilder();
        var choices = payload.ContainsKey("choices") ? payload["choices"] as object[] : null;
        if (choices != null && choices.Length > 0)
        {
            string[] letters = new[] { "A", "B", "C", "D", "E", "F" };
            choicesHtml.Append("<div class='choices'>");
            for (int i = 0; i < choices.Length; i++)
            {
                string cText = WebUtility.HtmlEncode(Convert.ToString(choices[i] ?? ""));
                string prefix = i < letters.Length ? letters[i] + ". " : "";
                choicesHtml.Append("<div class='choice'><span class='opt'>")
                    .Append(prefix).Append("</span><span>").Append(cText).Append("</span></div>");
            }
            choicesHtml.Append("</div>");
        }

        var subHtml = new StringBuilder();
        var subs = payload.ContainsKey("subQuestions") ? payload["subQuestions"] as object[] : null;
        if (subs != null && subs.Length > 0)
        {
            subHtml.Append("<div class='subs'>");
            for (int i = 0; i < subs.Length; i++)
            {
                var sub = subs[i] as Dictionary<string, object>;
                if (sub == null) continue;
                string sl = WebUtility.HtmlEncode(ReadStr(sub, "label"));
                string sp = WebUtility.HtmlEncode(ReadStr(sub, "prompt"));
                subHtml.Append("<div class='sub'><strong>").Append(sl).Append("</strong> ").Append(sp).Append("</div>");
            }
            subHtml.Append("</div>");
        }

        var hintsHtml = new StringBuilder();
        var hints = payload.ContainsKey("revealedHints") ? payload["revealedHints"] as object[] : null;
        if (hints != null && hints.Length > 0)
        {
            hintsHtml.Append("<div class='hints'><div class='hint-title'>思路引导</div>");
            for (int i = 0; i < hints.Length; i++)
            {
                string ht = WebUtility.HtmlEncode(Convert.ToString(hints[i] ?? ""));
                hintsHtml.Append("<div class='hint-item'>").Append(i + 1).Append(". ").Append(ht).Append("</div>");
            }
            hintsHtml.Append("</div>");
        }

        var sb = new StringBuilder();
        sb.Append("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>");
        sb.Append("body{margin:0;background:#f4f7fa;color:#0f172a;font-family:'Microsoft YaHei UI',system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center;padding:32px;box-sizing:border-box;}");
        sb.Append(".sheet{background:#fff;border:1px solid #d9e2ec;border-radius:20px;box-shadow:0 20px 50px -20px rgba(15,23,42,.16);max-width:1100px;width:100%;padding:40px 48px;box-sizing:border-box;}");
        sb.Append(".meta{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:16px;margin-bottom:28px;color:#475569;font-size:15px;}");
        sb.Append(".badge{background:#f0fdfa;color:#0f766e;border:1px solid #99f6e4;border-radius:999px;padding:4px 14px;font-weight:700;font-size:14px;}");
        sb.Append(".stem{font-size:24px;line-height:1.75;color:#0f172a;margin-bottom:24px;}");
        sb.Append(".fig{display:flex;flex-direction:column;align-items:center;margin:20px 0 24px;}.fig svg{max-width:560px;max-height:320px;height:auto;}.cap{font-size:14px;color:#64748b;margin-top:8px;}");
        sb.Append(".choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin-top:20px;}");
        sb.Append(".choice{background:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;padding:14px 18px;font-size:20px;line-height:1.5;}");
        sb.Append(".opt{color:#0f766e;font-weight:700;margin-right:6px;}");
        sb.Append(".subs{margin-top:18px;display:grid;gap:12px;}.sub{font-size:21px;line-height:1.65;background:#f8fafc;border-left:4px solid #0f766e;padding:12px 16px;border-radius:0 12px 12px 0;}");
        sb.Append(".hints{margin-top:26px;background:#f0fdfa;border:1px solid #99f6e4;border-radius:14px;padding:18px 22px;}");
        sb.Append(".hint-title{font-size:15px;font-weight:700;color:#0f766e;margin-bottom:8px;}.hint-item{font-size:19px;line-height:1.6;color:#134e4a;margin-top:6px;}");
        sb.Append("</style></head><body><div class='sheet'>");
        sb.Append("<div class='meta'><div><strong>").Append(title).Append("</strong> · ").Append(subtitle).Append("</div><span class='badge'>").Append(qLabel).Append("</span></div>");
        sb.Append("<div class='stem'>").Append(stem).Append("</div>");
        if (!String.IsNullOrEmpty(safeSvg))
        {
            sb.Append("<div class='fig'>").Append(safeSvg);
            if (!String.IsNullOrEmpty(caption)) sb.Append("<div class='cap'>").Append(caption).Append("</div>");
            sb.Append("</div>");
        }
        sb.Append(choicesHtml.ToString());
        sb.Append(subHtml.ToString());
        sb.Append(hintsHtml.ToString());
        sb.Append("</div></body></html>");
        NavigateHtml(sb.ToString());
    }

    public void ClearContent(string message)
    {
        if (IsDisposed) return;
        string safe = WebUtility.HtmlEncode(message ?? "已清屏");
        string html = "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>" +
            "body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#0f2e30;color:#ccfbf1;font-family:'Microsoft YaHei UI',sans-serif;font-size:22px;}" +
            "</style></head><body><div>" + safe + "</div></body></html>";
        NavigateHtml(html);
    }

    private void NavigateHtml(string html)
    {
        if (ready && view.CoreWebView2 != null) view.CoreWebView2.NavigateToString(html);
        else pendingHtml = html;
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        SystemEvents.DisplaySettingsChanged -= OnDisplaySettingsChanged;
        if (onDisconnectedOrClosed != null) onDisconnectedOrClosed();
        base.OnFormClosed(e);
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
