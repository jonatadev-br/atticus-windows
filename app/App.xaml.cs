using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows;
using System.Windows.Forms;
using Microsoft.Win32;
using Application = System.Windows.Application;
using MessageBox = System.Windows.MessageBox;

namespace Atticus.App;

/// <summary>
/// Ciclo de vida do Atticus no Windows: instância única, bandeja, atalho global
/// e ponte com o cérebro Python.
/// </summary>
public partial class App : Application
{
    private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    private const string AppName = "Atticus";

    private Mutex? _singleInstance;
    private MainWindow? _overlay;
    private HotkeyWindow? _hotkey;
    private NotifyIcon? _tray;
    private ToolStripMenuItem? _speakItem;
    private ToolStripMenuItem? _autoStartItem;
    private BrainClient? _brain;
    private SpeechService? _speech;
    public SpeechService? Speech => _speech;
    private AppSettings _settings = new();
    private readonly CancellationTokenSource _lifetime = new();
    private bool _busy;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        ShutdownMode = ShutdownMode.OnExplicitShutdown;

        _singleInstance = new Mutex(true, @"Local\AtticusOverlay.Windows", out var createdNew);
        if (!createdNew)
        {
            MessageBox.Show("O Atticus já está rodando. Procure o ícone dele na bandeja do sistema.",
                "Atticus", MessageBoxButton.OK, MessageBoxImage.Information);
            Shutdown();
            return;
        }

        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
            AppLog.Error("AppDomain", args.ExceptionObject as Exception ?? new Exception("desconhecido"));
        DispatcherUnhandledException += (_, args) =>
        {
            var ex = args.Exception;
            var msg = $"DispatcherUnhandledException: {ex.GetType().Name}: {ex.Message}";
            if (ex.InnerException != null)
                msg += $" | Inner: {ex.InnerException.GetType().Name}: {ex.InnerException.Message}";
            if (ex.StackTrace != null)
                msg += $" | Stack: {ex.StackTrace}";
            AppLog.Error("DispatcherUnhandledException", new Exception(msg));
            args.Handled = true;
        };

        AppLog.Info($"iniciando Atticus (pid {Environment.ProcessId})");
        _settings = AppSettings.Load();

        _brain = BrainClient.TryCreate(out var brainError);
        if (_brain == null)
            AppLog.Warn(brainError);

        try
        {
            _speech = new SpeechService();
            AppLog.Info("SpeechService criado com sucesso");
        }
        catch (Exception ex)
        {
            AppLog.Error("App.xaml.cs: criando SpeechService", ex);
            _speech = null;
        }
        CreateTrayIcon();

        try
        {
            _hotkey = new HotkeyWindow();
            _hotkey.Pressed += (_, _) => ToggleOverlay();
        }
        catch (Exception ex)
        {
            AppLog.Error("HotkeyWindow", ex);
        }

        _overlay = new MainWindow();
        _overlay.AskRequested += async (_, text) => await HandleAskAsync(text);
        _overlay.MicRequested += (_, _) => HandleMic();
        _overlay.HideRequested += (_, _) => HideOverlay();
        _overlay.QuitRequested += (_, _) => Quit();
        _overlay.CopyRequested += (_, text) => CopyToClipboard(text);
        _overlay.LinkRequested += (_, url) =>
        {
            _overlay?.OpenExternal(url);
            HideOverlay();
        };
        _overlay.Closed += (_, _) => _overlay = null;

        _overlay.PrepareForPreload();
        _overlay.HideOverlay();

        if (!string.IsNullOrWhiteSpace(brainError))
            _overlay.Toast(brainError);

