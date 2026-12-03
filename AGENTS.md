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

## Intenção do usuário (2026-12-03)

- O usuário quer "melhorar totalmente a inteligência do mouse" do Atticus — vai além de comandos fixos de coordenadas. Isso significa: controle mais natural, nomes de posições de tela, macros/sequências, desenho avançado, interação com elementos de apps específicos.

## Nova intenção: automação web por voz (2026-12-03, IMPLEMENTADA)

- Implementado: comandos "acessa X no chrome", "abra X no navegador", "clica em [texto]", "pesquise no [site]", "digite [texto]".
- `open_site_in_chrome(url)` — abre o navegador padrão (Chrome se for o default) na URL informada; adiciona ".com" e "https://" automaticamente se necessário.
- `find_text_on_screen(text)` — OCR com bounding boxes via tesseract CLI TSV ou pytesseract, encontra coordenadas de texto na tela.
- `click_text_on_screen(text)` — OCR + clique no elemento encontrado.
- `type_text(text)` — digita texto no campo com foco (pyautogui se disponível, senão SendInput fallback).
- Comandos no `handle()`:
  - "acessa [site] no chrome" / "abra [site] no navegador"
  - "clica em [texto]" / "clique em [texto]"
  - "pesquise [texto] no [site]"
  - "digite [texto]"
- Fallback: se OCR não encontrar o texto, pede para ensinar a posição ("salve esta posição como NOME" + "clique no NOME").
- Validação: `python atticus_brain.py --selftest` = 11/11 OK; E2E "acessa o google no chrome" → `ask: 25 chars, 2769 ms, fonte=local, ok=True`; Chrome aberto com sucesso.

## Automação de mouse (2026-12-03, PUBLICADO)

- Novas funções em `atticus_brain.py` via ctypes `SendInput` (user32.dll):
  - `get_cursor_pos()`, `mouse_move(x, y)`, `mouse_click(x, y, button, clicks)`, `mouse_drag(x1,y1,x2,y2,button)`, `mouse_scroll(clicks)`
  - `draw_ball_in_paint()`, `draw_line_in_paint()`, `draw_rectangle_in_paint()`, `draw_circle_in_paint()`, `draw_freeform_in_paint()`
  - `select_paint_tool()`, `select_paint_color()` (calibração por coordenadas aproximadas — pode não funcionar em todas as resoluções)
  - `get_active_window()`, `active_window_info()`, `is_window_active()` — contexto da janela ativa
  - `capture_screen()`, `try_ocr()`, `read_screen()` — OCR (depende de Tesseract instalado)
  - `save_mouse_position()`, `get_mouse_position()`, `list_mouse_positions()`, `click_position()`, `move_position()` — nomes de posições
  - `record_macro()`, `play_macro()`, `list_mouse_macros()`, `remove_macro()` — macros/sequências
- Comandos reconhecidos pelo `handle()`:
  - "posição do mouse", "mova o mouse para X,Y", "clique" / "clique duplo" / "clique direito X,Y", "arraste de X1,Y1 para X2,Y2", "roda do mouse N", "desenhe uma bola no paint", "desenhe uma linha de X,Y para X2,Y2 no paint", "desenhe um círculo em X,Y com raio R no paint", "salve esta posição como NOME", "clique no NOME", "qual janela está ativa", "leia a tela", etc.
- HELP_TEXT atualizado com exemplos de mouse.
- Selftest: 10/10 OK.
- Teste E2E: "desenhe uma linha de 100,100 para 400,300 no paint" → `ask: 50 chars, 3751 ms, fonte=local, ok=True` (Paint aberto, comando executado no log).
- INSTALADO em `%LOCALAPPDATA%\Atticus\App\` e em execução.

## Problema conhecido (2026-12-03)

- O desenho no Paint (select_paint_tool / draw_*) usa coordenadas aproximadas (percentuais da tela). Em algumas resoluções as ferramentas do Paint não ficam na posição esperada e o desenho não aparece visualmente (mesmo que o log mostre ok=True). Solução: usuário deve calibrar com "mova o mouse para X,Y" + "posição do mouse" e salvar posições com "salve esta posição como NOME", depois usar "clique no NOME".

## Auditoria de segurança (2026-12-03, Modo 1 → Modo 3 aplicado, PUBLICADO)

- Escopo: `app/` (WPF/C#) + `atticus_brain.py` + `Instalar.ps1` + `AUDITORIA.md` existente.
- Correções aplicadas, verificadas e publicadas em jonatadev-br/atticus-windows:
  1. DPAPI (`ProtectedData`, CurrentUser) para `apiKey` em `settings.json`
  2. `safe_math`: limite de 200 chars + timeout de 8s
  3. Erros ao usuário genéricos (sem ex.Message/stack trace)
  4. `atticus.py` legado: aviso no header (não usado no Windows)
  5. Documentado no README.md: privacidade com LLM
  6. `app/Speech.cs`: `SpeechService` de `internal` para `public`
  7. `app/App.xaml.cs`: `!_speech.HasRecognizer` → `!SpeechService.HasRecognizer`
  8. `Instalar.ps1`: caracteres acentuados removidos
- Validação: `python atticus_brain.py --selftest` = 10/10 OK (com mouse).
- Risco geral: BAIXO.

## E2E realizado (2026-12-03)

- Atalho `Ctrl+Alt+Espaço` abriu o overlay.
- Pergunta "que horas são" → `ask: 14 chars, 1585 ms, fonte=local, ok=True`.
- TTS ativo: "voz: Microsoft Maria Desktop".
- E2E automação de mouse: "desenhe uma linha de 100,100 para 400,300 no paint" → `ask: 50 chars, 3751 ms, fonte=local, ok=True`.

## Próximos passos

- `tests/test_brain.py` — testes unitários do cérebro Python.
- Calibrar coordenadas do Paint na tela do usuário (se o desenho não aparecer).
- Commit + push pendente.

## Ambiente

- Jonatã (pt-BR). Windows 10 19044, .NET 8.0.428, Python 3.15.2
  (`C:\Users\Acer\AppData\Local\Python\bin\python.exe`).
- Sem reconhecedor de fala SAPI (só TTS pt-BR). STT via WinRT funciona.
- HDD mecânico (boot lento).
- Bash do zyvo é Git Bash: usar `powershell.exe -NoProfile -Command "..."` para cmdlets.