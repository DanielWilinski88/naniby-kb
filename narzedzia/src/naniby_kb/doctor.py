"""doctor (FR-05.6): diagnostyka lokalnego środowiska bazy wiedzy, Windows i macOS.

Tylko biblioteka standardowa, żeby działał także wtedy, gdy zależności się nie
zainstalowały. Uruchamianie: skroty/doctor.bat (Windows), skroty/doctor.command (macOS)
albo `uv run --project narzedzia naniby-kb-doctor`.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import reindex
from .config import MAIN_BRANCH, REMOTE, Paths, load_paths, qmd_env
from .gitutil import GitError, git, try_git

OK, WARN, ERR, INFO = "OK", "WARN", "ERR", "INFO"
QMD_VERSION = "2.9.0"
SERVER_NAME = "naniby-kb"


@dataclass
class Result:
    level: str
    name: str
    detail: str
    fix: str = ""


@dataclass
class Report:
    results: list[Result] = field(default_factory=list)

    def add(self, level: str, name: str, detail: str, fix: str = "") -> None:
        self.results.append(Result(level, name, detail, fix))

    @property
    def worst(self) -> str:
        levels = {r.level for r in self.results}
        return ERR if ERR in levels else WARN if WARN in levels else OK


def _run(cmd: list[str], timeout: float = 20, **kw) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return None


# --- sprawdzenia -------------------------------------------------------------

def check_python(r: Report, _p: Paths) -> None:
    v = sys.version_info
    if v < (3, 11):
        r.add(ERR, "Python", f"{v.major}.{v.minor} (wymagany >= 3.11)", "Zainstaluj uv: https://docs.astral.sh/uv/ (sam pobierze Pythona).")
    else:
        r.add(OK, "Python", f"{v.major}.{v.minor}.{v.micro}")
    if shutil.which("uv"):
        r.add(OK, "uv", "zainstalowany")
    else:
        r.add(ERR, "uv", "nie znaleziono", "Zainstaluj uv (https://docs.astral.sh/uv/getting-started/installation/), potem uruchom ponownie.")


def check_git(r: Report, p: Paths) -> None:
    if not shutil.which("git"):
        r.add(ERR, "git", "nie znaleziono programu git",
              "Windows: zainstaluj Git for Windows (https://git-scm.com/download/win); GitHub Desktop nie dodaje gita do PATH.")
        return
    try:
        branch = git(p.docs, "rev-parse", "--abbrev-ref", "HEAD").strip()
    except GitError as exc:
        r.add(ERR, "Repozytorium", f"{p.docs} nie jest repozytorium Git ({exc})")
        return
    dirty = [ln for ln in (try_git(p.docs, "status", "--porcelain") or "").splitlines() if ln.strip()]
    r.add(OK if branch == MAIN_BRANCH else WARN, "Gałąź", branch,
          "" if branch == MAIN_BRANCH else f"Na co dzień pracuj na {MAIN_BRANCH} (GitHub Desktop: Current branch).")
    if dirty:
        r.add(INFO, "Niezapisane zmiany", f"{len(dirty)} plik(ów) zmienionych lokalnie", "GitHub Desktop: Commit, potem Push origin.")
    fetched = try_git(p.docs, "fetch", "--quiet", REMOTE, MAIN_BRANCH, timeout=20) is not None
    counts = try_git(p.docs, "rev-list", "--left-right", "--count", f"HEAD...{REMOTE}/{MAIN_BRANCH}")
    if counts is None:
        r.add(WARN, "Zgodność z GitHub", "brak origin/main", "Sklonuj repo przez GitHub Desktop (File → Clone repository).")
        return
    ahead, behind = (int(x) for x in counts.split())
    note = "" if fetched else " (nie udało się połączyć z GitHubem, porównanie z ostatnim pobraniem)"
    if behind:
        r.add(WARN, "Zgodność z GitHub", f"{behind} commit(ów) do pobrania{note}", "GitHub Desktop: Fetch origin, potem Pull origin.")
    elif ahead:
        r.add(WARN, "Zgodność z GitHub", f"{ahead} commit(ów) niewysłanych{note}", "GitHub Desktop: Push origin.")
    else:
        r.add(OK if fetched else WARN, "Zgodność z GitHub", f"aktualne z {REMOTE}/{MAIN_BRANCH}{note}")


def check_qmd(r: Report, p: Paths) -> None:
    node = _run(["node", "--version"]) if shutil.which("node") else None
    if node is None or node.returncode != 0:
        r.add(ERR, "Node.js", "nie znaleziono", "Zainstaluj Node.js 22 LTS: https://nodejs.org")
    else:
        m = re.match(r"v(\d+)", node.stdout.strip())
        major = int(m.group(1)) if m else 0
        r.add(OK if major >= 22 else ERR, "Node.js", node.stdout.strip(), "" if major >= 22 else "Wymagany Node.js >= 22.")
    exe = shutil.which("qmd")
    if exe is None:
        r.add(ERR, "qmd", "nie znaleziono", f"npm install -g @tobilu/qmd@{QMD_VERSION} (albo skroty/instaluj).")
        return
    ver = _run([exe, "--version"])
    v = (ver.stdout.strip() if ver else "") or "?"
    r.add(OK if QMD_VERSION in v else WARN, "qmd", v, "" if QMD_VERSION in v else f"Testowana wersja: {QMD_VERSION}.")
    if not p.qmd_config.is_file():
        r.add(ERR, "Konfiguracja qmd", f"brak {p.qmd_config}", "Pobierz najnowszą wersję repo (Pull origin).")


def check_index(r: Report, p: Paths) -> None:
    if not p.qmd_index.is_file():
        r.add(ERR, "Indeks", "jeszcze nie zbudowany", "Uruchom skroty/indeks (pierwsze budowanie na CPU może trwać kilka godzin).")
        return
    st = reindex.state(p)
    stamp = st["stamp"] or {}
    head = (st["head"] or "")[:9]
    if not stamp:
        r.add(WARN, "Indeks a commit", "brak znacznika indeksu", "Uruchom skroty/indeks.")
    elif st["stale"]:
        r.add(WARN, "Indeks a commit", f"indeks z {str(stamp.get('commit'))[:9]}, repo na {head} albo pliki zmienione od {stamp.get('at')}",
              "Serwer MCP odświeży indeks sam w ciągu minuty; bez serwera uruchom skroty/indeks.")
    else:
        r.add(OK, "Indeks a commit", f"indeks odpowiada {head} ({stamp.get('at')})")
    if p.code is None:
        r.add(INFO, "Repo kodu", "nie skonfigurowane (CODE_REPO_PATH); kolekcja kod wyłączona",
              "Opcjonalnie: skroty/instaluj z parametrem --kod <ścieżka do klonu yoomi>.")
    elif not p.code.is_dir():
        r.add(ERR, "Repo kodu", f"CODE_REPO_PATH nie istnieje: {p.code}", "Popraw ścieżkę w konfiguracji Claude Desktop albo sklonuj yoomi.")
    elif st["code_stale"]:
        r.add(WARN, "Indeks repo kodu", f"nieaktualny (yoomi na {(st['code_head'] or '')[:9]})", "Serwer MCP odświeży go sam; bez serwera: skroty/indeks.")
    else:
        r.add(OK, "Indeks repo kodu", f"odpowiada {(st['code_head'] or '')[:9]} w {p.code}")
    if p.code is not None and p.code.is_dir():
        check_code_refs(r, p)


def check_code_refs(r: Report, p: Paths) -> None:
    """Ryzyko v0.4: po refaktoryzacji ścieżki w code_refs przestają istnieć."""
    try:
        from .config import ALL_COLLECTIONS
        from .drift import missing_refs
        from .frontmatter import iter_documents
    except ImportError:  # brak PyYAML: doctor uruchomiony bez zależności
        return
    docs = list(iter_documents(p.docs, ALL_COLLECTIONS))
    total = sum(len(d.meta.get("code_refs") or []) for d in docs if isinstance(d.meta.get("code_refs"), list))
    missing = missing_refs(docs, p.code)
    if missing:
        shown = "; ".join(f"{doc} → {ref}" for doc, ref in missing[:5])
        r.add(WARN, "code_refs", f"{len(missing)} z {total} ścieżek nie istnieje w repo kodu: {shown}",
              "Popraw code_refs w tych dokumentach (np. przez propose_note) albo zaktualizuj klon yoomi (Pull).")
    else:
        r.add(OK, "code_refs", f"wszystkie {total} ścieżek istnieje w repo kodu")


_QMD_DOCTOR_KEYS = {"model cache": "Modele GGUF", "embedding freshness": "Wektory (embeddingi)"}


def check_models(r: Report, p: Paths) -> None:
    exe = shutil.which("qmd")
    if exe is None:
        return
    res = _run([exe, "doctor"], timeout=90, cwd=p.docs, env=qmd_env(p.docs))
    if res is None:
        r.add(WARN, "Modele GGUF", "qmd doctor nie odpowiedział w 90 s")
        return
    for line in (res.stdout + res.stderr).splitlines():
        line = line.strip()
        for key, label in _QMD_DOCTOR_KEYS.items():
            if key in line:
                good = line.startswith("✓")
                detail = line.split(":", 1)[1].strip() if ":" in line else line
                fix = "" if good else ("Uruchom skroty/indeks (pobierze model i policzy wektory)." if key == "embedding freshness"
                                        else "Uruchom skroty/indeks; model embeddingów pobierze się przy pierwszym indeksowaniu.")
                if key == "model cache" and "embedding:" not in detail and not good:
                    good = True  # brakuje tylko rerankera/generatora, których nie używamy (rerank=false)
                    detail = "model embeddingów jest; reranker i generator niepotrzebne (rerank wyłączony)"
                r.add(OK if good else WARN, label, detail, fix)


def _mcp_handshake(timeout: float = 20) -> tuple[bool, str]:
    """Startuje serwer MCP tym samym Pythonem i robi initialize + tools/list (bez qmd)."""
    env = dict(os.environ, NANIBY_KB_AUTO_REINDEX="0")
    try:
        proc = subprocess.Popen([sys.executable, "-m", "naniby_kb.server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    except OSError as exc:
        return False, str(exc)
    killer = threading.Timer(timeout, proc.kill)
    killer.start()

    def send(msg: dict) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def wait_for(msg_id: int) -> dict | None:
        assert proc.stdout is not None
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == msg_id:
                return msg
        return None

    try:
        # Po kolei: tools/list wysłane przed odpowiedzią na initialize serwer może odrzucić.
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "doctor", "version": "1"}}})
        if wait_for(1) is None:
            return False, _stderr_tail(proc, "serwer nie odpowiedział na initialize")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        msg = wait_for(2)
        if msg is None or "result" not in msg:
            return False, json.dumps(msg)[:300] if msg else _stderr_tail(proc, f"brak odpowiedzi w {timeout:.0f} s")
        return True, ", ".join(t["name"] for t in msg["result"]["tools"])
    except OSError as exc:
        return False, str(exc)
    finally:
        killer.cancel()
        proc.kill()
        proc.wait()


def _stderr_tail(proc: subprocess.Popen[str], default: str) -> str:
    proc.kill()
    try:
        err = proc.communicate(timeout=5)[1] or ""
    except (subprocess.TimeoutExpired, ValueError):
        err = ""
    tail = err.strip().splitlines()[-1:]
    return tail[0][:300] if tail else default


def _running_servers() -> int:
    if platform.system() == "Windows":
        res = _run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process | Select-Object -ExpandProperty CommandLine"], timeout=20)
    else:
        res = _run(["ps", "-eo", "args"])
    if res is None:
        return -1
    return sum(1 for ln in res.stdout.splitlines() if ("naniby_kb.server" in ln or "naniby-kb-mcp" in ln) and "doctor" not in ln)


def check_mcp(r: Report, _p: Paths) -> None:
    try:
        import mcp  # noqa: F401  (sprawdzamy tylko obecność)
    except ImportError:
        r.add(ERR, "Serwer MCP", "brak zależności Pythona", "Uruchom doctor przez skroty/doctor (używa uv) albo: uv sync --project narzedzia")
        return
    ok, detail = _mcp_handshake()
    r.add(OK if ok else ERR, "Serwer MCP (test startu)", detail, "" if ok else "Wklej ten raport Danielowi albo do rozmowy z AI.")
    n = _running_servers()
    if n > 0:
        r.add(OK, "Serwer MCP (proces)", f"działa ({n} proces(y), uruchomione przez klienta AI)")
    elif n == 0:
        r.add(INFO, "Serwer MCP (proces)", "nie działa teraz; startuje go klient AI (Claude Desktop) po otwarciu",
              "Jeśli Claude Desktop jest otwarty, zamknij go całkowicie i otwórz ponownie.")


def claude_desktop_config() -> Path | None:
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if system == "Windows" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json"
    return None


def check_client(r: Report, _p: Paths) -> None:
    cfg = claude_desktop_config()
    if cfg is None:
        return
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except FileNotFoundError:
        r.add(INFO, "Claude Desktop", "brak pliku konfiguracji (aplikacja niezainstalowana?)")
        return
    except json.JSONDecodeError as exc:
        r.add(ERR, "Claude Desktop", f"uszkodzony {cfg.name}: {exc}")
        return
    if SERVER_NAME in (data.get("mcpServers") or {}):
        r.add(OK, "Claude Desktop", f"serwer {SERVER_NAME} skonfigurowany")
    else:
        r.add(WARN, "Claude Desktop", f"brak serwera {SERVER_NAME} w konfiguracji", "Uruchom skroty/instaluj (doda wpis automatycznie).")


CHECKS: list[Callable[[Report, Paths], None]] = [check_python, check_git, check_qmd, check_index, check_models, check_mcp, check_client]


def run_checks(paths: Paths, checks: list[Callable[[Report, Paths], None]] | None = None) -> Report:
    rep = Report()
    for fn in checks or CHECKS:
        try:
            fn(rep, paths)
        except Exception as exc:  # jedno sprawdzenie nie może zatrzymać raportu
            rep.add(ERR, fn.__name__.removeprefix("check_"), f"błąd sprawdzenia: {exc}")
    return rep


def render(rep: Report, paths: Paths, seconds: float) -> str:
    lines = [f"Naniby KB doctor — {platform.system()} {platform.release()}", f"Repozytorium: {paths.docs}", ""]
    for res in rep.results:
        lines.append(f"[{res.level}] {res.name}: {res.detail}")
        if res.fix:
            lines.append(f"       → {res.fix}")
    lines += ["", f"Wynik: {rep.worst} ({seconds:.0f} s)"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # polskie znaki w konsoli Windows
    paths = load_paths()
    t0 = time.monotonic()
    rep = run_checks(paths)
    print(render(rep, paths, time.monotonic() - t0))
    if "--json" in (argv if argv is not None else sys.argv[1:]):
        print(json.dumps([r.__dict__ for r in rep.results], ensure_ascii=False, indent=2))
    return 1 if rep.worst == ERR else 0


if __name__ == "__main__":
    raise SystemExit(main())