        _tray?.ShowBalloonTip(4500, "Atticus está pronto",
            "Pressione " + (_hotkey?.RegisteredCombo ?? "Ctrl+Alt+Espaço") + " para abrir.",
            ToolTipIcon.Info);
    }

    // ------------------------------------------------------------- bandeja

    private void CreateTrayIcon()
    {
        _tray = new NotifyIcon { Text = "Atticus — assistente (Ctrl+Alt+Espaço)", Visible = true };
        try
        {
            var iconPath = Path.Combine(AppContext.BaseDirectory, "ui", "AppIcon.ico");
            _tray.Icon = File.Exists(iconPath) ? new System.Drawing.Icon(iconPath) : System.Drawing.SystemIcons.Application;
        }
        catch
        {
            _tray.Icon = System.Drawing.SystemIcons.Application;
        }

        var menu = new ContextMenuStrip();
        menu.Items.Add("Mostrar Atticus", null, (_, _) => ShowOverlay());
        menu.Items.Add(new ToolStripSeparator());

        _speakItem = new ToolStripMenuItem("Falar respostas") { Checked = _settings.Voice.Speak, CheckOnClick = true };
        _speakItem.CheckedChanged += (_, _) =>
        {
            _settings.Voice.Speak = _speakItem.Checked;
            _settings.Save();
            if (!_speakItem.Checked) _speech?.Stop();
        };
        menu.Items.Add(_speakItem);

        _autoStartItem = new ToolStripMenuItem("Iniciar com o Windows") { Checked = IsAutoStartEnabled(), CheckOnClick = true };
        _autoStartItem.CheckedChanged += (_, _) => SetAutoStart(_autoStartItem.Checked);
        menu.Items.Add(_autoStartItem);

        menu.Items.Add("Configurar IA…", null, (_, _) => OpenSettingsFile());
        menu.Items.Add("Abrir pasta de dados", null, (_, _) => OpenDataFolder());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Sair", null, (_, _) => Quit());

        _tray.ContextMenuStrip = menu;
        _tray.DoubleClick += (_, _) => ShowOverlay();
    }

    private void OpenSettingsFile()
    {
        try
        {
            _settings.Save();
            Process.Start(new ProcessStartInfo("notepad.exe", "\"" + AppLog.SettingsPath + "\"") { UseShellExecute = true });
        }
        catch (Exception ex)
        {
            AppLog.Error("OpenSettingsFile", ex);
        }
    }

    private void OpenDataFolder()
    {
        try
        {
            Directory.CreateDirectory(AppLog.Dir);
            Process.Start(new ProcessStartInfo("explorer.exe", "\"" + AppLog.Dir + "\"") { UseShellExecute = true });
        }
        catch (Exception ex)
        {
            AppLog.Error("OpenDataFolder", ex);
        }
    }

    private static bool IsAutoStartEnabled()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey);
            return key?.GetValue(AppName) != null;
        }
        catch
        {
            return false;
        }
    }

    private void SetAutoStart(bool enabled)
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey, writable: true)
                            ?? Registry.CurrentUser.CreateSubKey(RunKey);
            if (enabled)
            {
                var exe = Environment.ProcessPath;
                if (string.IsNullOrEmpty(exe) || Path.GetFileName(exe).Equals("dotnet.exe", StringComparison.OrdinalIgnoreCase))
                {
                    _tray?.ShowBalloonTip(4000, "Atticus", "Abra o Atticus.exe publicado para ativar a inicialização automática.", ToolTipIcon.Warning);
                    if (_autoStartItem != null) _autoStartItem.Checked = false;
                    return;
                }
                key.SetValue(AppName, "\"" + exe + "\"");
            }
            else
            {
                key.DeleteValue(AppName, throwOnMissingValue: false);
            }
        }
        catch (Exception ex)
        {
            AppLog.Error("SetAutoStart", ex);
        }
    }

    // ------------------------------------------------------------- overlay

    private void ToggleOverlay()
    {
        if (_overlay == null) return;
        if (_overlay.IsVisible) HideOverlay();
        else ShowOverlay();
    }

    private void ShowOverlay()
    {
        if (_overlay == null) return;
        _speech?.Stop();
        _overlay.ShowOverlay();
    }

    private void HideOverlay()
    {
        _overlay?.HideOverlay();
    }

    private void Quit()
    {
        AppLog.Info("saindo");
        _lifetime.Cancel();
        _speech?.Dispose();
        _hotkey?.Dispose();
        if (_tray != null)
        {
            _tray.Visible = false;
            _tray.Dispose();
            _tray = null;
        }
        Shutdown();
    }

    // ------------------------------------------------------------- conversa

    private async System.Threading.Tasks.Task HandleAskAsync(string text)
    {
        if (string.IsNullOrWhiteSpace(text)) return;
        if (_busy)
        {
            _overlay?.Toast("Ainda estou respondendo — um instante.");
            return;
        }

        _busy = true;
        _overlay?.Thinking();
        var clock = Stopwatch.StartNew();
        BrainResult result;

        if (_brain == null)
        {
            result = new BrainResult
            {
                Ok = false,
                Answer = "Para eu responder, preciso do Python 3 e do atticus_brain.py. "
                         + "Instale o Python em https://python.org (marque “Add to PATH”) e abra o Atticus de novo.",
            };
        }
        else
        {
            try
            {
                result = await _brain.AskAsync(text, _lifetime.Token);
            }
            catch (Exception ex)
            {
                AppLog.Error("App.HandleAskAsync", ex);
                result = new BrainResult { Ok = false, Answer = "Deu um erro ao processar sua pergunta. Veja o log do Atticus para detalhes." };
            }
        }

        _overlay?.Answer(string.IsNullOrWhiteSpace(result.Answer) ? "…" : result.Answer);
        _overlay?.Finished();

        if (_settings.Voice.Speak && result.Ok)
            _speech?.Speak(string.IsNullOrWhiteSpace(result.Speak) ? result.Answer : result.Speak);

        AppLog.Info($"ask: {text.Length} chars, {clock.ElapsedMilliseconds} ms, fonte={result.Source}, ok={result.Ok}");
        _busy = false;
    }

    private async void HandleMic()
    {
        if (!SpeechService.HasRecognizer)
        {
            _overlay?.Toast("Voz não instalada. Ative em Configurações › Hora e Idioma › Fala e tente de novo.");
            return;
        }

        if (_busy)
        {
            _overlay?.Toast("Espere a resposta atual terminar.");
            return;
        }

        _overlay?.Toast("Ouvindo… fale agora.");
        _speech?.Stop();
        var text = await System.Threading.Tasks.Task.Run(() => _speech?.ListenOnce(TimeSpan.FromSeconds(8)));
        if (string.IsNullOrWhiteSpace(text))
        {
            _overlay?.Toast("Não entendi. Clique no microfone e tente de novo.");
            return;
        }

        _overlay?.Toast("Você disse: " + text);
        await HandleAskAsync(text);
    }

    private void CopyToClipboard(string text)
    {
        try
        {
            System.Windows.Clipboard.SetText(text);
            _overlay?.Toast("Copiado.");
        }
        catch (Exception ex)
        {
            AppLog.Error("CopyToClipboard", ex);
        }
    }

    protected override void OnExit(ExitEventArgs e)
    {
        try
        {
            _lifetime.Cancel();
            _lifetime.Dispose();
            _speech?.Dispose();
            _hotkey?.Dispose();
            if (_tray != null)
            {
                _tray.Visible = false;
                _tray.Dispose();
                _tray = null;
            }
            if (_singleInstance != null)
            {
                _singleInstance.ReleaseMutex();
                _singleInstance.Dispose();
                _singleInstance = null;
            }
        }
        catch { }
        base.OnExit(e);
    }
}
