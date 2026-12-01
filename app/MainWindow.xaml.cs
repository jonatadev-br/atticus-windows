using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using Microsoft.Web.WebView2.Core;

namespace Atticus.App;

/// <summary>
/// Overlay do Atticus: janela transparente, sempre no topo, com WebView2 hospedando ui.html.
/// Aparece com o atalho global Ctrl+Alt+Space, some quando o usuário clica fora.
/// </summary>
public partial class MainWindow : Window
{
    // P/Invoke: atalho global
    [DllImport("user32.dll")]
    private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

    [DllImport("user32.dll")]
    private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    private const int HOTKEY_ID = 9001;
    private const uint MOD_ALT = 0x0001;
    private const uint MOD_CONTROL = 0x0002;
    private const uint VK_SPACE = 0x20;
    private const int WM_HOTKEY = 0x0312;

    private readonly Action _onHotkey;
    private HwndSource _hwndSource;
    private bool _isShown;

    public MainWindow(Action onHotkey)
    {
        _onHotkey = onHotkey;
        InitializeComponent();
        Loaded += OnLoaded;
        Deactivated += OnDeactivated;
    }

    private async void OnLoaded(object sender, RoutedEventArgs e)
    {
        // Registra atalho global no handle da janela
        _hwndSource = PresentationSource.FromVisual(this) as HwndSource;
        _hwndSource?.AddHook(WndProc);

        var mod = MOD_CONTROL | MOD_ALT;
        if (!RegisterHotKey(_hwndSource.Handle, HOTKEY_ID, mod, VK_SPACE))
        {
            // Falhou: tenta alternativo (só CTRL + Space)
            RegisterHotKey(_hwndSource.Handle, HOTKEY_ID, MOD_CONTROL, VK_SPACE);
        }

        // Inicializa WebView2
        await Browser.EnsureCoreWebView2Async();

        var uiPath = Path.Combine(AppContext.BaseDirectory, "ui", "ui.html");
        if (!File.Exists(uiPath))
        {
            // Fallback: tenta no diretório de execução
            uiPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "ui", "ui.html");
        }
        Browser.CoreWebView2.Navigate(new Uri(uiPath).ToString());

        Browser.CoreWebView2.WebMessageReceived += OnWebMessageReceived;

        // Posiciona no canto superior esquerdo da tela principal
        PositionAtTopLeft();
    }

    private void OnWebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        try
        {
            var json = e.TryGetWebMessageAsString();
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;

            if (root.TryGetProperty("method", out var methodEl))
            {
                var method = methodEl.GetString();
                var args = root.TryGetProperty("args", out var argsEl)
                    ? argsEl.EnumerateArray().Select(a => JsonSerializer.Deserialize<object>(a.GetRawText())).ToArray()
                    : Array.Empty<object>();

                Dispatcher.Invoke(() =>
                {
                    switch (method)
                    {
                        case "hide":
                            HideOverlay();
                            break;
                        case "position":
                            // { x, y, w, h }
                            break;
                    }
                });
            }
        }
        catch
        {
            // Ignora mensagens malformadas
        }
    }

    // Envia uma mensagem do lado nativo para o JS (ex.: chamar window.ui.metodo)
    public void SendToJs(string method, params object[] args)
    {
        if (Browser.CoreWebView2 == null) return;
        var msg = JsonSerializer.Serialize(new { method, args });
        Browser.CoreWebView2.PostWebMessageAsString(msg);
    }

    public void ShowOverlay()
    {
        if (_isShown) return;
        _isShown = true;
        PositionAtTopLeft();
        Show();
        Activate();
        Browser.Focus();
    }

    public void HideOverlay()
    {
        if (!_isShown) return;
        _isShown = false;
        Hide();
    }

    private void PositionAtTopLeft()
    {
        // Margem pequena do topo e da esquerda
        Left = 40;
        Top = 40;
        Width = 560;
        Height = 700;
    }

    private void OnDeactivated(object sender, EventArgs e)
    {
        // Quando o usuário clica fora, esconde o overlay (como no macOS)
        HideOverlay();
    }

    private void OnSizeChanged(object sender, SizeChangedEventArgs e)
    {
        // Notifica o JS sobre o novo tamanho (útil para o overlay se adaptar)
        SendToJs("resize", e.NewSize.Width, e.NewSize.Height);
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WM_HOTKEY && wParam.ToInt32() == HOTKEY_ID)
        {
            _onHotkey?.Invoke();
            handled = true;
        }
        return IntPtr.Zero;
    }

    protected override void OnSourceInitialized(EventArgs e)
    {
        base.OnSourceInitialized(e);
        // Remove da barra de tarefas e mostra como tool window
        var hwnd = new WindowInteropHelper(this).Handle;
        _hwndSource = HwndSource.FromHwnd(hwnd);
        _hwndSource?.AddHook(WndProc);
    }

    protected override void OnClosed(EventArgs e)
    {
        _hwndSource?.RemoveHook(WndProc);
        UnregisterHotKey(_hwndSource?.Handle ?? IntPtr.Zero, HOTKEY_ID);
        base.OnClosed(e);
    }
}
