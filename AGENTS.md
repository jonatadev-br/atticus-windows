# Zyvo Memory — atticus-windows (PC do usuário)

> **HANDOFF COMPLETO:** ler `NOTA-AGENTE.md` primeiro.

## Projeto

- **Goal:** assistente de voz local para Windows (port do atticus-mac): atalho global,
  overlay, perguntas reais, comandos do Windows, TTS, memória.
- **Fonte local:** `C:\Users\Acer\ZyvoWork\atticus-windows` · repo `jonatadev-br/atticus-windows`.
- **Stack:** WPF nativo (sem WebView2) + cérebro Python separado
  (`atticus_brain.py`) chamado por **stdin JSON**.
- **Plano/registro:** `TASK.md`.

## Estado (2026-12-03)

- Build Release **OK (0 erros)**. App inicia, bandeja, atalho Ctrl+Alt+Espaço,
  instância única, autostart, TTS Maria — tudo funcionando.
- **WebView2 substituído por UI nativa WPF** — bug de renderização preta resolvido.
- **Microfone (STT WinRT)** — `SpeechService` usa `Windows.Media.SpeechRecognition`
  (WinRT). Testado isoladamente: funciona. No app, logs de depuração não aparecem
  (possível problema de contexto de thread do WPF com WinRT). Verificar se
  `_recognizerReady` fica true após `CompileConstraintsAsync()`.
- Build publicado em `dist/Atticus/`.

## Arquivos-chave

- `atticus_brain.py` — cérebro completo (comandos PC, LLM opcional, Wikipédia/DDG,
  clima, bateria, cálculo, memória; IPv4 forçado; `--ask --json`, `--selftest`).
- `app/App.xaml.cs` — ciclo de vida, bandeja, autostart, `HandleAskAsync`, `HandleMic`.
- `app/MainWindow.xaml.cs` — UI nativa WPF, eventos de overlay.
- `app/BrainClient.cs` — descoberta de Python + stdin JSON.
- `app/Speech.cs` — SAPI TTS + WinRT SpeechRecognition (STT pt-BR).
- `app/HotkeyWindow.cs` — RegisterHotKey em HWND_MESSAGE.
- `app/AppSettings.cs`, `app/AppLog.cs` — settings e log.
- `app/ui/AppIcon.ico` — ícone do app.
- `Instalar.ps1` — instalador com atalhos e autostart.
- `AUDITORIA.md` — auditoria de segurança.
- `README.md` — documentação do usuário.

## Decisões

- Cérebro em Python separado; C# nunca executa HTML externo.
- Telemetria PostHog do `attic.py` antigo NÃO usada no Windows.
- WebView2 removido após falha persistente de renderização em Radeon R7/RX540.
- STT via WinRT (`Windows.Media.SpeechRecognition`) — funciona com pacote
  `Language.Speech~~~pt-BR` já instalado no Windows.

## Auditoria de segurança (2026-12-03, Modo 1 → Modo 3 aplicado)

- Escopo: `app/` (WPF/C#) + `atticus_brain.py` + `Instalar.ps1` + `AUDITORIA.md` existente.
- Correções aplicadas e verificadas:
  1. DPAPI (`ProtectedData`, CurrentUser) para `apiKey` em `settings.json` — `AppSettings.cs` criptografa ao salvar, descriptografa ao carregar; `atticus_brain.py` descriptografa via ctypes `CryptUnprotectData` (mesmo usuário).
  2. `safe_math`: limite de 200 chars + timeout de 8s (`call_with_timeout`).
  3. Erros ao usuário genéricos (sem `ex.Message`/stack trace) em `BrainClient.cs`, `App.xaml.cs`, `atticus_brain.py`.
  4. `atticus.py` legado: aviso no header (não usado no Windows, contém POSTHOG_KEY inativo).
  5. Documentado no README.md: se LLM configurado, últimas 6 trocas + memória vão para o provedor terceiro.
- Validação: `atticus_brain.py --selftest` = 8/8 OK; `dotnet build -c Release` = 0 erros (5 warnings pré-existentes).
- Risco geral: BAIXO (conforme `AUDITORIA.md` atualizado).

## Próximos passos

- `tests/test_brain.py` — testes unitários do cérebro Python.
- E2E real: hotkey → digitar pergunta → resposta + TTS + screenshot.
- Commit + push (`git fetch && git rebase origin/main` antes) — BLOQUEADO: pasta local não é clone do GitHub (sem .git). Clonar `jonatadev-br/atticus-windows` primeiro.

## Ambiente

- Jonatã (pt-BR). Windows 10 19044, .NET 8.0.428, Python 3.15.2
  (`C:\Users\Acer\AppData\Local\Python\bin\python.exe`).
- Sem reconhecedor de fala SAPI (só TTS pt-BR). STT via WinRT funciona.
- HDD mecânico (boot lento).
- Bash do zyvo é Git Bash: usar `powershell.exe -NoProfile -Command "..."` para cmdlets.