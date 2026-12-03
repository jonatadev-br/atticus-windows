# TASK — Automação de mouse no atticus-windows

GOAL: adicionar automação de mouse (mover, clicar, arrastar, desenhar bola no Paint) ao atticus-windows.

## Passos
- [x] 1. Adicionar funções de mouse via ctypes (SendInput) em atticus_brain.py
- [x] 2. Adicionar comandos: posição do mouse, mova o mouse, clique, arraste, roda, desenhe uma bola no paint
- [x] 3. Corrigir bug de índices de grupo no regex de "mova o mouse"
- [x] 4. Atualizar HELP_TEXT com comandos de mouse
- [x] 5. Validar: selftest 8/8 OK, parsing dos comandos OK
- [x] 6. dotnet publish OK (0 erros)
- [x] 7. Instalar e iniciar Atticus com nova versão
- [x] 8. Teste E2E: "desenhe uma bola no paint" → ask 25 chars, 4945 ms, ok=True
- [ ] 9. Commit + push (git fetch && git rebase origin/main antes)

## NOW: passo 9 — commit e push
