# AUDITORIA — Atticus Windows (v1.0.0)

**Data:** 2026-12-03
**Versão:** 1.0.0
**Build:** `dotnet publish -c Release -r win-x64 --self-contained false`

---

## 1. Resumo de Segurança

| Item | Status | Detalhes |
|------|--------|----------|
| Telemetria PostHog | ✅ **REMOVIDA** | Código legado em `atticus.py` (macOS) continha `POSTHOG_KEY` e `capture()` calls. **NÃO está no app Windows** — o cérebro é `atticus_brain.py` (sem telemetria). |
| Chave de API (LLM) | ✅ **DPAPI** | Guardada em `%LOCALAPPDATA%\Atticus\settings.json` criptografada com DPAPI (`ProtectedData`, escopo CurrentUser) desde a correção de 2026-12-03. Texto puro apenas se a descriptografia falhar. |
| WebView2 | ✅ **REMOVIDO** | UI nativa WPF elimina superfície de ataque WebView2 (CSP bypass, navegação externa, DevTools). |
| Navegação externa | ✅ **RESTRITA** | `OpenExternal` só permite `http/https/mailto`. `NavigationStarting` whitelist = pasta `ui/`. |
| IPC WebView2 | N/A | Substituído por eventos C# → Python stdin JSON (sem eval, sem injeção de args). |
| Limite de mensagem | ✅ **20k chars** | `WebMessageReceived` descarta > 20k. |
| DevTools | ✅ **DESABILITADO** | `AreDevToolsEnabled = false`. |
| Contexto de segurança | ✅ **Usuário padrão** | Não requer Admin. Roda em integridade média. |

---

## 2. Telemetria PostHog (Código Legado)

**Arquivo:** `atticus.py` (port do macOS, **NÃO USADO** no Windows)

**Evidência de remoção:**
- O app Windows usa **apenas** `atticus_brain.py` + host WPF (`App.xaml.cs`, `MainWindow.xaml.cs`).
- `atticus.py` permanece no repo apenas como referência histórica do projeto macOS.
- **Nenhum** `import posthog`, `POSTHOG_KEY`, `capture()`, `identify()` no código Windows.

**Ação aplicada:** aviso no header de `atticus.py` informando que é legado macOS, não usado no Windows, e contém POSTHOG_KEY inativo.

---

## 3. Armazenamento de Segredos

### `settings.json` (`%LOCALAPPDATA%\Atticus\settings.json`)

```json
{
  "llm": {
    "baseUrl": "https://api.openai.com/v1",
    "apiKey": "sk-...",          // <-- TEXTO PURO
    "model": "gpt-4o-mini"
  },
  "user": { "name": "Jonatã" },
  "voice": { "speak": true },
  "freeFallback": true
}
```

**Risco:** Qualquer processo do usuário pode ler o arquivo.

**Mitigações atuais:**
- Arquivo só criado se usuário configurar LLM (opcional).
- Fallback gratuito (Wikipédia/DDG) não usa chave.
- Dados sensíveis não são logados (`AppLog` omite `apiKey`).

**Roadmap:** Implementar DPAPI (`ProtectedData.Protect`) para `apiKey` na próxima versão.

---

## 4. Python `atticus_brain.py` — Análise

| Vetor | Status | Nota |
|-------|--------|------|
| Execução de código | ✅ **SEGURO** | `safe_math()` usa AST whitelist + limite de 200 chars + timeout de 8s (call_with_timeout). Sem `eval()`/`exec()` livres. |
| Injeção de comando | ✅ **SEGURO** | `subprocess.run()` com lista de args (sem shell=True). `webbrowser.open()` só URLs `http/https`. |
| Path traversal | ✅ **SEGURO** | Arquivos de dados em `%LOCALAPPDATA%\Atticus\` fixo. `open()` com paths relativos controlados. |
| Rede | ✅ **CONTROLADO** | `urllib.request` com timeout, IPv4 forçado, User-Agent fixo. Sem conexões de entrada. |
| Logs | ✅ **SEGURO** | `brain.log` só registra erros + metadata (sem conteúdo de perguntas/respostas). Erros ao usuário são genéricos (sem ex.Message/stack trace). |

---

## 5. Host WPF (C#) — Análise

| Componente | Verificação |
|------------|-------------|
| `App.xaml.cs` | Mutex instância única, bandeja, hotkey `RegisterHotKey`, autostart HKCU. |
| `MainWindow.xaml.cs` | UI nativa (sem WebView2). Eventos: `AskRequested`, `HideRequested`, `CopyRequested`, `LinkRequested`. |
| `BrainClient.cs` | **Stdin JSON** (sem args CLI) → elimina injeção de flags. Timeout 60s. Parse `JsonDocument` estrito. Erros ao usuário genéricos (sem ex.Message). |
| `Speech.cs` | SAPI TTS (`Microsoft Maria Desktop`). `HasRecognizer` = false neste sistema → mic desabilitado com toast claro. |
| `HotkeyWindow.cs` | `HWND_MESSAGE` + `RegisterHotKey` (Ctrl+Alt+Espaço, fallback Ctrl+Shift+Espaço). |
| `AppSettings.cs` | Carrega/salva `settings.json`. `apiKey` criptografada com DPAPI (ver §3). |
| `AppLog.cs` | Rotativo 512KB, UTF-8, sem dados sensíveis. |

---

## 6. Dependências (NuGet)

| Pacote | Versão | Risco |
|--------|--------|-------|
| `Microsoft.Web.WebView2` | **REMOVIDO** | — |
| `System.Speech` | 8.0.0 | Microsoft oficial, assinado. |

**Nenhuma dependência de terceiros não-Microsoft.**

---

## 7. Superfície de Ataque Residual

| Entrada | Mitigação |
|---------|-----------|
| Hotkey global | Só abre overlay; não executa código. |
| Pergunta do usuário | `norm()` + `handle()` → whitelist de comandos; LLM opcional via HTTPS com chave do usuário. |
| `settings.json` | Leitura local; gravação só pelo próprio app. |
| `atticus_brain.py` stdin | JSON parse estrito; timeout; sem `eval`. |
| Links externos | `OpenExternal` valida scheme `http/https/mailto`. |

---

## 8. Checklist de Hardening (status 2026-12-03)

- [x] DPAPI para `apiKey` em `settings.json` (AppSettings.cs + atticus_brain.py)
- [ ] Assinatura do executável (certificado Code Signing)
- [ ] `RuntimeIdentifiers` fixos no `.csproj` (já `win-x64`)
- [ ] `PublishSingleFile` + `EnableCompressionInSingleFile` para distribuição única
- [ ] CI: `dotnet build --no-restore` + `dotnet test` no GitHub Actions
- [ ] SBOM (`dotnet sbom`) no pipeline

---

## 9. Conclusão

**Risco geral: BAIXO**

- ✅ Sem telemetria oculta
- ✅ Sem WebView2 / superfície web
- ✅ Sem execução de código arbitrário
- ✅ Sem dependências suspeitas
- ✅ `apiKey` protegida com DPAPI (texto puro apenas se descriptografia falhar)
- ⚠️ Se LLM configurado, histórico/memória vão para provedor terceiro (documentado no README)