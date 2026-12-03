# Atticus Windows

Assistente local por voz e texto para Windows — port do [atticus-mac](https://github.com/SaarthurR/atticus-mac).

**Atalho global:** `Ctrl+Alt+Espaço` → digite ou fale → resposta + TTS.

---

## ✨ Funcionalidades

| Área | O que faz |
|------|-----------|
| **Perguntas** | Responde usando LLM configurável (OpenAI/Anthropic/Gemini) → fallback grátis (Wikipédia → DuckDuckGo) |
| **Comandos Windows** | Abre/fecha apps, sites, volume, brilho, mídia, clipboard, bloqueia tela, print, clima, bateria, cálculo, hora/data |
| **Memória** | Lembra nome, anotações, fatos (`lembra que...`) — tudo offline em `%LOCALAPPDATA%\Atticus\` |
| **Voz** | TTS português (SAPI "Microsoft Maria Desktop") — mic desabilitado se não houver reconhecedor |
| **Atalho global** | `Ctrl+Alt+Espaço` (fallback `Ctrl+Shift+Espaço`) — overlay centralizado no topo |
| **Privacidade** | 100% local, sem telemetria, sem WebView2, sem conta obrigatória |

---

## 📥 Instalação Rápida

```powershell
# 1. Baixe o zip do Release mais recente (Assets → Atticus.zip)
# 2. Extraia em uma pasta
# 3. Rode o instalador (cria atalhos + opcional autostart):
.\Instalar.ps1 -AutoStart
```

**Ou instale manualmente:**
- Copie a pasta `dist/Atticus` para `%LOCALAPPDATA%\Atticus\App`
- Crie atalho para `Atticus.exe` onde quiser

---

## ⌨️ Como Usar

1. Pressione **`Ctrl+Alt+Espaço`** → overlay abre no topo da tela
2. Digite sua pergunta ou comando → **Enter**
3. Resposta aparece no chat + **TTS fala automaticamente**
4. `Esc` ou clique fora → esconde (continua na bandeja)

### Exemplos de comandos

```
"abre o chrome"
"abre https://github.com"
"volume 50"
"brilho 80"
"toca / pausa / próximo / anterior"
"copia isso para a área de transferência"
"bloqueia a tela"
"print da tela"
"clima em São Paulo"
"bateria"
"quanto é 15% de 320"
"meu nome é Jonatã"
"lembra que gosto de café forte"
"anota: reunião amanhã 10h"
"minhas notas"
```

---

## ⚙️ Configuração (Opcional)

Edite `%LOCALAPPDATA%\Atticus\settings.json`:

```json
{
  "llm": {
    "baseUrl": "https://api.openai.com/v1",
    "apiKey": "sk-...",
    "model": "gpt-4o-mini"
  },
  "user": { "name": "Seu Nome" },
  "voice": { "speak": true },
  "freeFallback": true
}
```

- **Sem chave?** Funciona no modo gratuito (Wikipédia + DDG).
- **Quer outro provedor?** Mude `baseUrl` (ex: `https://api.anthropic.com`, `https://generativelanguage.googleapis.com`).
- **⚠️ Privacidade com LLM:** se configurar uma chave de IA, as últimas 6 trocas (pergunta + resposta) e os fatos salvos na memória são enviados para o provedor configurado junto com sua pergunta. Para respostas 100% locais, mantenha o modo gratuito (sem `apiKey`).

---

## 📂 Onde Ficam os Dados

| Tipo | Local |
|------|-------|
| App instalado | `%LOCALAPPDATA%\Atticus\App\` |
| Config (`settings.json`) | `%LOCALAPPDATA%\Atticus\settings.json` |
| Logs do app | `%LOCALAPPDATA%\Atticus\app.log` |
| Logs do brain | `%LOCALAPPDATA%\Atticus\brain.log` |
| Memória/Notas/Histórico | `%LOCALAPPDATA%\Atticus\*.json, *.md` |

---

## 🛠️ Build do Fonte

**Pré-requisitos:**
- .NET 8 SDK (`winget install Microsoft.DotNet.SDK.8`)
- Python 3.10+ (`winget install Python.Python.3.12` — marque "Add to PATH")
- Windows 10/11

```powershell
git clone https://github.com/jonatadev-br/atticus-windows.git
cd atticus-windows/app
dotnet build -c Release
dotnet publish -c Release -r win-x64 --self-contained false -o ..\dist\Atticus
```

O `atticus_brain.py` é copiado automaticamente para a pasta de saída.

---

## 🐛 Problemas Conhecidos

| Problema | Causa | Workaround |
|----------|-------|------------|
| Microfone não funciona | Windows sem reconhecedor de fala pt-BR instalado | Configurações → Hora e Idioma → Fala → Baixar "Português (Brasil)" |
| TTS voz inglesa | Voice "Maria" não instalada | Instalar "Microsoft Maria Desktop" (já incluso no Win10/11 pt-BR) |
| Atalho não responde | Outro app capturou `Ctrl+Alt+Espaço` | Usa fallback `Ctrl+Shift+Espaço` automaticamente |

---

## 🔒 Privacidade & Segurança

- **Zero telemetria** — sem PostHog, sem analytics, sem conexões de fundo
- **Sem WebView2** — UI 100% nativa WPF (sem superfície de ataque web)
- **Chave LLM** — guardada local em `settings.json` (texto puro; DPAPI planejado)
- **Código aberto** — MIT License, auditável

Ver [`AUDITORIA.md`](AUDITORIA.md) para análise completa.

---

## 📄 Licença

MIT — veja [LICENSE](LICENSE).

Baseado no [atticus-mac](https://github.com/SaarthurR/atticus-mac) (MIT) por SaarthurR.