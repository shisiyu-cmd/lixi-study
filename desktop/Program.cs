using System;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("理析学情")]
[assembly: AssemblyProduct("理析学情")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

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
                if (!window.RestartRequested) break;
            }
        }
    }
}
