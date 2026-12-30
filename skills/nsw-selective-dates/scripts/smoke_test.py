#!/usr/bin/env python3
"""Check intake, date pairs and notices."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "dates.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "read_page", return_value=page):
        clock.now.return_value = now.replace(tzinfo=ZoneInfo("Australia/Sydney"))
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-12-22T10:38:26.181+11:00" and data["meta"]["entry_year"] == 2028
    assert data["meta"]["total"] == len(data["results"]) == 8 and not data["meta"]["partial"]
    first, second = data["meta"]["submission_notices"]
    assert "24 December 2026 to 10 January 2027" in first and "11 January to 15 February 2027" in second
    oc = fixture("--entry", "oc", "--activity", "Class placement test")["results"]
    assert oc[0]["dates"] == ["2027-05-11", "2027-05-12"] and "one test day" in oc[0]["activity"]
    assert fixture("--entry", "shs", "--activity", "school placement test")["results"][0]["dates"] == [
        "2027-05-13", "2027-05-14"]
    assert fixture("--activity", "ADJUSTMENTS")["meta"]["returned"] == 2
    assert [r["dates"] for r in fixture("--activity", "Make-up")["results"]] == [["2027-06-11"], ["2027-06-10"]]


if __name__ == "__main__":
    check()
    print("[PASS] fixture placement schedules, notices and filters")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(error["code"])
    else:
        meta = data["meta"]
        assert meta["returned"] == len(data["results"]) > 0
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert {r["entry"] for r in data["results"]} == set(cli.ENTRIES)
        print("[PASS] live", meta["latest_data"], meta["returned"], "of", meta["total"], "listings")
