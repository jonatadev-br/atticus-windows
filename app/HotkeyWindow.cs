using System;
using System.Runtime.InteropServices;
using System.Windows.Interop;

namespace Atticus.App;

/// <summary>
/// Janela invisível que só recebe WM_HOTKEY — o atalho global não depende de
/// nenhuma janela visível nem de foco.
/// </summary>
internal sealed class HotkeyWindow : IDisposable
{
    private const int WmHotkey = 0x0312;
    private const uint ModAlt = 0x0001;
    private const uint ModControl = 0x0002;
    private const uint ModShift = 0x0004;
    private const uint VkSpace = 0x20;
    private const int HotkeyId = 0xA771;

    [DllImport("user32.dll")]
    private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

    [DllImport("user32.dll")]
    private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

    private readonly HwndSource _source;
    private bool _registered;

    public event EventHandler? Pressed;

    public bool IsRegistered => _registered;
    public string RegisteredCombo { get; private set; } = "";

    public HotkeyWindow()
    {
        var parameters = new HwndSourceParameters("AtticusHotkey")
        {
            PositionX = 0,
            PositionY = 0,
            WindowStyle = 0,
            ParentWindow = new IntPtr(-3), // HWND_MESSAGE
        };

        _source = new HwndSource(parameters);
        _source.AddHook(WndProc);

        // Preferência: Ctrl+Alt+Espaço. Se outro app já tomou, tenta Ctrl+Shift+Espaço.
        if (TryRegister(ModControl | ModAlt, "Ctrl+Alt+Espaço"))
            return;
        if (TryRegister(ModControl | ModShift, "Ctrl+Shift+Espaço"))
            return;

        AppLog.Warn("atalho global não pôde ser registrado; use o ícone da bandeja");
    }

    private bool TryRegister(uint modifiers, string label)
    {
        _registered = RegisterHotKey(_source.Handle, HotkeyId, modifiers, VkSpace);
        if (_registered)
        {
            RegisteredCombo = label;
            AppLog.Info("atalho registrado: " + label);
        }
        return _registered;
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WmHotkey && wParam.ToInt32() == HotkeyId)
        {
            handled = true;
            Pressed?.Invoke(this, EventArgs.Empty);
        }
        return IntPtr.Zero;
    }

    public void Dispose()
    {
        if (_registered)
        {
            try { UnregisterHotKey(_source.Handle, HotkeyId); } catch { }
            _registered = false;
        }
        _source.RemoveHook(WndProc);
        _source.Dispose();
    }
}
