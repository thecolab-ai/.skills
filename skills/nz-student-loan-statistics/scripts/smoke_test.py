#!/usr/bin/env python3
"""Check two saved quarters and the latest workbook."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text(encoding="utf-8")
RAW = (FIXTURES / "quarters.xlsx").read_bytes()


def fixtures():
    _, latest, published = cli.release(PAGE, date(2026, 12, 23))
    assert latest == date(2026, 9, 30) and published == date(2026, 12, 17)
    rows, skipped, warnings = cli.workbook(RAW, latest, latest)
    assert len(rows) == 6 and not skipped and not warnings
    assert rows[0]["all"] == 621733 and rows[0]["overseas_based"] == 113710
    assert rows[1]["unit"] == "NZD" and rows[1]["all"] == 16861404451.48
    assert rows[2]["all"] == 18831.23 and "nz_based" not in rows[2]
    assert rows[3]["overseas_direct"] == 90828830.63 and rows[3]["all"] == 428287142.25
    assert rows[4]["overseas_based"] == 85949 and rows[5]["all"] == 2751014116.82
    march, skipped, warnings = cli.workbook(RAW, date(2024, 3, 31), latest)
    assert not skipped and len(warnings) == 2 and march[0]["all"] == 625921


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture units, quarter dates and inconsistent historical totals")
    out = cli.lookup(["--json"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    meta = out["meta"]
    assert meta["returned"] == len(cli.TABLES) and not meta["skipped"], meta["skipped"]
    print("[PASS] live", meta["quarter_ended"], meta["returned"], "tables", meta["warnings"])
