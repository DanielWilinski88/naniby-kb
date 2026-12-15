"""Etap 4.3: persony audytorskie, metrics/ i walidacja PII."""
import datetime as dt
import json

import pytest
from test_server_write import get_prompt

from naniby_kb import metrics_export, pii
from naniby_kb.config import load_paths

DAY = dt.date(2026, 12, 15)


@pytest.mark.parametrize("line,kind", [
    ("kontakt: jan.kowalski@example.com", "e-mail"),
    ("ip 192.168.1.20 wszedł", "adres IPv4"),
    ("child 3f2b8c1e-9a1d-4c55-8e2a-1b2c3d4e5f60", "UUID (identyfikator)"),
    ("Authorization: eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U", "token JWT"),
    ("klucz sk_live_51HxAbCdEfGh12345678", "klucz API"),
    ("tel. 600 700 800", "numer telefonu"),
    ("user_id: 18273", "identyfikator użytkownika"),
])
def test_pii_patterns(line, kind):
    found = pii.scan_text("metrics/x.md", line)
    assert kind in {f.kind for f in found}
    assert all(len(f.excerpt) <= 4 for f in found)  # raport nie powtarza wartości


def test_pii_clean_aggregates():
    assert pii.scan_text("m.md", "| Aktywne rodziny | 1234567 | osoby |\n| Konwersja | 3.5 | % |") == []


def test_pii_repo_scan_blocks_file(kb):
    (kb / "metrics").mkdir()
    (kb / "metrics" / "README.md").write_text("opis z adresem kontakt@naniby.app", encoding="utf-8")  # README pomijany
    (kb / "metrics" / "2026-12-15-summary.md").write_text("ok 12\nmail: a@b.pl\n", encoding="utf-8")
    found = pii.scan_repo(kb)
    assert [(f.path, f.line, f.kind) for f in found] == [("metrics/2026-12-15-summary.md", 2, "e-mail")]
    assert pii.main([]) == 1


def write_input(tmp_path, data):
    f = tmp_path / "agregaty.json"
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return metrics_export.JsonFileSource(f)


def test_export_renders_and_hides_small_cells(kb, tmp_path):
    src = write_input(tmp_path, {"sections": {
        "Aktywność": [{"metric": "Aktywne rodziny", "value": 123456789, "n": 120, "unit": "osoby"},
                      {"metric": "Rodziny z Gdańska", "value": 3, "n": 3, "unit": "osoby"}],
        "Lejek": [{"metric": "Konwersja trial→płatny", "value": 0.125, "unit": "udział"}],
    }})
    out = metrics_export.export(kb, src, DAY)
    text = out.read_text(encoding="utf-8")
    assert out.name == "2026-12-15-summary.md"
    assert "| Aktywne rodziny | 123456789 | osoby |" in text
    assert "| Rodziny z Gdańska | <5 | osoby |" in text
    assert "0.12" in text and 'status: canonical' in text
    assert pii.scan_repo(kb) == []


def test_export_refuses_pii_and_raw_values(kb, tmp_path):
    with pytest.raises(metrics_export.ExportError, match="dane osobowe"):
        metrics_export.export(kb, write_input(tmp_path, {"sections": {"Błędy": [{"metric": "Błąd u a@b.pl", "value": 1}]}}), DAY)
    with pytest.raises(metrics_export.ExportError, match="liczbą"):
        metrics_export.export(kb, write_input(tmp_path, {"sections": {"Błędy": [{"metric": "x", "value": "jan"}]}}), DAY)
    assert not (kb / "metrics").exists()


def test_persona_prompts(kb):
    names, res = get_prompt("audit_architecture_and_cost", {"proposal": "kolejka Redis na osobnym VPS"})
    assert {"audit_architecture_and_cost", "audit_security_and_privacy", "challenge_product_hypothesis"} <= names
    text = res.messages[0].content.text
    assert "0 PLN" in text and "ADR" in text and "kolejka Redis" in text
    _, res = get_prompt("audit_security_and_privacy", {"spec": "kanon/cennik.md"})
    assert "RODO" in res.messages[0].content.text and "sensitive" in res.messages[0].content.text
    _, res = get_prompt("challenge_product_hypothesis", {"hypothesis": "rodzice zapłacą za audiobooki"})
    t = res.messages[0].content.text
    assert "brak danych w metrics/" in t and "check_historical_context" in t
    (kb / "metrics").mkdir()
    (kb / "metrics" / "2026-12-14-summary.md").write_text("x", encoding="utf-8")
    _, res = get_prompt("challenge_product_hypothesis", {})
    assert 'collections ["metrics"]' in res.messages[0].content.text
    assert load_paths().docs == kb
