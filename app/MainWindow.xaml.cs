using System;
using System.Diagnostics;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Threading;

namespace Atticus.App;

/// <summary>
/// Overlay nativo WPF do Atticus no Windows.
/// Substitui o WebView2 por XAML puro para garantir renderização confiável.
/// </summary>
public partial class MainWindow : Window
{
    public event EventHandler<string>? AskRequested;
    public event EventHandler? MicRequested;
    public event EventHandler? HideRequested;
    public event EventHandler? QuitRequested;
    public event EventHandler<string>? CopyRequested;
    public event EventHandler<string>? LinkRequested;

    private bool _suppressHide;
    private bool _isThinking;

    // Animações criadas no code-behind
    private DoubleAnimation? _orbPulseOpacity;
    private DoubleAnimation? _orbPulseScale;
    private Storyboard? _orbThinkingStoryboard;

    public MainWindow()
    {
        InitializeComponent();
        Deactivated += OnDeactivated;
        SizeChanged += OnSizeChanged;
        Loaded += OnLoaded;
    }

    private void OnLoaded(object sender, RoutedEventArgs e)
    {
        // Aplicar DropShadowEffect no code-behind (evita XamlParseException no Style)
        var cardShadow = new DropShadowEffect
        {
            Color = ((SolidColorBrush)FindResource("BgBrush")).Color,
            Opacity = 0.35,
            BlurRadius = 24,
            ShadowDepth = 8,
            Direction = 270
        };
        MainCard.Effect = cardShadow;

        var orbShadow = new DropShadowEffect
        {
            Color = ((SolidColorBrush)FindResource("AccentBrush")).Color,
            Opacity = 0.4,
            BlurRadius = 16,
            ShadowDepth = 0
        };
        OrbBorder.Effect = orbShadow;

        CreateOrbAnimations();

        // Animação de entrada do card
        MainCard.Opacity = 0;
        CardTranslate.Y = 8;
        AnimateCardEnter();

        Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(() => InputBox.Focus()));
    }

    private void CreateOrbAnimations()
    {
        _orbPulseOpacity = new DoubleAnimation(0.4, 1, TimeSpan.FromMilliseconds(800))
        {
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut }
        };

        _orbPulseScale = new DoubleAnimation(0.95, 1.05, TimeSpan.FromMilliseconds(800))
        {
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut }
        };

        _orbThinkingStoryboard = new Storyboard();
        Storyboard.SetTarget(_orbPulseOpacity, OrbBorder);
        Storyboard.SetTargetProperty(_orbPulseOpacity, new PropertyPath(OpacityProperty));
        _orbThinkingStoryboard.Children.Add(_orbPulseOpacity);

        Storyboard.SetTarget(_orbPulseScale, OrbScale);
        Storyboard.SetTargetProperty(_orbPulseScale, new PropertyPath(ScaleTransform.ScaleXProperty));
        _orbThinkingStoryboard.Children.Add(_orbPulseScale);

        var pulseScaleY = new DoubleAnimation(0.95, 1.05, TimeSpan.FromMilliseconds(800))
        {
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut }
        };
        Storyboard.SetTarget(pulseScaleY, OrbScale);
        Storyboard.SetTargetProperty(pulseScaleY, new PropertyPath(ScaleTransform.ScaleYProperty));
        _orbThinkingStoryboard.Children.Add(pulseScaleY);

        var pulseInner = new DoubleAnimation(0.1, 0.3, TimeSpan.FromMilliseconds(800))
        {
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut }
        };
        Storyboard.SetTarget(pulseInner, OrbInner);
        Storyboard.SetTargetProperty(pulseInner, new PropertyPath(OpacityProperty));
        _orbThinkingStoryboard.Children.Add(pulseInner);
    }

    private void AnimateCardEnter()
    {
        var fadeIn = new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(200));
        var slideUp = new DoubleAnimation(8, 0, TimeSpan.FromMilliseconds(280))
        {
            EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut }
        };

        MainCard.BeginAnimation(OpacityProperty, fadeIn);
        CardTranslate.BeginAnimation(TranslateTransform.YProperty, slideUp);
    }

    public void PrepareForPreload()
    {
        Left = -20000;
        Top = -20000;
        Show();
    }

    public void ShowOverlay()
    {
        AppLog.Info("mostrar overlay");
        var area = SystemParameters.WorkArea;
        Left = area.Left + Math.Max(20, (area.Width - Width) / 2);
        Top = area.Top + 60;

        _suppressHide = true;
        Show();
        Activate();
        Topmost = true;
        InputBox.Focus();
        _suppressHide = false;
    }

    public void HideOverlay()
    {
        if (!IsVisible) return;
        AppLog.Info("esconder overlay");
        Hide();
    }

    private void OnDeactivated(object? sender, EventArgs e)
    {
        if (_suppressHide) return;
        if (IsVisible) HideRequested?.Invoke(this, EventArgs.Empty);
    }

    private void OnSizeChanged(object sender, SizeChangedEventArgs e)
    {
    }

    private void OnPreviewKeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if (e.Key == Key.Escape)
        {
            e.Handled = true;
            HideRequested?.Invoke(this, EventArgs.Empty);
        }
    }

    protected override void OnClosing(System.ComponentModel.CancelEventArgs e)
    {
        e.Cancel = true;
        HideRequested?.Invoke(this, EventArgs.Empty);
        base.OnClosing(e);
    }

    // ------------------------------------------------------------------ UI → Host

    private void InputBox_KeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if (e.Key == Key.Enter && !_isThinking)
        {
            e.Handled = true;
            SendQuestion();
        }
    }

    private void InputBox_TextChanged(object sender, TextChangedEventArgs e)
    {
        SendButton.IsEnabled = !string.IsNullOrWhiteSpace(InputBox.Text) && !_isThinking;
    }

    private void SendButton_Click(object sender, RoutedEventArgs e)
    {
        SendQuestion();
    }

    private void SendQuestion()
    {
        var text = InputBox.Text?.Trim();
        if (string.IsNullOrWhiteSpace(text) || _isThinking) return;

        AddUserMessage(text);
        InputBox.Clear();
        InputBox.Focus();

        AskRequested?.Invoke(this, text);
    }

    private void CloseButton_Click(object sender, RoutedEventArgs e)
    {
        HideRequested?.Invoke(this, EventArgs.Empty);
    }

    // ------------------------------------------------------------------ Host → UI

    public void Thinking()
    {
        _isThinking = true;
        SendButton.IsEnabled = false;
        InputBox.IsEnabled = false;
        StatusText.Text = "Pensando…";
        StatusText.Foreground = (SolidColorBrush)FindResource("OrangeBrush");

        _orbThinkingStoryboard?.Begin();

        ScrollToBottom();
    }

    public void Answer(string text)
    {
        if (string.IsNullOrWhiteSpace(text)) return;

        if (EmptyPlaceholder.Visibility == Visibility.Visible)
            EmptyPlaceholder.Visibility = Visibility.Collapsed;

        AddAssistantMessage(text);
        ScrollToBottom();
    }

    public void Finished()
    {
        _isThinking = false;
        SendButton.IsEnabled = !string.IsNullOrWhiteSpace(InputBox.Text);
        InputBox.IsEnabled = true;
        StatusText.Text = "Pronto";
        StatusText.Foreground = (SolidColorBrush)FindResource("FgMutedBrush");

        _orbThinkingStoryboard?.Stop();
        OrbScale.ScaleX = 1;
        OrbScale.ScaleY = 1;
        OrbBorder.Opacity = 1;
        OrbInner.Opacity = 0.2;

        InputBox.Focus();
        ScrollToBottom();
    }

    public void Toast(string message)
    {
        if (string.IsNullOrWhiteSpace(message)) return;

        var toast = new Border
        {
            Background = new SolidColorBrush(System.Windows.Media.Color.FromRgb(0x2A, 0x2A, 0x35)),
            BorderBrush = (SolidColorBrush)FindResource("BorderBrush"),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(8),
            Padding = new Thickness(12, 8, 12, 8),
            Margin = new Thickness(4, 4, 4, 4),
            Opacity = 0,
            HorizontalAlignment = System.Windows.HorizontalAlignment.Stretch
        };
        toast.Child = new TextBlock
        {
            Text = message,
            Foreground = (SolidColorBrush)FindResource("FgMutedBrush"),
            FontSize = 12,
            TextWrapping = TextWrapping.Wrap
        };

        ChatPanel.Children.Add(toast);

        var fadeIn = new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(200));
        toast.BeginAnimation(OpacityProperty, fadeIn);

        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(4) };
        timer.Tick += (_, _) =>
        {
            timer.Stop();
            var fadeOut = new DoubleAnimation(1, 0, TimeSpan.FromMilliseconds(300));
            fadeOut.Completed += (_, _) => ChatPanel.Children.Remove(toast);
            toast.BeginAnimation(OpacityProperty, fadeOut);
        };
        timer.Start();

        ScrollToBottom();
    }

    public void FocusInput()
    {
        Dispatcher.BeginInvoke(DispatcherPriority.Render, new Action(() => InputBox.Focus()));
    }

    public void ApplyFit(object fitData)
    {
        try
        {
            double height = 0, width = 0;
            if (fitData is JsonElement fitEl)
            {
                if (fitEl.ValueKind == JsonValueKind.Number)
                    height = fitEl.GetDouble();
                else if (fitEl.ValueKind == JsonValueKind.Array)
                {
                    var items = fitEl.EnumerateArray().ToArraySafe();
                    if (items.Length > 0 && items[0].ValueKind == JsonValueKind.Number) width = items[0].GetDouble();
                    if (items.Length > 1 && items[1].ValueKind == JsonValueKind.Number) height = items[1].GetDouble();
                }
            }

            if (width > 200)
                Width = Math.Min(Math.Max(width, MinWidth), SystemParameters.WorkArea.Width - 40);

            if (height > 60)
            {
                var max = SystemParameters.WorkArea.Height * 0.92;
                Height = Math.Min(Math.Max(height + 2, MinHeight), max);
            }
        }
        catch (Exception ex)
        {
            AppLog.Error("MainWindow.ApplyFit", ex);
        }
    }

    // ------------------------------------------------------------------ Helpers de UI

    private void AddUserMessage(string text)
    {
        if (EmptyPlaceholder.Visibility == Visibility.Visible)
            EmptyPlaceholder.Visibility = Visibility.Collapsed;

        var bubble = CreateMessageBubble(text, true);
        ChatPanel.Children.Add(bubble);
        AnimateIn(bubble);
    }

    private void AddAssistantMessage(string text)
    {
        var bubble = CreateMessageBubble(text, false);
        ChatPanel.Children.Add(bubble);
        AnimateIn(bubble);
    }

    private Border CreateMessageBubble(string text, bool isUser)
    {
        var userBrush = new SolidColorBrush(System.Windows.Media.Color.FromRgb(0x1A, 0x3A, 0x5C));
        var assistantBrush = new SolidColorBrush(System.Windows.Media.Color.FromRgb(0x1E, 0x1E, 0x28));
        var fgBrush = (SolidColorBrush)FindResource("FgBrush");

        var border = new Border
        {
            Background = isUser ? userBrush : assistantBrush,
            BorderBrush = (SolidColorBrush)FindResource("BorderBrush"),
            BorderThickness = new Thickness(0.5),
            CornerRadius = isUser ? new CornerRadius(16, 16, 4, 16) : new CornerRadius(16, 16, 16, 4),
            Padding = new Thickness(14, 10, 14, 10),
            Margin = new Thickness(isUser ? 40 : 4, 4, 4, 4),
            HorizontalAlignment = isUser ? System.Windows.HorizontalAlignment.Right : System.Windows.HorizontalAlignment.Left,
            MaxWidth = Width * 0.85,
            Opacity = 0,
            RenderTransformOrigin = new System.Windows.Point(0.5, 0.5)
        };
        border.RenderTransform = new TranslateTransform(0, 8);

        var tb = new TextBlock
        {
            Text = text,
            Foreground = fgBrush,
            FontSize = 13.5,
            LineHeight = 19,
            TextWrapping = TextWrapping.Wrap,
            FontFamily = new System.Windows.Media.FontFamily("Segoe UI, system-ui, sans-serif")
        };
        border.Child = tb;

        return border;
    }

    private void AnimateIn(FrameworkElement element)
    {
        var fadeIn = new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(200));
        var slideUp = new DoubleAnimation(8, 0, TimeSpan.FromMilliseconds(280))
        {
            EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut }
        };

        element.BeginAnimation(OpacityProperty, fadeIn);
        if (element.RenderTransform is TranslateTransform tt)
            tt.BeginAnimation(TranslateTransform.YProperty, slideUp);
    }

    private void ScrollToBottom()
    {
        Dispatcher.BeginInvoke(DispatcherPriority.Render, new Action(() =>
        {
            ChatScroll.ScrollToBottom();
        }));
    }

    public void OpenExternal(string? url)
    {
        if (string.IsNullOrWhiteSpace(url) || url.Length > 2000) return;
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri)) return;
        if (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps && uri.Scheme != "mailto") return;
        try
        {
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
        }
        catch (Exception ex)
        {
            AppLog.Error("MainWindow.OpenExternal", ex);
        }
    }
}

internal static class JsonElementExtensions
{
    public static JsonElement[] ToArraySafe(this System.Text.Json.JsonElement.ArrayEnumerator enumerator)
    {
        var list = new System.Collections.Generic.List<JsonElement>();
        while (enumerator.MoveNext())
            list.Add(enumerator.Current);
        return list.ToArray();
    }
}