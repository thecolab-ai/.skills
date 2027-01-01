#!/usr/bin/env python3
"""Check split addresses and contacts, then read the live NASC page."""
from datetime import date
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/nasc.html").read_text()


def fixture():
    updated, rows, skipped, old = cli.parse(PAGE, date(2026, 12, 23))
    assert updated == "2026-02-25" and not skipped and not old
    first, second = rows
    assert first["displayed_phone"] == "0800 000 000 or 00 000 0000" and not first["issues"]
    assert second["addresses"] == ["West: Example Street", "East: Example Place"]
    assert second["displayed_email"] == "hub@example.org" and not second["issues"]


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert any(r["displayed_phone"] for r in data["results"])
    print("[PASS] live areas", data["meta"]["total"], "discrepancies", [r["area"] for r in data["results"] if r["issues"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
