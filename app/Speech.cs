using System;
using System.Linq;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Threading.Tasks;

namespace Atticus.App;

/// <summary>
/// Voz do Atticus no Windows: fala respostas (SAPI) e, quando o Windows tem um
/// pacote de idioma de FALA instalado, ouve uma frase do microfone.
/// </summary>
internal sealed class SpeechService : IDisposable
{
    private readonly object _gate = new();
    private SpeechSynthesizer? _synth;
    private bool _canSpeak;

    public SpeechService()
    {
        try
        {
            _synth = new SpeechSynthesizer();
            var voice = _synth.GetInstalledVoices()
                .FirstOrDefault(v => v.Enabled && v.VoiceInfo.Culture.Name.StartsWith("pt", StringComparison.OrdinalIgnoreCase))
                ?? _synth.GetInstalledVoices().FirstOrDefault(v => v.Enabled);

            if (voice != null)
            {
                _synth.SelectVoice(voice.VoiceInfo.Name);
                _canSpeak = true;
            }

            _synth.Rate = 1;
            _synth.Volume = 95;
            AppLog.Info("voz: " + (voice?.VoiceInfo.Name ?? "nenhuma voz instalada"));
        }
        catch (Exception ex)
        {
            AppLog.Error("SpeechService.ctor", ex);
            _synth = null;
            _canSpeak = false;
        }
    }

    public bool CanSpeak => _canSpeak;

    public void Speak(string text)
    {
        if (!_canSpeak || string.IsNullOrWhiteSpace(text) || _synth == null)
            return;

        text = text.Length > 600 ? text[..600] : text;
        Task.Run(() =>
        {
            try
            {
                lock (_gate)
                {
                    _synth.SpeakAsyncCancelAll();
                    _synth.SpeakAsync(text);
                }
            }
            catch (Exception ex)
            {
                AppLog.Error("SpeechService.Speak", ex);
            }
        });
    }

    public void Stop()
    {
        try
        {
            lock (_gate) _synth?.SpeakAsyncCancelAll();
        }
        catch { }
    }

    public static bool HasRecognizer
    {
        get
        {
            try
            {
                return SpeechRecognitionEngine.InstalledRecognizers().Count > 0;
            }
            catch
            {
                return false;
            }
        }
    }

    /// <summary>Ouve uma frase (bloqueante, chame em Task.Run). Devolve null se não entendeu.</summary>
    public string? ListenOnce(TimeSpan timeout)
    {
        if (!HasRecognizer)
            return null;

        try
        {
            var cultures = SpeechRecognitionEngine.InstalledRecognizers();
            var culture = cultures.FirstOrDefault(c => c.Culture.Name.StartsWith("pt", StringComparison.OrdinalIgnoreCase))
                          ?? cultures[0];

            using var engine = new SpeechRecognitionEngine(culture.Culture);
            engine.LoadGrammar(new DictationGrammar());
            engine.SetInputToDefaultAudioDevice();
            var result = engine.Recognize(timeout);
            return result?.Text?.Trim();
        }
        catch (Exception ex)
        {
            AppLog.Error("SpeechService.ListenOnce", ex);
            return null;
        }
    }

    public void Dispose()
    {
        try
        {
            lock (_gate)
            {
                _synth?.SpeakAsyncCancelAll();
                _synth?.Dispose();
            }
        }
        catch { }
        _synth = null;
        _canSpeak = false;
    }
}
