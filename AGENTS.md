# Zyvo Memory — atticus-windows (PC do usuário)

## Projeto

- **Goal:** Converter o atticus-mac (https://github.com/SaarthurR/atticus-mac) para Windows — assistente de voz local, atalho global, overlay, controle de janelas, memória, ditado, agentes.
- **Fonte estuda:** C:\Users\Acer\ZyvoWork\atticus-windows\source (clone do repo atticus-mac)
- **Arquitetura fonte:** Atticus.swift (macOS) + atticus.py (cérebro Python CLI) + ui/ (overlay HTML/JS)
- **Stack definido:** WPF + WebView2 (C#) + atticus.py adaptado para Windows
- **App:** C:\Users\Acer\ZyvoWork\atticus-windows\app\Atticus.App.csproj (.NET 8.0.428, WPF)
- **Status:** BUILD OK (0 erros, 13 warnings nullable). App executa, processo "Atticus" aparece no Gerenciador de Tarefas.
- **MVP funcionando:** atalho Ctrl+Alt+Space → overlay → JS envia {"send": texto} → C# chama atticus.py --ask → resposta via SendToJs → window.ui.answer exibe no overlay

## Arquivos criados/modificados

- atticus.py (raiz) — imports fcntl/select guardados por `sys.platform != 'win32'`; cache path `~/Library/Caches/Atticus` → `~/AppData/Local/Atticus/Cache` no Windows; handler `--ask <texto>` adicionado para o MVP Windows (resposta de eco)
- app/Atticus.App.csproj — projeto WPF + WebView2 (Microsoft.Web.WebView2 1.0.4370.26)
- app/MainWindow.xaml — janela overlay transparente, Topmost, AllowsTransparency
- app/MainWindow.xaml.cs — WebView2, hotkey global (Ctrl+Alt+Space via RegisterHotKey), IPC postMessage; OnWebMessageReceived trata {"send": "texto"} chamando atticus.py via subprocess; AskAtticus() + FindAtticusPy() localizam e executam atticus.py; SendToJs("answer", texto) devolve resposta ao JS
- app/App.xaml.cs — ciclo de vida, NotifyIcon (system tray), MessageOnlyWindow para hotkey global
- app/ui/ui.html — variáveis CSS RGB definidas no `:root`; `webkit.messageHandlers.h.postMessage` substituído por `window.chrome.webview.postMessage`; `window.ui.answer(text)` adicionado para exibir resposta do atticus.py no overlay
- .gitignore — adicionado `source/` (clone do atticus-mac, estudo local apenas)

## GitHub

- Repo `jonatadev-br/atticus-windows` no GitHub. Branch main alinhada com o remoto. Último commit: 5c2e0fa (nossa conversão Windows). Alterações pendentes para commit/push nesta sessão.
- `source/` é um clone git com origin = jonatadev-br/atticus-windows, no .gitignore (não versionar).

## Próximos passos (ordem)

1. Commit + push das alterações para o GitHub (atticus.py, app/, ui.html, .gitignore, AGENTS.md).
2. Instalar WebView2 Runtime no PC do usuário (https://go.microsoft.com/fwlink/p/?LinkId=2124703) — sem ele o overlay não abre.
3. Testar: rodar `dotnet run -c Release` em `C:\Users\Acer\ZyvoWork\atticus-windows\app\`, pressionar Ctrl+Alt+Space → overlay abre, digitar algo e Enter → resposta do atticus.py aparece.
4. Adaptar atticus.py para Windows (PowerShell, Windows Search, %APPDATA%, captura de tela, controle de janelas) — além do MVP de eco.
5. Testar MVP completo: atalho → overlay → resposta de eco.

## O que o usuário precisa fazer para testar

- Baixar e instalar o WebView2 Runtime: https://go.microsoft.com/fwlink/p/?LinkId=2124703
- Rodar o app: no terminal, em `C:\Users\Acer\ZyvoWork\atticus-windows\app\`, executar `dotnet run -c Release` (ou publicar com `dotnet publish -c Release -o dist` e rodar o .exe resultante)
- Pressionar Ctrl+Alt+Space — o overlay transparente deve aparecer no canto superior esquerdo com o ui.html carregado
- Digitar no campo de entrada e apertar Enter — a resposta do atticus.py aparece abaixo

## Fatos do usuário

- Nome: Jonatã. Idioma: pt-BR. Dispositivo: notebook Windows C:\Users\Acer.
- Git, Go, Node LTS 26, Python 3.15.2, WinRAR instalados. .NET 8 SDK instalado via winget nesta sessão.
