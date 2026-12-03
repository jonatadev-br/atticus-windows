# HANDOFF — Atticus Windows (leia ANTES de mexer)

**Data:** 2026-12-03
**Objetivo:** entregar o Atticus-Windows funcionando (overlay por atalho, perguntas reais,
comandos do Windows, voz TTS, instalador) + auditoria de bugs/segurança.
**Usuário:** Jonatã (pt-BR). PC: notebook Windows 10 Home Single Language 10.0.19044,
.NET 8.0.428, Python 3.15.2 (real em `C:\Users\Acer\AppData\Local\Python\bin\python.exe`),
WebView2 Runtime 158.0.4370.45, GPU: Radeon R7 integrada + RX 540, HDD mecânico.

---

## 1. Onde o trabalho parou (ESTADO EXATO)

- Build Release: **OK, 0 erros** (`cd app && dotnet build -c Release -v q`).
- App inicia, bandeja criada, atalho global registrado, instância única ok.
- WebView2 carrega o HTML composto (201.269 bytes) e o log confirma:
  - `webview2.navigation ok`
  - `webview2.dom pronto`
  - `webview2 pronto: ui composta (201269 bytes)`
  - `mostrar overlay`
- **BUG ATUAL (bloqueante):** o overlay aparece como um retângulo **preto vazio**
  (520 x 120 px, posição 423,60). A captura de tela mostra apenas `#0E0E12`
  (fundo do `Border` do WPF) — ou seja, **o WebView2 não pinta nada**.
  O DOM executa (o handshake `ready`/`fit` funciona), então o problema é de
  **rasterização/composição**, não de carregamento.
- Altura 120 = `MinHeight`; provavelmente o JS enviou `fit` com altura colapsada
  (~118 px) durante o preload. Isso NÃO é o bug principal — o bug é o card invisível.

### O que já foi tentado no host C#
- Remover as flags `--disable-gpu --disable-gpu-compositing` (eram suspeitas de
  quebrar o compositor). Agora: `CoreWebView2Environment.CreateAsync(null, dataDir, null)`.
- Adicionados logs `NavigationCompleted` e `DOMContentLoaded`.
- Resultado: continua pintando nada.

---

## 2. Próximos passos técnicos (na ordem — retomar daqui)

### 2.1 Isolar o WebView2 com HTML mínimo (5 min)
Trocar temporariamente `ComposePage()` por:
```csharp
return "<!doctype html><html><body style='background:#123;color:#fff;font:40px sans-serif'>TESTE WEBVIEW2</body></html>";
```
Se aparecer o texto → problema é o HTML/JS/orbs (grande demais? `body` transparente?
estado inicial `folded/tiny`? `#card` com `opacity:0`?). Investigar nesse caminho.
Se continuar preto → problema é o render do WebView2 nesta máquina.

### 2.2 Se o problema for o render do WebView2
Testar em ordem (uma flag por vez, rebuild + restart):
1. `new CoreWebView2EnvironmentOptions("--disable-gpu-compositing")`
2. `"--use-angle=swiftshader"` (render por software)
3. `"--disable-features=msWebView2EnableDComp"` (DirectComposition off)
4. `"--in-process-gpu"`
5. Habilitar `AreDevToolsEnabled = true` temporariamente e abrir um segundo WebView2
   com `https://` ou um `chrome://gpu` equivalente para inspecionar o status do compositor.
6. Verificar `CoreWebView2Environment.GetAvailableBrowserVersionString()` e
   `Browser.CoreWebView2.Environment.BrowserVersionString` no log.
7. Checar log de crash do WebView2: `%LOCALAPPDATA%\Atticus\WebView2` e Event Viewer
   (`Get-WinEvent -LogName Application | ? Message -match 'WebView2'`).

### 2.3 Plano B (garantido) — UI nativa WPF
Se o WebView2 não pintar de jeito nenhum nesta máquina: reconstruir o overlay em
**XAML nativo** (TextBox de pergunta, TextBlock de resposta, botão microfone,
barra de status), mantendo `BrainClient`, `Speech`, `HotkeyWindow`, `App` e toda a
lógica. O visual do `ui.html` pode ser replicado depois. Entrega funcionando > HTML bonito.

