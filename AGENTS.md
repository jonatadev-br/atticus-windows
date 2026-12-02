# Zyvo Memory — atticus-windows (PC do usuário)

## Projeto

- **Goal:** Converter o atticus-mac (https://github.com/SaarthurR/atticus-mac) para Windows — assistente de voz local, atalho global, overlay, controle de janelas, memória, ditado, agentes.
- **Fonte estuda:** atticus-mac (macOS). Conversão: `app/` (WPF + WebView2, C#) + `atticus.py` adaptado para Windows + `atticus_windows.py` (entry point).
- **Stack:** WPF + WebView2 (C#) + atticus.py (Python) adaptado para Windows via `windows_compat.py`.
- **App:** `app/Atticus.App.csproj` (.NET 8.0, WPF, WebView2 1.0.4370.26)
- **Status:** BUILD OK (0 erros). App executa, processo "Atticus" aparece no Gerenciador de Tarefas.
- **MVP funcionando:** atalho Ctrl+Alt+Space → overlay → JS envia {"send": texto} → C# chama atticus.py --ask → resposta via SendToJs → window.ui.answer exibe no overlay

## Arquivos do app/ (WPF C#)

- `Atticus.App.csproj` — projeto WPF + WebView2
- `MainWindow.xaml` — janela overlay transparente, Topmost, AllowsTransparency
- `MainWindow.xaml.cs` — WebView2, hotkey global Ctrl+Alt+Space (RegisterHotKey), IPC postMessage; OnWebMessageReceived trata {"send": "texto"} chamando atticus.py via subprocess; AskAtticus() + FindAtticusPy() localizam e executam atticus.py; SendToJs("answer", texto) devolve resposta ao JS
- `App.xaml.cs` — ciclo de vida, NotifyIcon (system tray), MessageOnlyWindow para hotkey global
- `ui/` — cópia dos HTML/JS/CSS do source (ui.html, settings.html, orbs.js, web.js, etc.)

## Arquivos Python (cérebro, adaptados para Windows)

- `atticus.py` — cérebro (10.4K linhas). Adaptado: shebang `#!/usr/bin/env python3`, caminhos via `windows_compat.py`, imports `fcntl`/`select` guardados por `sys.platform != 'win32'`, handler `--ask <texto>` para MVP Windows.
- `windows_compat.py` — compatibilidade Windows/macOS: caminhos (%LOCALAPPDATA%/Atticus), locks (msvcrt/fcntl), `fchmod`, `Poller`, `win32_shell_open`.
- `atticus_windows.py` — entry point Windows; define `ATTICUS_PLATFORM=windows` e chama `atticus.main()`.
- `app/ui/ui.html` — variáveis CSS RGB definidas no `:root`; `webkit.messageHandlers.h.postMessage` substituído por `window.chrome.webview.postMessage`; `window.ui.answer(text)` adicionado para exibir resposta do atticus.py no overlay
- `.gitignore` — ignora `source/` (clone do atticus-mac, estudo local) e `__pycache__/`

## GitHub

- Repo `jonatadev-br/atticus-windows` no GitHub. Último commit remoto: 086197c (adaptação Windows). Alterações locais pendentes de push.

## Próximos passos (ordem)

1. Push das alterações locais para o GitHub (atticus.py, app/, ui.html, .gitignore, AGENTS.md + arquivos remotos windows_compat.py, atticus_windows.py).
2. Instalar WebView2 Runtime no PC do usuário (https://go.microsoft.com/fwlink/p/?LinkId=2124703) — sem ele o overlay não abre.
3. Testar: rodar `dotnet run -c Release` em `C:\Users\Acer\ZyvoWork\atticus-windows\app\`, pressionar Ctrl+Alt+Space → overlay abre, digitar algo e Enter → resposta do atticus.py aparece.
4. Adaptar atticus.py para Windows além do MVP de eco (PowerShell, Windows Search, %APPDATA%, captura de tela, controle de janelas).
5. Testar MVP completo: atalho → overlay → resposta de eco.

## O que o usuário precisa fazer para testar

- Baixar e instalar o WebView2 Runtime: https://go.microsoft.com/fwlink/p/?LinkId=2124703
- Rodar o app: no terminal, em `C:\Users\Acer\ZyvoWork\atticus-windows\app\`, executar `dotnet run -c Release`
- Pressionar Ctrl+Alt+Space — o overlay transparente deve aparecer no canto superior esquerdo com o ui.html carregado
- Digitar no campo de entrada e apertar Enter — a resposta do atticus.py aparece abaixo

## Fatos do usuário

- Nome: Jonatã. Idioma: pt-BR. Dispositivo: notebook Windows C:\Users\Acer.
- Git, Go, Node LTS 26, Python 3.15.2, WinRAR, .NET 8 SDK instalados.
- zyvo roda em Termux no Android (Redmi Note 11, sem root). Não pode buildar/testar no Windows diretamente.
