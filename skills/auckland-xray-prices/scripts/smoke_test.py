#!/usr/bin/env python3
"""Check example prices and the live list."""
from datetime import date
from pathlib import Path
from unittest.mock import patch
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()


def fixture():
    with patch.object(cli, "today", return_value=date(2026, 12, 23)):
        rows, meta = cli.parse(SAMPLE)
    assert [r["price_nzd"] for r in rows] == ["$123", "$0", "$12.50"]
    assert rows[-1]["section"] == "Ultrasound" and rows[0]["section_note"] == "Test note"
    assert meta["latest_data"] == "2026-10" and not meta["partial"]


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert len(data["results"]) == m["total"] - m["skipped_count"] > 0
    assert any(r["price_nzd"] for r in data["results"])
    print("[PASS] live visible rows", m["total"], "title", m["advertised"], "partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