> O usuário quer entrega pronta; não gastar mais de 3 rodadas na mesma hipótese.
> Se 2.2 falhar, ir DIRETO para 2.3.

---

## 3. Como testar (comandos exatos)

```powershell
# matar antes de rebuild (o .exe fica travado)
powershell.exe -NoProfile -Command "Get-Process Atticus -ErrorAction SilentlyContinue | Stop-Process -Force"

# build
powershell.exe -NoProfile -Command "Set-Location 'C:\Users\Acer\ZyvoWork\atticus-windows\app'; dotnet build -c Release -v q"

# rodar
powershell.exe -NoProfile -Command "Start-Process 'C:\Users\Acer\ZyvoWork\atticus-windows\app\bin\Release\net8.0-windows\Atticus.exe'"

# atalho Ctrl+Alt+Espaço (keybd_event; SendKeys não funciona)
powershell.exe -NoProfile -Command @"
Add-Type @'
using System;using System.Runtime.InteropServices;
public class K { [DllImport(\"user32.dll\")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra); }
'@
[K]::keybd_event(0x11,0,0,[UIntPtr]::Zero); [K]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [K]::keybd_event(0x20,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 120
[K]::keybd_event(0x20,0,2,[UIntPtr]::Zero); [K]::keybd_event(0x12,0,2,[UIntPtr]::Zero); [K]::keybd_event(0x11,0,2,[UIntPtr]::Zero)
"@

# screenshot (SEMPRE com -ExecutionPolicy Bypass — chamar & script.ps1 de dentro de -Command falha)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\Acer\AppData\Local\Temp\zyvo\shot.ps1" -Path "C:\Users\Acer\AppData\Local\Temp\zyvo\shot.png"

# logs
powershell.exe -NoProfile -Command "Get-Content 'C:\Users\Acer\AppData\Local\Atticus\app.log' -Tail 30"
```

### Dicas de diagnóstico já validadas
- `Get-Process` **não existe** no bash (Git Bash): sempre `powershell.exe -NoProfile -Command "..."`.
- Captura full-screen = `System.Windows.Forms.SystemInformation.VirtualScreen` + `CopyFromScreen`
  (script em `C:\Users\Acer\AppData\Local\Temp\zyvo\shot.ps1`).
- Para inspecionar pixel de um PNG: `[System.Drawing.Bitmap]::FromFile(...)` → `GetPixel`.
- Para ampliar região da tela: clonar rect + `DrawImage` com `NearestNeighbor` (usado para
  descobrir que o card está vazio).
- HWND/visibilidade: `EnumWindows` + `GetWindowText` + `GetWindowRect` + `IsWindowVisible`.
- `PrintWindow` **não captura** o conteúdo do WebView2 (sai preto) — usar `CopyFromScreen`.

---

## 4. O que está pronto e NÃO deve ser refeito

