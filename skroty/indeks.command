#!/bin/bash
# macOS: kliknij dwukrotnie w Finderze. (Pierwszy raz: prawy klik → Otwórz.)
cd "$(dirname "$0")/.." || exit 1
# Finder uruchamia bez PATH z powłoki: dodaj typowe miejsca uv, Node i Homebrew.
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v uv >/dev/null 2>&1; then
  uv run --project narzedzia naniby-kb-reindex
else
  echo "[ERR] Brak programu uv. Instalacja: https://docs.astral.sh/uv/getting-started/installation/"
  command -v python3 >/dev/null 2>&1 && PYTHONPATH=narzedzia/src python3 -m naniby_kb.doctor
fi
echo
read -n 1 -s -r -p "Naciśnij dowolny klawisz, aby zamknąć..."
