"""Instalacja jednym kliknięciem (skroty/instaluj): qmd, wpis w Claude Desktop, pierwszy indeks.

Bez komend w terminalu dla wspólnika (NFR-08). Bezpieczne do ponownego uruchomienia.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import reindex
from .config import load_paths
from .doctor import QMD_VERSION, SERVER_NAME, claude_desktop_config


def server_entry(docs: Path, code: Path | None = None) -> dict:
    uv = shutil.which("uv") or "uv"
    # Pełna ścieżka do uv: Claude Desktop na macOS startuje z okrojonym PATH.
    env = {"DOCS_REPO_PATH": str(docs)}
    if code is not None:
        env["CODE_REPO_PATH"] = str(code)
    return {"command": uv, "args": ["run", "--project", str(docs / "narzedzia"), "naniby-kb-mcp"], "env": env}


def register_claude_desktop(cfg: Path, docs: Path, code: Path | None = None) -> str:
    data: dict = {}
    if cfg.is_file():
        data = json.loads(cfg.read_text(encoding="utf-8") or "{}")
        backup = cfg.with_suffix(".json.bak")
        shutil.copyfile(cfg, backup)
    servers = data.setdefault("mcpServers", {})
    old = servers.get(SERVER_NAME, {})
    entry = server_entry(docs, code)
    entry["env"] = {**old.get("env", {}), **entry["env"]}  # zachowaj np. CODE_REPO_PATH
    servers[SERVER_NAME] = entry
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return "zaktualizowano" if old else "dodano"


def ensure_qmd() -> None:
    if shutil.which("qmd"):
        print("[OK] qmd jest zainstalowany")
        return
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("[ERR] Brak Node.js. Zainstaluj Node.js 22 LTS z https://nodejs.org i uruchom ponownie.")
    print(f"Instaluję qmd {QMD_VERSION} (npm, kilka minut)...")
    subprocess.run([npm, "install", "-g", f"@tobilu/qmd@{QMD_VERSION}"], check=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Instalacja narzędzi bazy wiedzy na tym komputerze.")
    ap.add_argument("--kod", type=Path, help="ścieżka do lokalnego klonu repo kodu (yoomi), włącza kolekcję kod")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.kod:
        os.environ["CODE_REPO_PATH"] = str(a.kod.expanduser().resolve())
    paths = load_paths()
    ensure_qmd()
    cfg = claude_desktop_config()
    if cfg is not None:
        print(f"[OK] Claude Desktop: {register_claude_desktop(cfg, paths.docs, paths.code)} serwer {SERVER_NAME} ({cfg})")
        print("     Zamknij całkowicie Claude Desktop i otwórz ponownie, żeby załadować serwer.")
    print("Buduję indeks wyszukiwania. Pierwszy raz na laptopie bez GPU może to trwać kilka godzin;")
    print("możesz zostawić okno otwarte. Przerwane indeksowanie wznowi się przy kolejnym uruchomieniu.")
    stamp = reindex.run(paths)
    print(f"[OK] Indeks gotowy (commit {str(stamp['commit'])[:9]}). Teraz uruchom skroty/doctor.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
