# TASK — Automação web por voz no atticus-windows

GOAL: implementar automação web (abrir site no Chrome, clicar em elementos via OCR, digitar texto, pesquisa direta no Google) no atticus_brain.py.

## Passos
- [x] 1. Adicionar `open_site_in_chrome(url)` — abre navegador em URL
- [x] 2. Adicionar `_ocr_tsv()` e `_ocr_pytesseract()` — OCR com bounding boxes
- [x] 3. Adicionar `find_text_on_screen()` — encontra coordenadas de texto
- [x] 4. Adicionar `click_text_on_screen()` — OCR + clique
- [x] 5. Adicionar `type_text()` — digita texto no campo com foco
- [x] 6. Adicionar `search_google(query)` — pesquisa direta no Google
- [x] 7. Adicionar comandos no handle(): "acessa X no chrome", "clica em X", "pesquise X", "digite X", "pesquise X no Y"
- [x] 8. Corrigir ordem de parsing (pesquisa direta antes de abrir site)
- [x] 9. Atualizar HELP_TEXT com comandos de web
- [x] 10. Adicionar checks ao selftest (web_open, web_search)
- [x] 11. Validar: selftest 12/12 OK, parsing dos comandos OK
- [x] 12. dotnet publish OK (0 erros)
- [x] 13. Instalar e iniciar Atticus (com winget Tesseract no Instalar.ps1)
- [x] 14. Teste E2E real: "acessa o google no chrome" → Chrome aberto, ok=True; "pesquise o clima em São Paulo" → pesquisa no Google, ok=True
- [x] 15. Commit + push (git fetch && git rebase origin/main antes)

## CONCLUÍDO — 2026-12-03
Todas as funcionalidades implementadas, testadas e publicadas em jonatadev-br/atticus-windows (main).

## Próximo passo pendente
- `tests/test_brain.py` — testes unitários do cérebro Python.
