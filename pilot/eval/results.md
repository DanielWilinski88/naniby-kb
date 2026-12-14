# Wyniki pilota (2026-12-14)

Próbka: 310 dokumentów z yoomi @ e6345ab (43 ADR kanon, 223 specyfikacje design robocze, 44 archiwum: 40 review + 4 dokumenty superseded).
Indeks: 2915 fragmentów, qmd 2.9.0, Qwen3-Embedding-0.6B Q8_0, Qwen3-Reranker-0.6B Q8_0.
Sprzęt pomiaru: kontener w chmurze, 4 vCPU x86, 16 GB RAM, bez GPU (proces trzymany ciepły, jak serwer MCP).

"strict" = tylko oczekiwany dokument; bez dopisku = także dokumenty ręcznie zweryfikowane jako poprawne (pole also_ok).
Zapytanie lex = słowa kluczowe, które wysłałby klient AI; vec = pełne pytanie.

| mode | hit@1 strict | hit@5 strict | hit@1 | hit@5 | hit@5 PL | hit@5 EN | MRR | p50 ms | p95 ms | stale in top-5 |
|---|---|---|---|---|---|---|---|---|---|---|
| bm25 | 37% | 50% | 53% | 60% | 69% | 50% | 0.57 | 3 | 7 | 0 |
| vector | 77% | 90% | 87% | 93% | 94% | 93% | 0.90 | 112 | 133 | 0 |
| hybrid | 57% | 90% | 73% | 100% | 100% | 100% | 0.86 | 133 | 187 | 0 |
| vector_lexfirst | 57% | 90% | 73% | 100% | 100% | 100% | 0.86 | 142 | 173 | 0 |
| hybrid_rerank20 | 57% | 93% | 73% | 100% | 100% | 100% | 0.87 | 136 | 173 | 0 |
| nocuration_hybrid | 53% | 90% | 70% | 100% | 100% | 100% | 0.84 | 142 | 177 | q05, q06, q07 |
| nocuration_vector | 73% | 90% | 83% | 93% | 94% | 93% | 0.88 | 113 | 148 | q05, q06, q07, q08 |

Uwagi:
- hybrid_rerank20: opóźnienie w tabeli jest z cache rerankera. Zimny pomiar (pierwsze wykonanie): **p50 61,3 s, p95 66,9 s** na pytanie.
- nocuration_*: te same zapytania z kolekcją archiwum (czyli bez kuracji statusów). Stare ustalenia wchodzą do top-5 w 3–4 pytaniach; z kuracją 0.
- Embedding całej próbki: ok. 90 min (ok. 32 fragmenty/min). Aktualizacja jednego zmienionego pliku: 0,2 s update + 10 s embed.
- Serwer MCP (stdio): pierwsze zapytanie bez rerankera 2,8 s (ładowanie modelu), kolejne 0,1 s.
