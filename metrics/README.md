# metrics/

Zanonimizowane agregaty z produkcji Naniby.app (BRD v0.4, FR-08), po jednym pliku na dzień: `RRRR-MM-DD-summary.md`. Kolekcja tylko do odczytu, poza domyślnym wyszukiwaniem (`search` z `collections: ["metrics"]`).

Zasady (NFR-03c):

- Tylko liczby zagregowane. Żadnych adresów e-mail, identyfikatorów użytkowników, adresów IP ani tokenów. Pilnuje tego `naniby-kb-pii` w CI (workflow `pii-check`): plik z takim wzorcem blokuje PR.
- Komórki z liczbą osób mniejszą niż 5 są ukrywane przez eksporter (`<5`), żeby nie dało się wskazać konkretnej rodziny.
- Pliki tworzy wyłącznie eksporter `naniby-kb-metrics`; ręcznie ich nie edytujemy.

Stan: szkielet. Eksport z bazy produkcyjnej podłączymy po starcie produkcji (wymaga decyzji o dostępie do bazy PRD).
