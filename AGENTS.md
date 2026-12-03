# Zyvo Memory — atticus-windows (PC do usuário)

> **HANDOFF COMPLETO:** ler `NOTA-AGENTE.md` primeiro. Ele traz o estado exato,
> o bug bloqueante (WebView2 não pinta), as hipóteses e os comandos de teste.

## Projeto

- **Goal:** assistente de voz local para Windows (port do atticus-mac): atalho global,
  overlay, perguntas reais, comandos do Windows, TTS, memória.
- **Fonte local:** `C:\Users\Acer\ZyvoWork\atticus-windows` · repo `jonatadev-br/atticus-windows`.
- **Stack escolhida:** WPF + WebView2 (.NET 8, C#) em `app/` + cérebro Python
  separado (`atticus_brain.py`) chamado por **stdin JSON**.
- **Plano/registro:** `TASK.md`.

## Estado (2026-12-03)

- Build Release **OK (0 erros)**. App inicia, bandeja, atalho Ctrl+Alt+Espaço,
  instância única, autostart, TTS Maria — tudo funcionando.
- WebView2 carrega a UI (`navigation ok`, `dom pronto`) **mas não pinta nada**:
  card preto vazio 520x120. Bug de rasterização/composição.
  - Já removidas as flags `--disable-gpu --disable-gpu-compositing`.
  - Próximo teste: HTML mínimo para isolar; depois flags de compositor;
    se falhar, **plano B = UI nativa WPF** (ver NOTA-AGENTE.md §2).

## Arquivos-chave

- `atticus_brain.py` — cérebro completo (comandos PC, LLM opcional, Wikipédia/DDG,
  clima, bateria, cálculo, memória; IPv4 forçado; `--ask --json`, `--selftest`).
- `app/App.xaml.cs` — ciclo de vida, bandeja, autostart, `HandleAskAsync`, `HandleMic`.
- `app/MainWindow.xaml.cs` — WebView2, ComposePage (injeta tokens.css/orbs.js),
  segurança de navegação, IPC limitado a 20k, SendToJs.
- `app/BrainClient.cs` — descoberta de Python + stdin JSON.
- `app/Speech.cs` — SAPI TTS + ListenOnce (degrada com mensagem).
- `app/HotkeyWindow.cs` — RegisterHotKey em HWND_MESSAGE.
- `app/AppSettings.cs`, `app/AppLog.cs` — settings e log (`%LOCALAPPDATA%\Atticus`).
- `app/ui/ui.html` — patchado PT-BR/toast/Escape/pre-wrap; `ui/AppIcon.ico`.
- `tests/` — ainda não existe (`test_brain.py` pendente).

## Decisões

- Cérebro em Python separado; C# nunca executa HTML externo; navegação whitelist.
- Telemetria PostHog do `atticus.py` antigo deve ser desativada (item de auditoria).
- Conhecimento: LLM configurável > pollinations (lento) > Wikipédia (rápido, IPv4).

## Próximos passos

1. Resolver render do WebView2 (ou UI nativa WPF).
2. E2E real (hotkey → pergunta → resposta + TTS) com screenshot.
3. `tests/test_brain.py`, publish `dist/Atticus`, `Instalar.ps1`, README.
4. `AUDITORIA.md` (bugs + segurança).
5. Commit + push (`git fetch && git rebase origin/main` antes).

## Ambiente

- Jonatã (pt-BR). Windows 10 19044, .NET 8.0.428, Python 3.15.2
  (`C:\Users\Acer\AppData\Local\Python\bin\python.exe`), WebView2 158.
- Sem reconhecedor de fala (só TTS pt-BR). HDD mecânico (boot lento).
- Bash do zyvo é Git Bash: usar `powershell.exe -NoProfile -Command "..."` para cmdlets.
