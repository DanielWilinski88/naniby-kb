# Pilot: baza wiedzy Naniby przez MCP (qmd)

Pilot z BRD v0.2 (sekcja 5–6), przeniesiony z gałęzi `claude/project-thread-3iwf17` w yoomi.
Repo yoomi było tylko źródłem dokumentów (odczyt). Polecenia poniżej uruchamia się z katalogu `pilot/`; korpus testowy trafia do `pilot/kb/` (poza Git).

Wyniki: [eval/results.md](eval/results.md) · pytania testowe: [eval/questions.json](eval/questions.json)

## Co jest w środku

| Plik | Rola |
|------|------|
| `scripts/build_corpus.py` | Kopiuje ADR-y, specyfikacje i review z yoomi do `kb/{kanon,robocze,archiwum}/` i dopisuje front matter YAML z BRD (FR-01.3). Statusy to heurystyka pilota, nie decyzja człowieka. |
| `scripts/eval.mjs` | Liczy hit@k, MRR i opóźnienia dla trybów: BM25, wektory, hybryda, hybryda + reranker, bez kuracji. Jeden ciepły proces, jak serwer MCP. |
| `scripts/summarize.py` | Tabela wyników (strict i z ręcznie zweryfikowanymi alternatywami). |
| `scripts/mcp_smoke.py` | Test serwera `qmd mcp` po stdio: lista narzędzi, `query`, filtr statusu, `get`. |
| `scripts/fetch_dockerhub_model.sh`, `scripts/quantize_q8.py` | Obejście dla środowiska bez dostępu do huggingface.co (modele z Docker Hub `ai/`). Na zwykłym komputerze niepotrzebne. |

## Front matter (przykład)

```yaml
---
id: "ADR-0001-workspace-no-monorepo-tooling"
title: "ADR-0001: Workspace bez monorepo tooling"
created: "2026-04-21"
updated: "2026-09-23"
author: "DanielWilinski88"
category: decision
summary: "Workspace Naniby zawiera 2 projekty: ..."
status: superseded
superseded_by: "ADR-0009"
source: "yoomi/.ai/decisions/ADR-0001-workspace-no-monorepo-tooling.md"
qmd:
  metadata:          # tylko to qmd potrafi filtrować
    status: superseded
    category: decision
---
```

## Odtworzenie (macOS / Linux)

```bash
npm i -g @tobilu/qmd@2.9.0           # Node >= 22
python3 scripts/build_corpus.py ../yoomi ./kb 0 40   # 0 planów, 40 review
export QMD_EMBED_MODEL="hf:Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf"
qmd collection add kb/kanon --name kanon
qmd collection add kb/robocze --name robocze
qmd collection add kb/archiwum --name archiwum
qmd collection exclude archiwum        # archiwum tylko na wyraźne żądanie
qmd embed                              # na CPU przerywa po 30 min; uruchom ponownie, wznawia
cd scripts && npm i @tobilu/qmd@2.9.0 && node eval.mjs ~/.cache/qmd/index.sqlite ../eval/questions.json ../eval/res.json
python3 summarize.py ../eval/res.json ../eval/questions.json
```

Klient MCP (Claude Code `.mcp.json` / Claude Desktop):

```json
{ "mcpServers": { "naniby-kb": { "command": "qmd", "args": ["mcp"],
  "env": { "QMD_EMBED_MODEL": "hf:Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf" } } } }
```

Na komputerze bez GPU klient powinien wysyłać `"rerank": false` (reranker na CPU: ok. 60 s na zapytanie w pilocie).
