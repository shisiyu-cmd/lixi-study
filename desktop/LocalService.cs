using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Threading.Tasks;

internal sealed class LocalService : IDisposable
{
    public readonly string Home;
    public readonly string Session = Convert.ToBase64String(RandomBytes());
    public event Action<string> StageChanged;
    private Process process;
    private string failure;

    public LocalService(string home) { Home = home; }

    private static byte[] RandomBytes()
    {
        byte[] bytes = new byte[48];
        using (var random = RandomNumberGenerator.Create()) random.GetBytes(bytes);
        return bytes;
    }

    private string SigningKey()
    {
        string file = Path.Combine(Home, "session.dpapi");
        if (!File.Exists(file))
        {
            byte[] encrypted = ProtectedData.Protect(RandomBytes(), null, DataProtectionScope.CurrentUser);
            string temporary = file + ".tmp";
            File.WriteAllBytes(temporary, encrypted);
            File.Move(temporary, file);
        }
        return Convert.ToBase64String(ProtectedData.Unprotect(
            File.ReadAllBytes(file), null, DataProtectionScope.CurrentUser));
    }

    public bool Stopped { get { return process == null || process.HasExited; } }

    public async Task<string> StartAsync()
    {
        Directory.CreateDirectory(Home);
        string key = SigningKey();
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, @"runtime\python.exe");
        var info = new ProcessStartInfo(python, "-B -X utf8 backend/server.py \"" + Home + "\"")
        {
            WorkingDirectory = root,
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        var worker = new Process { StartInfo = info };
        // Keep only an exception class, never a traceback, credentials or a request body.
        worker.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == null) return;
            var match = System.Text.RegularExpressions.Regex.Match(e.Data, @"^([A-Za-z.]+(?:Error|Exception)):");
            if (match.Success) failure = match.Groups[1].Value;
        };
        if (StageChanged != null) StageChanged("正在启动本机服务进程…");
        worker.Start();
        process = worker;
        worker.BeginErrorReadLine();
        worker.StandardInput.WriteLine(key);
        worker.StandardInput.WriteLine(Session);
        worker.StandardInput.Flush();
        if (StageChanged != null) StageChanged("正在初始化数据与离线题包…");
        var limit = Task.Delay(TimeSpan.FromSeconds(180));
        while (true)
        {
            var line = worker.StandardOutput.ReadLineAsync();
            if (await Task.WhenAny(line, limit) != line) throw new TimeoutException();
            string result = await line;
            if (result == null) throw new InvalidOperationException(failure ?? "ServiceStart");
            if (result.StartsWith("STAGE "))
            {
                if (StageChanged != null) StageChanged(result.Substring(6).Trim());
                continue;
            }
            int port;
            if (result.StartsWith("READY ") && int.TryParse(result.Substring(6), out port) && port > 0 && port < 65536)
            {
                DrainOutput(worker.StandardOutput);
                return "http://127.0.0.1:" + port;
            }
        }
    }

    private static async void DrainOutput(StreamReader stream)
    {
        try { while (await stream.ReadLineAsync() != null) { } }
        catch (ObjectDisposedException) { }
        catch (IOException) { }
    }

    public void Dispose()
    {
        var worker = process;
        process = null;
        if (worker == null) return;
        using (worker)
        {
            // EOF initiates graceful shutdown. The child also watches for a lost parent.
            try { worker.StandardInput.Close(); }
            catch (IOException) { }
            worker.WaitForExit(11000);
        }
    }
}
