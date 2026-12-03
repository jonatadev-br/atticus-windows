using System;
using System.IO;
using System.Text;

namespace Atticus.App;

/// <summary>Log simples em %LOCALAPPDATA%\Atticus\app.log (sem dados sensíveis).</summary>
internal static class AppLog
{
    private static readonly object Gate = new();

    public static string Dir =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Atticus");

    public static string SettingsPath => Path.Combine(Dir, "settings.json");
    public static string LogPath => Path.Combine(Dir, "app.log");

    public static void Info(string message) => Write("INFO", message, null);

    public static void Warn(string message) => Write("WARN", message, null);

    public static void Error(string where, Exception ex) => Write("ERROR", where, ex);

    private static void Write(string level, string message, Exception? ex)
    {
        try
        {
            Directory.CreateDirectory(Dir);
            var line = new StringBuilder()
                .Append(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"))
                .Append(' ').Append(level).Append(' ').Append(message);
            if (ex != null)
                line.Append(" | ").Append(ex.GetType().Name).Append(": ").Append(ex.Message);

            lock (Gate)
            {
                var file = new FileInfo(LogPath);
                if (file.Exists && file.Length > 512 * 1024)
                {
                    var old = LogPath + ".old";
                    try { File.Delete(old); } catch { }
                    File.Move(LogPath, old);
                }
                File.AppendAllText(LogPath, line.AppendLine().ToString(), Encoding.UTF8);
            }
        }
        catch
        {
            // logging nunca pode derrubar o app
        }
    }
}
