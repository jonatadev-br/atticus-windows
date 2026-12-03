using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Atticus.App;

public sealed class LlmSettings
{
    [JsonPropertyName("baseUrl")] public string BaseUrl { get; set; } = "";
    [JsonPropertyName("apiKey")] public string ApiKey { get; set; } = "";
    [JsonPropertyName("model")] public string Model { get; set; } = "";
}

public sealed class UserSettings
{
    [JsonPropertyName("name")] public string Name { get; set; } = "";
}

public sealed class VoiceSettings
{
    [JsonPropertyName("speak")] public bool Speak { get; set; } = true;
}

public sealed class AppSettings
{
    [JsonPropertyName("llm")] public LlmSettings Llm { get; set; } = new();
    [JsonPropertyName("user")] public UserSettings User { get; set; } = new();
    [JsonPropertyName("voice")] public VoiceSettings Voice { get; set; } = new();
    [JsonPropertyName("freeFallback")] public bool FreeFallback { get; set; } = true;
    [JsonPropertyName("autoStart")] public bool AutoStart { get; set; }

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNameCaseInsensitive = true,
    };

    public static AppSettings Load()
    {
        try
        {
            if (!File.Exists(AppLog.SettingsPath))
            {
                var defaults = new AppSettings();
                defaults.Save();
                return defaults;
            }

            var json = File.ReadAllText(AppLog.SettingsPath);
            var parsed = JsonSerializer.Deserialize<AppSettings>(json, JsonOptions);
            return parsed ?? new AppSettings();
        }
        catch (Exception ex)
        {
            AppLog.Error("AppSettings.Load", ex);
            return new AppSettings();
        }
    }

    public void Save()
    {
        try
        {
            Directory.CreateDirectory(AppLog.Dir);
            var tmp = AppLog.SettingsPath + ".tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(this, JsonOptions));
            File.Move(tmp, AppLog.SettingsPath, true);
        }
        catch (Exception ex)
        {
            AppLog.Error("AppSettings.Save", ex);
        }
    }
}
