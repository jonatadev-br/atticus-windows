# TASK — Auditoria e remediação de segurança (atticus-windows v1.0.0)

GOAL: aplicar correções de segurança aprovadas na auditoria Modo 1 (somente leitura já feita).

## Passos (checkboxes)
- [x] 1. Criar branch de correção (não há .git local; não é um clone — commit/push só após clonar jonatadev-br/atticus-windows)
- [x] 2. DPAPI para apiKey em AppSettings.cs (salvar criptografado, carregar descriptografado)
- [x] 3. DPAPI descriptografia de apiKey em atticus_brain.py (ctypes CryptUnprotectData)
- [x] 4. safe_math: limite de 200 chars + timeout de 8s (call_with_timeout)
- [x] 5. Mensagens de erro genéricas (sem ex.Message/stack trace) em BrainClient.cs, App.xaml.cs, atticus_brain.py
- [x] 6. Aviso no header de atticus.py (legado, não usado no Windows)
- [x] 7. Documentar envio de histórico/memória para LLM terceiro (README.md + AUDITORIA.md)
- [x] 8. Validação: `atticus_brain.py --selftest` = 8/8 OK; `dotnet build -c Release` = 0 erros
- [ ] 9. Commit + push (bloqueado: pasta local não é clone do GitHub; clonar jonatadev-br/atticus-windows primeiro)

## NOW: pausado no passo 9 — aguardando decisão do usuário sobre clonar o repo para commit/push
