# TASK — Automação web por voz no atticus-windows

GOAL: implementar automação web (abrir site no Chrome, clicar em elementos via OCR, digitar texto) no atticus_brain.py.

## Passos
- [x] 1. Adicionar `open_site_in_chrome(url)` — abre navegador em URL
- [x] 2. Adicionar `_ocr_tsv()` e `_ocr_pytesseract()` — OCR com bounding boxes
- [x] 3. Adicionar `find_text_on_screen()` — encontra coordenadas de texto
- [x] 4. Adicionar `click_text_on_screen()` — OCR + clique
- [x] 5. Adicionar `type_text()` — digita texto no campo com foco
- [x] 6. Adicionar comandos no handle(): "acessa X no chrome", "clica em X", "pesquise X", "digite X"
- [x] 7. Atualizar HELP_TEXT com comandos de web
- [x] 8. Adicionar checks ao selftest
- [x] 9. Validar: selftest 11/11 OK, parsing dos comandos OK
- [x] 10. dotnet publish OK (0 erros)
- [x] 11. Instalar e iniciar Atticus
- [x] 12. Teste E2E real: "acessa o google no chrome" → Chrome aberto, ask 25 chars, 2769 ms, ok=True
- [ ] 13. Commit + push (git fetch && git rebase origin/main antes)

## NOW: passo 13 — commit e push