### Cérebro Python (`atticus_brain.py`, ~1000 linhas, só stdlib)
- Comandos: abrir/fechar app, abrir site, volume, brilho/mídia (ctypes), clipboard,
  bloquear tela, print (PIL → fallback PowerShell), clima (wttr.in), bateria,
  cálculo seguro (AST), hora/data, notas/lembretes simples, memória/histórico em
  `%LOCALAPPDATA%\Atticus\`.
- Conhecimento: LLM opcional (OpenAI/Anthropic/Gemini via settings.json) →
  fallback pollinations (lento ~49 s) → Wikipédia (IPv4 forçado, ~2,5 s) → DDG.
- `--ask "<texto>" --json`, `--selftest` ok.
- **IPv4 forçado:** patch de `socket.getaddrinfo` no Windows (IPv6 do provedor travava
  requisições); desligar com `ATTICUS_KEEP_IPV6=1`.
- Timeouts por `call_with_timeout` (LLM 20 s / fallback 16 s) — resposta nunca trava.
- Bug corrigido: access violation no clipboard (definir `argtypes` de
  `GlobalAlloc/GlobalLock/SetClipboardData`).

### Host C#
- `App.xaml.cs`: mutex de instância única, bandeja (mostrar/falar/autostart/config/
  pasta de dados/sair), autostart via `HKCU\...\Run`, `HandleAskAsync` assíncrono,
  `HandleMic` com mensagem clara quando não há reconhecedor.
- `MainWindow.xaml.cs`: WebView2 + injeção runtime de `tokens.css`/`orbs.js`
  (`/*TOKENS*/`, `/*ORBS*/`), whitelist de navegação, `OpenExternal` só http/https/mailto,
  limite de 20.000 chars no WebMessage, `SendToJs` (think/answer/finished/toast),
  Escape esconde, Alt+F4 esconde (vive na bandeja), `ApplyFit`.
- `BrainClient.cs`: Python por **stdin JSON** (sem injeção de args), descoberta de
  interpretador (prefere `C:\Users\Acer\AppData\Local\Python\bin\python.exe`).
- `Speech.cs`: SAPI TTS (voz "Microsoft Maria Desktop"), `HasRecognizer` +
  `ListenOnce` quando existir reconhecedor.
- `HotkeyWindow.cs`: `RegisterHotKey` em HWND_MESSAGE (Ctrl+Alt+Espaço, fallback Ctrl+Shift+Espaço).
- `AppSettings.cs`, `AppLog.cs` (`%LOCALAPPDATA%\Atticus\app.log`).
- `ui/AppIcon.ico` gerado de `docs/icon.png`.
- `ui/ui.html` patchado: `.a{white-space:pre-wrap}`, placeholder "Pergunte ao Atticus…",
  "Pensando…"/"Pronto", `toast()`, Escape → `post({close:true})`.

---

## 5. Pendências completas (TASK.md)

- [x] TASK.md + auditoria inicial
- [x] Cérebro Python
- [ ] Testes unitários (`tests/test_brain.py`)
- [x] Host C# reescrito
- [x] UI patchada (mas não renderiza — ver seção 2)
- [ ] Build + publish `dist/Atticus` (`dotnet publish -c Release -r win-x64 --self-contained false`)
- [ ] Teste E2E real (hotkey → pergunta → resposta + TTS)
- [ ] Voz: validar mensagem de mic indisponível
- [ ] `Instalar.ps1` (copia dist, atalho no Menu Iniciar/Desktop, autostart opcional), README Windows
- [ ] `AUDITORIA.md` (bugs + segurança)
- [ ] Commit + push em `jonatadev-br/atticus-windows`

---

## 6. Itens para a AUDITORIA (já mapeados)

- `atticus.py` original (10,4k linhas) ainda contém telemetria **PostHog**
  (`POSTHOG_KEY`) e rotas macOS — NÃO é usado pelo app novo (o cérebro é
  `atticus_brain.py`), mas deve ser removido/desativado para não vazar dados.
- `settings.json` guarda `apiKey` em texto puro em `%LOCALAPPDATA%\Atticus` (documentar;
  opcional DPAPI).
- Revisar: limite de mensagem (20k ok), whitelist de navegação (ok), `AreDevToolsEnabled=false`
  (ok), `OpenExternal` (ok), `--disable-features` de telemetria do WebView2 se necessário.
- Verificar se `ui/orbs.js` faz requests externos (CDN/fontes) — bloquear/offline se sim.

---

## 7. Fatos do ambiente (não redescobrir)

- Repo: `jonatadev-br/atticus-windows`, fonte local `C:\Users\Acer\ZyvoWork\atticus-windows`.
- `git fetch && git rebase origin/main` antes de push.
- PowerShell 5.1: sem `&&`/`||`; usar `;` e `$LASTEXITCODE`.
- HTML preview/download local: servir via `python -m http.server` (nunca `file://`).
- TTS pt-BR instalado: "Microsoft Maria Desktop"; **nenhum reconhecedor de fala**.
- Binários em `app\bin\Release\net8.0-windows\` (ui/ é copiada para o output).
