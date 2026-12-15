#!/usr/bin/env bash
# Jeden komentarz bota na PR i znacznik: aktualizuje istniejący zamiast dokładać nowe.
# Użycie: pr-comment.sh <numer PR> <znacznik> <plik.md>; pusty plik = nic nie publikuj.
set -euo pipefail
pr=$1; marker=$2; file=$3
[ -s "$file" ] || { echo "Brak raportu, pomijam komentarz."; exit 0; }
repo=$GITHUB_REPOSITORY
id=$(gh api "repos/$repo/issues/$pr/comments?per_page=100" --jq "[.[] | select(.body | contains(\"<!-- $marker -->\"))][0].id // empty")
if [ -n "$id" ]; then
  gh api -X PATCH "repos/$repo/issues/comments/$id" -F body=@"$file" >/dev/null
else
  gh api "repos/$repo/issues/$pr/comments" -F body=@"$file" >/dev/null
fi
echo "Komentarz zaktualizowany ($marker)."
