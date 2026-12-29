#!/usr/bin/env python3
"""Check offer schedule and Sydney date offsets."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "rounds.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23), final=cli.URL):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
        clock.now.return_value = now.replace(tzinfo=ZoneInfo("Australia/Sydney"))
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-2027"
    assert data["meta"]["total"] == len(data["results"]) == 3 and not data["meta"]["partial"]
    winter, summer, final = data["results"]
    assert winter["apply_and_pay_by"] == "2026-06-01T23:59:00+10:00"
    assert summer["offers_released"] == "2027-01-04T07:30:00+11:00"
    assert summer["change_preferences_by"] == "2026-12-21T23:59:00+11:00"
    assert summer["upload_pdf_by"] == "2026-12-14T23:59:00+11:00"
    assert summer["label"].endswith("(example note)") and not summer["final_semester_one_application"]
    assert final["final_semester_one_application"]
    assert fixture("--round", "JANuary")["results"] == fixture("--round", "January ROUND 1")["results"] == [summer]


if __name__ == "__main__":
    check()
    print("[PASS] fixture dates, time zones and filters")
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
        assert all(r["offers_released"] > r["apply_and_pay_by"] for r in data["results"])
        print("[PASS] live", meta["latest_data"], meta["returned"], "of", meta["total"], "listings")
