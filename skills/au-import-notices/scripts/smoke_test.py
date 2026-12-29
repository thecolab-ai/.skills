#!/usr/bin/env python3
"""Check both annual formats and a completed year online."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import cli

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 23)


def sample(year):
    return (ROOT / "tests" / "fixtures" / f"{year}.html").read_text(encoding="utf-8")


def check_fixture():
    rows, stamp, latest, gaps, skipped, invalid = cli.parse(sample(2026), 2026, TODAY)
    assert latest == "2026-12-17" and stamp.endswith("+11:00")
    assert not skipped and not invalid and len(rows) == 4 and 19 in gaps
    assert rows[1]["number"] == "151-2026" and rows[1]["url"].endswith("/2026/151-2026")
    old = cli.parse(sample(2025), 2025, TODAY)[0]
    assert old[1]["url"] is None and "250-2025" in old[1]["title"]
    assert old[2]["date"] == "2024-03-24" and old[2]["date_year_mismatch"]


def main():
    check_fixture()
    print("[PASS] fixture: links, missing numbers, source date conflicts")
    try:
        args = SimpleNamespace(limit=1, offset=0, search=None, number="293-2025")
        data = cli.lookup(args, 2025, cli.today())
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert data["meta"]["listed"] >= 423 and "BMSB" in data["results"][0]["title"]
    print("[PASS] live: 293-2025 among", data["meta"]["listed"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
