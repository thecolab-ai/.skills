#!/usr/bin/env python3
"""Check trimmed Long Paddock text runs, then one live listing."""
import json
import zlib
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DAY = date(2026, 12, 1)
SUMMARY = json.loads((FIXTURES / "source-sample.json").read_text(encoding="utf-8"))
TEXT = (FIXTURES / "listing.txt").read_bytes()


def report(content):
    compressed = zlib.compress(content)
    return (b"%PDF-1.7\n<</Type/Pages/Count 2/Kids[ 3 0 R 11 0 R] >>\n"
            b"11 0 obj\n<</Type/Page/Parent 2 0 R /Contents 12 0 R>>\n"
            b"12 0 obj\n<</Filter/FlateDecode/Length " + str(len(compressed)).encode()
            + b">>\nstream\n" + compressed + b"\nendstream\n%%EOF")


def check_fixture():
    counts = cli.counts(SUMMARY, DAY)
    assert counts == {"Full": 3, "Part": 1}
    rows = cli.parse(report(TEXT), DAY, counts)
    assert len(rows) == 4 and rows[0]["council"] == "Balonne"
    assert rows[0]["declared"] == "2026-06-01" and rows[0]["extent"] == "Full"
    assert rows[2]["council"] == "Maranoa" and rows[2]["extent"] == "Part"
    assert "south of the Warrego Highway" in rows[2]["area_description"]


def main():
    check_fixture()
    print("[PASS] fixture: counts, dates, partial area")
    try:
        data = cli.lookup(None)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except (ValueError, zlib.error) as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    meta = data["meta"]
    assert meta["full"] + meta["part"] == len(data["results"]) > 0
    print(f"[PASS] live: {meta['total']} councils at {meta['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
