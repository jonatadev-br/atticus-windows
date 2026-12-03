using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32;

namespace Atticus.App;

public sealed class BrainResult
{
    public bool Ok { get; init; } = true;
    public string Answer { get; init; } = "";
    public string Speak { get; init; } = "";
    public string Source { get; init; } = "";
}

/// <summary>
/// Ponte com o atticus_brain.py. O texto vai por stdin (nunca por argumentos de
/// linha de comando) e a resposta volta em JSON — sem risco de injeção de flags.
/// </summary>
internal sealed class BrainClient
{
    private readonly string _script;
    private readonly string _python;
    private readonly string[] _pythonPrefix;

    private BrainClient(string script, string python, string[] prefix)
    {
        _script = script;
        _python = python;
        _pythonPrefix = prefix;
    }

    public string ScriptPath => _script;
    public string PythonPath => _python;

    public static BrainClient? TryCreate(out string error)
    {
        error = "";
        var script = FindScript();
        if (script == null)
        {
            error = "Atticus: atticus_brain.py não encontrado ao lado do app.";
            return null;
        }

        var python = FindPython(out var prefix);
        if (python == null)
        {
            error = "Atticus: Python 3 não encontrado. Instale em https://python.org (marque “Add to PATH”).";
            return null;
        }

        AppLog.Info($"brain: script={script} python={python} {string.Join(' ', prefix)}");
        return new BrainClient(script, python, prefix);
    }

    private static string? FindScript()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        for (var i = 0; i < 5 && dir != null; i++)
        {
            var candidate = Path.Combine(dir.FullName, "atticus_brain.py");
            if (File.Exists(candidate)) return candidate;
            dir = dir.Parent;
        }
        return null;
    }

    private static string? FindPython(out string[] prefix)
    {
        prefix = Array.Empty<string>();

        var fromEnv = Environment.GetEnvironmentVariable("ATTICUS_PYTHON");
        if (!string.IsNullOrWhiteSpace(fromEnv) && File.Exists(fromEnv))
            return fromEnv;

        // python.exe de verdade primeiro (o alias da Microsoft Store é lento/instável)
        foreach (var name in new[] { "python.exe", "python3.exe" })
        {
            var found = FindOnPath(name);
            if (found != null && !found.Contains("WindowsApps", StringComparison.OrdinalIgnoreCase))
                return found;
        }

        var pyLauncher = FindOnPath("py.exe");
        if (pyLauncher != null && !pyLauncher.Contains("WindowsApps", StringComparison.OrdinalIgnoreCase))
        {
            prefix = new[] { "-3" };
            return pyLauncher;
        }
        if (File.Exists(@"C:\Windows\py.exe"))
        {
            prefix = new[] { "-3" };
            return @"C:\Windows\py.exe";
        }

        var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

        // instalações comuns do instalador oficial
        foreach (var direct in new[]
                 {
                     Path.Combine(local, "Python", "bin", "python.exe"),
                     Path.Combine(local, "Programs", "Python", "Python313", "python.exe"),
                     Path.Combine(local, "Programs", "Python", "Python312", "python.exe"),
                     Path.Combine(local, "Programs", "Python", "Python311", "python.exe"),
                     Path.Combine(local, "Programs", "Python", "Python310", "python.exe"),
                 })
        {
            if (File.Exists(direct)) return direct;
        }

        try
        {
            using var key = Registry.LocalMachine.OpenSubKey(
                @"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\python.exe");
            if (key?.GetValue(null) is string path && File.Exists(path))
                return path;
        }
        catch { }

        var candidates = new List<string>();
        candidates.Add(Path.Combine(local, "Programs", "Python"));

        foreach (var baseDir in new[] { @"C:\", @"C:\Program Files", @"C:\Program Files (x86)" })
        {
            try
            {
                if (!Directory.Exists(baseDir)) continue;
                candidates.AddRange(Directory.GetDirectories(baseDir, "Python3*"));
            }
            catch { }
        }

        foreach (var root in candidates.Where(Directory.Exists).Distinct())
        {
            try
            {
                var exe = Path.Combine(root, "python.exe");
                if (File.Exists(exe)) return exe;

                foreach (var exePath in Directory.EnumerateFiles(root, "python.exe", SearchOption.AllDirectories)
                             .OrderByDescending(p => p).Take(3))
                    return exePath;
            }
            catch { }
        }

        return null;
    }

    private static string? FindOnPath(string fileName)
    {
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
        {
            try
            {
                var candidate = Path.Combine(dir.Trim(), fileName);
                if (File.Exists(candidate)) return candidate;
            }
            catch { }
        }
        return null;
    }

    public async Task<BrainResult> AskAsync(string text, CancellationToken outer)
    {
        var payload = JsonSerializer.Serialize(new { text });
        var psi = new ProcessStartInfo(_python)
        {
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            CreateNoWindow = true,
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
            WorkingDirectory = Path.GetDirectoryName(_script) ?? AppContext.BaseDirectory,
        };
        foreach (var arg in _pythonPrefix) psi.ArgumentList.Add(arg);
        psi.ArgumentList.Add(_script);
        psi.ArgumentList.Add("--json");

        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(outer);
        timeout.CancelAfter(TimeSpan.FromSeconds(60));

        using var process = new Process { StartInfo = psi };
        try
        {
            process.Start();
            await process.StandardInput.WriteAsync(payload);
            process.StandardInput.Close();

            var stdoutTask = process.StandardOutput.ReadToEndAsync();
            var stderrTask = process.StandardError.ReadToEndAsync();

            await process.WaitForExitAsync(timeout.Token);
            var stdout = await stdoutTask;
            var stderr = await stderrTask;

            if (!string.IsNullOrWhiteSpace(stderr))
                AppLog.Warn("brain stderr: " + Truncate(stderr, 400));

            if (process.ExitCode != 0 && string.IsNullOrWhiteSpace(stdout))
                return new BrainResult { Ok = false, Answer = "Não consegui falar com o cérebro do Atticus. Veja o log em " + AppLog.LogPath };

            return Parse(stdout);
        }
        catch (OperationCanceledException)
        {
            TryKill(process);
            return new BrainResult { Ok = false, Answer = "Demorou demais para responder. Tente de novo ou seja mais específico." };
        }
        catch (Exception ex)
        {
            AppLog.Error("BrainClient.AskAsync", ex);
            TryKill(process);
            return new BrainResult { Ok = false, Answer = "Falha ao executar o cérebro. Veja o log em " + AppLog.LogPath };
        }
    }

    private static BrainResult Parse(string stdout)
    {
        try
        {
            using var doc = JsonDocument.Parse(stdout);
            var root = doc.RootElement;
            var answer = root.TryGetProperty("answer", out var a) ? a.GetString() ?? "" : "";
            var speak = root.TryGetProperty("speak", out var s) ? s.GetString() ?? answer : answer;
            var source = root.TryGetProperty("source", out var src) ? src.GetString() ?? "" : "";
            var ok = !root.TryGetProperty("ok", out var okEl) || okEl.ValueKind != JsonValueKind.False;
            return new BrainResult { Ok = ok, Answer = answer, Speak = speak, Source = source };
        }
        catch (JsonException)
        {
            var raw = stdout.Trim();
            return new BrainResult
            {
                Ok = raw.Length > 0,
                Answer = raw.Length > 0 ? raw : "Resposta vazia do cérebro.",
                Speak = "",
            };
        }
    }

    private static void TryKill(Process process)
    {
        try
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
        }
        catch { }
    }

    private static string Truncate(string value, int max) =>
        value.Length <= max ? value : value[..max];
}
