using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("理析学情")]
[assembly: AssemblyProduct("理析学情")]

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try { Run(); }
        catch (Exception error)
        {
            MessageBox.Show("无法打开应用，请检查安装目录和本机数据目录的访问权限。\n" +
                error.GetType().Name, "理析学情", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private static void Run()
    {
        string home = Environment.GetEnvironmentVariable("LIXI_DESKTOP_HOME");
        if (String.IsNullOrWhiteSpace(home))
            home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "LixiStudy");
        home = Path.GetFullPath(home).TrimEnd('\\');
        string id;
        using (var hash = SHA256.Create())
            id = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(home.ToUpperInvariant())));
        bool first;
        string relaunchExe = null;
        using (var signal = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\LixiStudy." + id, out first))
        {
            if (!first) { signal.Set(); return; }
            while (true)
            using (var service = new LocalService(home))
            using (var window = new StudyWindow(service))
            {
                var activation = new System.Windows.Forms.Timer { Interval = 220 };
                activation.Tick += delegate
                {
                    if (signal.WaitOne(0))
                    {
                        if (window.WindowState == FormWindowState.Minimized)
                            window.WindowState = FormWindowState.Normal;
                        window.Activate();
                        window.BringToFront();
                    }
                };
                activation.Start();
                Application.Run(window);
                activation.Dispose();
                if (window.RelaunchUpdatedRequested)
                {
                    relaunchExe = ConsumeValidatedRelaunchExe(home);
                    break;
                }
                if (!window.RestartRequested) break;
            }
        }
        if (!String.IsNullOrEmpty(relaunchExe))
        {
            try
            {
                Process.Start(new ProcessStartInfo(relaunchExe)
                {
                    WorkingDirectory = Path.GetDirectoryName(relaunchExe),
                    UseShellExecute = false
                });
            }
            catch { }
        }
    }

    private static string ConsumeValidatedRelaunchExe(string home)
    {
        try
        {
            string pendingPath = Path.Combine(home, "pending-relaunch.json");
            if (!File.Exists(pendingPath)) return null;
            string raw = File.ReadAllText(pendingPath, Encoding.UTF8);
            try { File.Delete(pendingPath); } catch { }
            var json = new JavaScriptSerializer();
            var data = json.DeserializeObject(raw) as Dictionary<string, object>;
            if (data == null || !data.ContainsKey("exe") || data["exe"] == null) return null;
            string candidate = Path.GetFullPath(Convert.ToString(data["exe"]));
            string programsRoot = Path.GetFullPath(
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "LixiStudy")
            ).TrimEnd('\\') + "\\";
            if (!candidate.StartsWith(programsRoot, StringComparison.OrdinalIgnoreCase)) return null;
            if (!String.Equals(Path.GetFileName(candidate), "理析学情.exe", StringComparison.OrdinalIgnoreCase)) return null;
            string parentDir = Path.GetFileName(Path.GetDirectoryName(candidate));
            if (String.IsNullOrEmpty(parentDir) || !parentDir.StartsWith("build-", StringComparison.OrdinalIgnoreCase)) return null;
            return File.Exists(candidate) ? candidate : null;
        }
        catch
        {
            return null;
        }
    }
}
