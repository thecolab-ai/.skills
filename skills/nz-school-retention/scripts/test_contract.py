#!/usr/bin/env python3
"""Offline checks of the retention figures against a trimmed copy of the real table."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import ask, common_checks  # noqa: E402


def check_fixture() -> None:
    reply = ask("figures", "--region", "Northland")
    assert [(r["show"], r["value"], r["unit"]) for r in reply["results"]] == [
        ("Number", 1640, "Number of people"), ("Percentage", 72.9, "% of people")]
    assert reply["results"][0]["period"] == "left school 1 March 2025 to 28 February 2026"
    assert reply["meta"]["latest_data"] == "2026-02-28" and reply["meta"]["released"] == "July 2026"
    assert "Exchange and International" in reply["meta"]["provider_notes"]["exclusions"]

    # Macrons, punctuation, the Ministry's own region names and everyday words all find the same row.
    for name in ("Manawatū-Whanganui", "manawatu whanganui", "Manawatu-Wanganui Region"):
        row, = ask("figures", "--region", name, "--show", "percent", "--year", "2025")["results"]
        assert row["region"] == "Manawatū-Whanganui" and row["value"] == 81.1
    row, = ask("figures", "--region", "NZ", "--show", "percentage")["results"]
    assert row["region"] == "New Zealand" and row["value"] == 83
    assert ask("figures", "--year", "2024", "--region", "Northland", "--show", "number")["results"][0]["period"].endswith("28 February 2025")
    span = ask("figures", "--region", "Northland", "--show", "percentage", "--from", "2024", "--to", "latest")
    assert [r["year"] for r in span["results"]] == [2024, 2025]
    assert ask("figures", "--limit", "3")["meta"]["next_offset"] == 3
    for wrong in ("Atlantis", "Manawatu", "land"):
        assert "Northland" in ask("figures", "--region", wrong, expected=2)["error"]["message"] or wrong == "Manawatu"
    assert ask("options")["results"][1]["option"] == "--region"
    common_checks("figures", "--region", "Northland", "--show", "percentage", "--year", "2025")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
