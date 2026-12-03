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

## Automação de mouse (2026-12-03, PUBLICADO)

- Novas funções em `atticus_brain.py` via ctypes `SendInput` (user32.dll):
  - `get_cursor_pos()`, `mouse_move(x, y)`, `mouse_click(x, y, button, clicks)`, `mouse_drag(x1,y1,x2,y2,button)`, `mouse_scroll(clicks)`
  - `draw_ball_in_paint()`: abre o Paint e tenta desenhar uma bola (círculo) com a ferramenta Elipse + SHIFT
- Comandos reconhecidos pelo `handle()`:
  - "posição do mouse", "mova o mouse para X,Y", "clique" / "clique duplo" / "clique direito X,Y", "arraste de X1,Y1 para X2,Y2", "roda do mouse N", "desenhe uma bola no paint"
- HELP_TEXT atualizado com exemplos de mouse.
- Bug corrigido: índices de grupo no regex de "mova o mouse" (grupo 3/4, não 2/3).
- Validação: `python atticus_brain.py --selftest` = 8/8 OK; parsing dos comandos OK; `dotnet publish -c Release -r win-x64` = 0 erros.
- Teste E2E: "desenhe uma bola no paint" → `ask: 25 chars, 4945 ms, fonte=local, ok=True`. Paint aberto + automação executada.
- Instalado em `%LOCALAPPDATA%\Atticus\App\` e em execução.

## Auditoria de segurança (2026-12-03, Modo 1 → Modo 3 aplicado, PUBLICADO)

- Escopo: `app/` (WPF/C#) + `atticus_brain.py` + `Instalar.ps1` + `AUDITORIA.md` existente.
- Correções aplicadas, verificadas e publicadas em jonatadev-br/atticus-windows:
  1. DPAPI (`ProtectedData`, CurrentUser) para `apiKey` em `settings.json` — `AppSettings.cs` criptografa ao salvar, descriptografa ao carregar; `atticus_brain.py` descriptografa via ctypes `CryptUnprotectData` (mesmo usuário).
  2. `safe_math`: limite de 200 chars + timeout de 8s (`call_with_timeout`).
  3. Erros ao usuário genéricos (sem `ex.Message`/stack trace) em `BrainClient.cs`, `App.xaml.cs`, `atticus_brain.py`.
  4. `atticus.py` legado: aviso no header (não usado no Windows, contém POSTHOG_KEY inativo).
  5. Documentado no README.md: se LLM configurado, últimas 6 trocas + memória vão para o provedor terceiro.
  6. `app/Speech.cs`: `SpeechService` de `internal` para `public` (necessário para compilar no clone).
  7. `app/App.xaml.cs`: `!_speech.HasRecognizer` → `!SpeechService.HasRecognizer` (propriedade estática no clone).
  8. `Instalar.ps1`: caracteres acentuados removidos (PowerShell 5.1 não parseia UTF-8 sem BOM).
- Validação: `python atticus_brain.py --selftest` = 8/8 OK; `dotnet publish -c Release -r win-x64` = 0 erros.
- Instalado em `%LOCALAPPDATA%\Atticus\App\` e em execução.
- Risco geral: BAIXO (conforme `AUDITORIA.md` atualizado).

## E2E realizado (2026-12-03)

- Atalho `Ctrl+Alt+Espaço` abriu o overlay (script em `C:\Users\Acer\AppData\Local\Temp\zyvo\e2e_hotkey.ps1`).
- Pergunta "que horas são" digitada via SendKeys e enviada com Enter (script `e2e_type.ps1`).
- Resultado: `ask: 14 chars, 1585 ms, fonte=local, ok=True` em `app.log`.
- TTS ativo: "voz: Microsoft Maria Desktop".
- Overlay escondeu após a resposta (comportamento normal).
- E2E aprovado: hotkey → pergunta → resposta + TTS funcionando ponta a ponta.
- E2E automação de mouse: "desenhe uma bola no paint" → `ask: 25 chars, 4945 ms, fonte=local, ok=True`.

## Próximos passos

- `tests/test_brain.py` — testes unitários do cérebro Python.

## Ambiente

- Jonatã (pt-BR). Windows 10 19044, .NET 8.0.428, Python 3.15.2
  (`C:\Users\Acer\AppData\Local\Python\bin\python.exe`).
- Sem reconhecedor de fala SAPI (só TTS pt-BR). STT via WinRT funciona.
- HDD mecânico (boot lento).
- Bash do zyvo é Git Bash: usar `powershell.exe -NoProfile -Command "..."` para cmdlets.

## Ambiente

- Jonatã (pt-BR). Windows 10 19044, .NET 8.0.428, Python 3.15.2
  (`C:\Users\Acer\AppData\Local\Python\bin\python.exe`).
- Sem reconhecedor de fala SAPI (só TTS pt-BR). STT via WinRT funciona.
- HDD mecânico (boot lento).
- Bash do zyvo é Git Bash: usar `powershell.exe -NoProfile -Command "..."` para cmdlets.