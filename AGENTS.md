# Zyvo Memory — atticus-windows (PC do usuário)

## Projeto

- **Goal:** Converter o atticus-mac (https://github.com/SaarthurR/atticus-mac) para Windows — assistente de voz local, atalho global, overlay, controle de janelas, memória, ditado, agentes.
- **Fonte estuda:** atticus-mac (macOS). Conversão: `app/` (WPF + WebView2, C#) + `atticus.py` adaptado para Windows + `atticus_windows.py` (entry point).
- **Stack:** WPF + WebView2 (C#) + atticus.py (Python) adaptado para Windows via `windows_compat.py`.
- **App:** `app/Atticus.App.csproj` (.NET 8.0, WPF, WebView2 1.0.4370.26)
- **Status:** Build OK no PC do usuário (0 erros, 10 warnings nullable). Processo "Atticus" aparece no Gerenciador de Tarefas. Overlay ainda não visível — precisa de WebView2 Runtime + carregar ui.html.

## Arquivos do app/ (WPF C#)

- `Atticus.App.csproj` — projeto WPF + WebView2
- `MainWindow.xaml` — janela overlay transparente, Topmost, AllowsTransparency
- `MainWindow.xaml.cs` — WebView2, hotkey global Ctrl+Alt+Space (RegisterHotKey), IPC postMessage, posicionamento
- `App.xaml.cs` — ciclo de vida, NotifyIcon (system tray), MessageOnlyWindow para hotkey global
- `ui/` — cópia dos HTML/JS/CSS do source (ui.html, settings.html, orbs.js, web.js, etc.)

## Arquivos Python (cérebro, adaptados para Windows)

- `atticus.py` — cérebro (10.4K linhas). Adaptado: shebang `#!/usr/bin/env python3`, caminhos via `windows_compat.py`, locks `fcntl` → `msvcrt`, `fchmod` shim, `select.poll` → `Poller`, rotinas (launchctl) guardadas com `IS_WINDOWS`.
- `windows_compat.py` — compatibilidade Windows/macOS: caminhos (%LOCALAPPDATA%/Atticus), locks (msvcrt/fcntl), `fchmod`, `Poller`, `win32_shell_open`.
- `atticus_windows.py` — entry point Windows; define `ATTICUS_PLATFORM=windows` e chama `atticus.main()`.

## GitHub — situação atual

- Repo `jonatadev-br/atticus-windows` existe no GitHub com:
  - Commit `5813e84`: porta inicial (fonte de estudo, sem código Windows)
  - Commit `5c2e0fa`: app Windows WPF + WebView2 adicionado
- **Este AGENTS.md e a adaptação Windows ainda NÃO foram pushados** — pendente commit + push.

## Próximos passos (PC do usuário, Windows)

1. Instalar WebView2 Runtime: https://aka.ms/webview2runtime
2. Build: `cd app && dotnet build -c Release` (.NET 8 SDK já instalado via winget)
3. Executar: `dotnet run` ou abrir `Atticus.App.csproj` no Visual Studio
4. Testar: `Ctrl+Alt+Space` → overlay deve abrir com ui.html
5. `atticus.py` roda com: `python atticus_windows.py` (ou `python atticus.py --selftest`)
6. Push do AGENTS.md + adaptações Windows para o GitHub

## Fatos do usuário

- Nome: Jonatã. Idioma: pt-BR. Dispositivo: notebook Windows C:\Users\Acer.
- Git, Go, Node LTS 26, Python 3.15.2, WinRAR, .NET 8 SDK instalados.
- zyvo roda em Termux no Android (Redmi Note 11, sem root). Não pode buildar/testar no Windows diretamente.
