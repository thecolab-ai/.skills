#!/usr/bin/env python3
"""Verify trimmed rule tables and one live tidal species query."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
TODAY = date(2026, 12, 23)
EXPECTED = {"tidal": {"Crabs": (1, 4)}, "fresh": {"Freshwater fish": (1, 3)}}


def sample(water):
    return (FIXTURES / f"{water}.html").read_text(encoding="utf-8")


def check_fixture():
    with patch.object(cli, "today", return_value=TODAY), patch.object(cli, "EXPECTED", EXPECTED):
        stamp, _, fresh = cli.parse(sample("fresh"), "fresh")
        _, _, tidal = cli.parse(sample("tidal"), "tidal")
    assert stamp == "2026-12-15" and len(fresh[0]["rules"]) == 2
    normal, special = fresh[0]["rules"]
    assert not normal["exception"] and "Max: 120cm" in normal["size_limit"]
    assert special["exception"] and "1 per person" in special["possession_limit"]
    assert "Closed seasons" in special["notes"] and fresh[0]["links"]
    crab = tidal[0]["rules"][1]
    assert crab["species"] == "Mud crab" and "Female mud crabs" in crab["notes"]
    assert "responsible crabbing" in tidal[0]["table_notes"]


def main():
    check_fixture()
    print("[PASS] fixture: freshwater exception and tidal handling notes")
    try:
        data = cli.lookup("tidal", "snapper")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert data["meta"]["total_tables"] >= 52
    assert any(t["table"] == "Snapper" and t["rules"] for t in data["results"])
    print("[PASS] live: tidal tables", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
