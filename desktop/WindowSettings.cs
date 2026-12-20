using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;

/// <summary>
/// Persists non-sensitive window geometry and clean-shutdown marker per LIXI_DESKTOP_HOME.
/// Never stores credentials, student data, exam content, or arbitrary file paths.
/// </summary>
internal sealed class WindowSettings
{
    public int X;
    public int Y;
    public int Width;
    public int Height;
    public bool Maximized;
    public bool UncleanShutdown;
    public bool HasBounds;

    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

    private static string FilePath(string home)
    {
        return Path.Combine(home, "window-settings.json");
    }

    public static WindowSettings Load(string home)
    {
        var cfg = new WindowSettings();
        try
        {
            string path = FilePath(home);
            if (!File.Exists(path)) return cfg;
            string text = File.ReadAllText(path);
            var map = Json.DeserializeObject(text) as Dictionary<string, object>;
            if (map == null) return cfg;
            cfg.X = ReadInt(map, "x", 0);
            cfg.Y = ReadInt(map, "y", 0);
            cfg.Width = ReadInt(map, "width", 0);
            cfg.Height = ReadInt(map, "height", 0);
            cfg.Maximized = ReadBool(map, "maximized", false);
            cfg.UncleanShutdown = ReadBool(map, "uncleanShutdown", false);
            cfg.HasBounds = cfg.Width >= 720 && cfg.Height >= 540;
        }
        catch
        {
            // Corrupted settings fall back safely to primary monitor defaults.
        }
        return cfg;
    }

    public void Save(string home)
    {
        try
        {
            Directory.CreateDirectory(home);
            var data = new Dictionary<string, object>
            {
                { "x", X },
                { "y", Y },
                { "width", Width },
                { "height", Height },
                { "maximized", Maximized },
                { "uncleanShutdown", UncleanShutdown }
            };
            string path = FilePath(home);
            string tmp = path + ".tmp";
            File.WriteAllText(tmp, Json.Serialize(data));
            if (File.Exists(path)) File.Delete(path);
            File.Move(tmp, path);
        }
        catch
        {
            // Never crash application startup/shutdown due to window preference I/O.
        }
    }

    public void ApplyTo(Form form)
    {
        var primary = Screen.PrimaryScreen.WorkingArea;
        if (HasBounds)
        {
            var rect = new Rectangle(X, Y, Math.Max(720, Width), Math.Max(540, Height));
            if (IsVisibleOnAnyScreen(rect))
            {
                form.StartPosition = FormStartPosition.Manual;
                form.Bounds = ClampToScreen(rect);
                if (Maximized) form.WindowState = FormWindowState.Maximized;
                return;
            }
        }
        form.StartPosition = FormStartPosition.CenterScreen;
        form.Size = new Size(
            Math.Max(720, Math.Min(1480, primary.Width - 60)),
            Math.Max(540, Math.Min(970, primary.Height - 60))
        );
        if (primary.Height < 940 || primary.Width < 1400)
            form.WindowState = FormWindowState.Maximized;
    }

    public void CaptureFrom(Form form)
    {
        Maximized = form.WindowState == FormWindowState.Maximized;
        Rectangle bounds = form.WindowState == FormWindowState.Normal ? form.Bounds : form.RestoreBounds;
        if (bounds.Width >= 720 && bounds.Height >= 540)
        {
            X = bounds.X;
            Y = bounds.Y;
            Width = bounds.Width;
            Height = bounds.Height;
            HasBounds = true;
        }
    }

    private static bool IsVisibleOnAnyScreen(Rectangle rect)
    {
        foreach (Screen screen in Screen.AllScreens)
        {
            var overlap = Rectangle.Intersect(screen.WorkingArea, rect);
            if (overlap.Width >= 140 && overlap.Height >= 100) return true;
        }
        return false;
    }

    private static Rectangle ClampToScreen(Rectangle rect)
    {
        Screen target = Screen.FromRectangle(rect);
        Rectangle area = target.WorkingArea;
        int w = Math.Min(rect.Width, area.Width);
        int h = Math.Min(rect.Height, area.Height);
        int x = Math.Max(area.Left, Math.Min(rect.Left, area.Right - w));
        int y = Math.Max(area.Top, Math.Min(rect.Top, area.Bottom - h));
        return new Rectangle(x, y, w, h);
    }

    private static int ReadInt(Dictionary<string, object> map, string key, int fallback)
    {
        object val;
        if (!map.TryGetValue(key, out val) || val == null) return fallback;
        try { return Convert.ToInt32(val); }
        catch { return fallback; }
    }

    private static bool ReadBool(Dictionary<string, object> map, string key, bool fallback)
    {
        object val;
        if (!map.TryGetValue(key, out val) || val == null) return fallback;
        try { return Convert.ToBoolean(val); }
        catch { return fallback; }
    }
}
