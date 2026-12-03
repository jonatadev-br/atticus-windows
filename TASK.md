# TASK — Atticus para Windows: entrega funcional + auditoria

## GOAL
Entregar o Atticus-Windows funcionando de verdade no PC do usuário (Jonatã):
overlay por atalho global, perguntas reais respondidas, comandos do Windows,
voz (TTS), configuração, instalador — e uma auditoria final de bugs e segurança.

> **Handoff detalhado e estado exato: `NOTA-AGENTE.md`.**

## Estado de partida
- Repo: jonatadev-br/atticus-windows, commit 1eb9ceb (worktree limpo)
- WPF + WebView2 builda; `--ask` era eco fixo; overlay não abria (hotkey/estado)
- WebView2 Runtime instalado (158.0.4370.45); .NET 8 SDK; Python 3.15.2
- Sem reconhecedor de voz instalado no Windows (só TTS pt-BR Maria)

## Plano
- [x] 1. TASK.md + auditoria do estado atual
- [x] 2. Cérebro Python Windows (`atticus_brain.py`)
- [ ] 3. Testes unitários do cérebro (`tests/test_brain.py`)
- [x] 4. Host C# reescrito (instância única, hotkey, IPC seguro, log)
- [x] 5. UI patchada (PT-BR, toast, Escape, pre-wrap)
- [ ] 5b. **BLOQUEIO:** WebView2 não pinta a UI (card preto vazio). Ver NOTA-AGENTE.md §2
- [ ] 6. Build + publish em `dist/Atticus`
- [ ] 7. Teste E2E real com screenshot (hotkey → pergunta → resposta)
- [ ] 8. Voz: TTS ok; validar mensagem clara quando não há reconhecedor
- [ ] 9. Instalador (`Instalar.ps1`), atalho, autostart opcional, README Windows
- [ ] 10. AUDITORIA.md (bugs + segurança, com correções aplicadas)
- [ ] 11. Commit + push no GitHub

## NOW
Passo 5b — diagnosticar render do WebView2:
1) HTML mínimo ("TESTE WEBVIEW2") para isolar;
2) se continuar preto, testar flags de compositor (swiftshader/DComp);
3) se falhar em 2 rodadas, **plano B: UI nativa WPF** (garantido).
Comandos de teste no NOTA-AGENTE.md §3.
