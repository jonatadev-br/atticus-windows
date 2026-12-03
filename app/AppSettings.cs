using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Atticus.App;

public sealed class LlmSettings
{
    [JsonPropertyName("baseUrl")] public string BaseUrl { get; set; } = "";
    [JsonPropertyName("apiKey")] public string ApiKey { get; set; } = "";
    [JsonPropertyName("model")] public string Model { get; set; } = "";
    [JsonPropertyName("_apiKeyEncrypted")] public bool ApiKeyEncrypted { get; set; }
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

    private const string EncryptedPrefix = "DPPI:"; // DPAPI Protected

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
            var parsed = JsonSerializer.Deserialize<AppSettings>(json, JsonOptions) ?? new AppSettings();
            DecryptApiKey(parsed);
            return parsed;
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
            EncryptApiKey(this);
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

    // ------------------------------------------------------------- DPAPI (apiKey)

    private static void EncryptApiKey(AppSettings s)
    {
        if (string.IsNullOrEmpty(s.Llm.ApiKey) || s.Llm.ApiKeyEncrypted)
            return;
        try
        {
            var plain = Encoding.UTF8.GetBytes(s.Llm.ApiKey);
            var protectedBytes = ProtectedData.Protect(plain, null, DataProtectionScope.CurrentUser);
            s.Llm.ApiKey = EncryptedPrefix + Convert.ToBase64String(protectedBytes);
            s.Llm.ApiKeyEncrypted = true;
        }
        catch (Exception ex)
        {
            AppLog.Warn("AppSettings: DPAPI encrypt falhou, deixando texto puro: " + ex.Message);
        }
    }

    private static void DecryptApiKey(AppSettings s)
    {
        if (string.IsNullOrEmpty(s.Llm.ApiKey) || !s.Llm.ApiKeyEncrypted)
            return;
        if (!s.Llm.ApiKey.StartsWith(EncryptedPrefix, StringComparison.Ordinal))
        {
            // Formato antigo (texto puro): tentar criptografar na próxima gravação
            s.Llm.ApiKeyEncrypted = false;
            return;
        }
        try
        {
            var protectedBytes = Convert.FromBase64String(s.Llm.ApiKey[EncryptedPrefix.Length..]);
            var plain = ProtectedData.Unprotect(protectedBytes, null, DataProtectionScope.CurrentUser);
            s.Llm.ApiKey = Encoding.UTF8.GetString(plain);
        }
        catch (Exception ex)
        {
            AppLog.Warn("AppSettings: DPAPI decrypt falhou (chave inutilizável): " + ex.Message);
            s.Llm.ApiKey = "";
        }
    }
}
