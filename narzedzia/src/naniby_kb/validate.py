"""Walidacja nagłówków YAML całego repo (CI: validate-yaml.yml, lokalnie: naniby-kb-validate)."""
from __future__ import annotations

import argparse
import sys

from .config import ALL_COLLECTIONS, load_paths
from .frontmatter import iter_documents
from .schema import validate_repo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sprawdza nagłówki YAML dokumentów bazy wiedzy.")
    ap.add_argument("--github", action="store_true", help="adnotacje w formacie GitHub Actions")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    paths = load_paths()
    docs = list(iter_documents(paths.docs, ALL_COLLECTIONS))
    issues = validate_repo(docs)
    for i in issues:
        if a.github:
            kind = "error" if i.level == "error" else "warning"
            print(f"::{kind} file={i.path}::{i.message}")
        else:
            print(i)
    errors = sum(1 for i in issues if i.level == "error")
    print(f"Sprawdzono {len(docs)} dokumentów: {errors} błędów, {len(issues) - errors} ostrzeżeń.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
