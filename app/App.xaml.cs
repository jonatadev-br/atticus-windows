using System;
using System.IO;
using System.Drawing;
using System.Windows;
using System.Windows.Forms;
using System.Windows.Interop;

namespace Atticus.App;

/// <summary>
/// Ciclo de vida do Atticus no Windows:
/// - Ícone na bandeja do sistema (system tray)
/// - Atalho global Ctrl+Alt+Space para mostrar/ocultar o overlay
/// - Janela principal (overlay) criada mas escondida no início
/// </summary>
public partial class App : global::System.Windows.Application
{
    private NotifyIcon _trayIcon;
    private MainWindow _overlay;
    private bool _isOverlayVisible;

    protected override void OnStartup(global::System.Windows.StartupEventArgs e)
    {
        base.OnStartup(e);

        ShutdownMode = ShutdownMode.OnExplicitShutdown;

        _overlay = new MainWindow(() => ToggleOverlay());
        _overlay.Closed += (_, _) =>
        {
            _overlay = null;
            if (!_isOverlayVisible)
                Shutdown();
        };

        CreateTrayIcon();
        RegisterGlobalHotkey();
    }

    private void CreateTrayIcon()
    {
        _trayIcon = new NotifyIcon { Text = "Atticus", Visible = true };

        try
        {
            var iconPath = Path.Combine(AppContext.BaseDirectory, "ui", "AppIcon.ico");
            if (!File.Exists(iconPath))
                iconPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "ui", "AppIcon.ico");
            if (File.Exists(iconPath))
                _trayIcon.Icon = new Icon(iconPath);
        }
        catch { }

        var menu = new ContextMenuStrip();
        menu.Items.Add("Mostrar Atticus (Ctrl+Alt+Space)", null, (s, _) => ShowOverlay());
        menu.Items.Add("-");
        menu.Items.Add("Sair", null, (s, _) =>
        {
            _trayIcon.Visible = false;
            _trayIcon.Dispose();
            Shutdown();
        });
        _trayIcon.ContextMenuStrip = menu;
        _trayIcon.DoubleClick += (s, _) => ShowOverlay();
    }

    private void RegisterGlobalHotkey()
    {
        var msgWindow = new MessageOnlyWindow();
        msgWindow.HotkeyPressed += (s, _) => ToggleOverlay();
        // Mantém a referência viva (GC não coleta enquanto há evento inscrito)
        _hotkeyWindow = msgWindow;
    }

    private MessageOnlyWindow _hotkeyWindow;

    private void ToggleOverlay()
    {
        if (_overlay == null) return;

        if (!_isOverlayVisible)
            ShowOverlay();
        else
            HideOverlay();
    }

    private void ShowOverlay()
    {
        if (_overlay == null || _isOverlayVisible) return;
        _isOverlayVisible = true;
        _overlay.ShowOverlay();
    }

    private void HideOverlay()
    {
        _isOverlayVisible = false;
        _overlay?.HideOverlay();
    }

    protected override void OnExit(global::System.Windows.ExitEventArgs e)
    {
        if (_trayIcon != null)
        {
            _trayIcon.Visible = false;
            _trayIcon.Dispose();
        }
        base.OnExit(e);
    }
}

/// <summary>
/// Janela de mensagens oculta para registrar atalhos globais independentes da janela principal.
/// </summary>
internal class MessageOnlyWindow : IDisposable
{
    public event EventHandler HotkeyPressed;

    private const int WM_HOTKEY = 0x0312;
    private const uint MOD_CONTROL = 0x0002;
    private const uint MOD_ALT = 0x0001;
    private const uint VK_SPACE = 0x20;
    private const int HOTKEY_ID = 9002;

    private readonly IntPtr _hwnd;
    private readonly HwndSource _source;

    public MessageOnlyWindow()
    {
        var parms = new HwndSourceParameters("AtticusHotkey")
        {
            PositionX = 0,
            PositionY = 0,
            WindowStyle = 0,
            ParentWindow = new IntPtr(-3) // HWND_MESSAGE
        };

        _source = new HwndSource(parms);
        _hwnd = _source.Handle;
        _source.AddHook(WndProc);

        RegisterHotKey(_hwnd, HOTKEY_ID, MOD_CONTROL | MOD_ALT, VK_SPACE);
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WM_HOTKEY && wParam.ToInt32() == HOTKEY_ID)
        {
            HotkeyPressed?.Invoke(this, EventArgs.Empty);
            handled = true;
        }
        return IntPtr.Zero;
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

    public void Dispose()
    {
        UnregisterHotKey(_hwnd, HOTKEY_ID);
        _source?.Dispose();
    }
}
