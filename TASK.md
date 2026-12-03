# TASK — Inteligência completa do mouse no atticus-windows

GOAL: implementar todas as 5 funções de inteligência do mouse (nomes de posições, macros, desenho avançado Paint, contexto de janela ativa, OCR/reconhecimento de tela) no atticus_brain.py.

## Passos
- [x] 1. Nomes de posições de tela (mouse_positions.json)
- [x] 2. Macros / sequências (mouse_macros.json)
- [x] 3. Desenho avançado no Paint: linha, retângulo, círculo, troca de ferramenta/cor
- [x] 4. Contexto da janela ativa: GetForegroundWindow + GetWindowTitle
- [x] 5. OCR / reconhecimento de tela: captura + tentativa de OCR (tesseract se disponível)
- [x] 6. Atualizar handle() com parsing de todos os novos comandos
- [x] 7. Atualizar HELP_TEXT
- [x] 8. Validar: selftest 10/10 OK, parsing dos comandos OK
- [x] 9. dotnet publish OK (0 erros)
- [x] 10. Instalar e iniciar Atticus
- [x] 11. Teste E2E real: "desenhe uma linha de 100,100 para 400,300 no paint" → ask 50 chars, 3751 ms, ok=True
- [ ] 12. Commit + push (git fetch && git rebase origin/main antes)

## NOW: passo 12 — commit e push
