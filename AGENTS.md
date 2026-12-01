# Zyvo Memory — atticus-windows (PC do usuário)

## Projeto

- **Goal:** Converter o atticus-mac (https://github.com/SaarthurR/atticus-mac) para Windows — assistente de voz local, atalho global, overlay, controle de janelas, memória, ditado, agentes.
- **Fonte estuda:** C:\Users\Acer\ZyvoWork\atticus-windows\source (clone do repo atticus-mac)
- **Arquitetura fonte:** Atticus.swift (macOS) + atticus.py (cérebro Python CLI) + ui/ (overlay HTML/JS)
- **Stack definido:** WPF + WebView2 (C#) + atticus.py adaptado para Windows
- **App:** C:\Users\Acer\ZyvoWork\atticus-windows\app\Atticus.App.csproj (.NET 8.0.428, WPF)
- **Status:** BUILD OK (0 erros, 10 warnings nullable). App executa, processo "Atticus" aparece no Gerenciador de Tarefas. Janela overlay ainda não visível para o usuário (precisa de WebView2 Runtime + carregar ui.html).

## Arquivos criados no app/

- Atticus.App.csproj — projeto WPF + WebView2 (Microsoft.Web.WebView2 1.0.4370.26)
- MainWindow.xaml — janela overlay transparente, Topmost, AllowsTransparency
- MainWindow.xaml.cs — WebView2, hotkey global (Ctrl+Alt+Space via RegisterHotKey), IPC postMessage, posicionamento
- App.xaml.cs — ciclo de vida, NotifyIcon (system tray), MessageOnlyWindow para hotkey global
- ui/ — cópia dos arquivos HTML/JS/CSS do source (ui.html, settings.html, orbs.js, web.js, etc.)
- ui.html já adaptado: `window.chrome.webview.postMessage` + listener de `message` no lugar de `webkit.messageHandlers`

## GitHub — situação atual (verificado nesta sessão)

- Repo `jonatadev-br/atticus-windows` existe no GitHub mas tem APENAS o código fonte original do atticus-mac (macOS): Atticus.swift, atticus.py, ui/, build.sh, etc. = 1 commit.
- **A conversão para Windows (WPF app/) NÃO está no GitHub.** Está somente local em C:\Users\Acer\ZyvoWork\atticus-windows\app\
- `source/` é um clone git com origin = jonatadev-br/atticus-windows, working tree limpo, branch diverged (1 commit local vs 1 remoto).

## Próximos passos

1. Verificar se WebView2 Runtime está instalado no PC do usuário (senão, instalar)
2. Testar se o overlay abre com Ctrl+Alt+Space e carrega ui.html
3. Adaptar atticus.py para Windows (PowerShell, Windows Search, %APPDATA%)
4. Testar MVP: atalho → overlay → resposta de eco
5. Enviar o app/ (WPF) para o GitHub jonatadev-br/atticus-windows

## Fatos do usuário

- Nome: Jonatã. Idioma: pt-BR. Dispositivo: notebook Windows C:\Users\Acer.
- Git, Go, Node LTS 26, Python 3.15.2, WinRAR instalados. .NET 8 SDK instalado via winget nesta sessão.
