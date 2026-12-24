#!/usr/bin/env python3
"""Check student contribution fields, maximum amounts and filters."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "limits.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text", return_value=page):
        clock.now.return_value = now.replace(tzinfo=ZoneInfo("Australia/Sydney"))
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2027-01-01"
    assert data["meta"]["page_updated"] == "2026-07-15"
    assert data["meta"]["total"] == len(data["results"]) == 10 and not data["meta"]["partial"]
    assert "before 1 January 2021" in data["meta"]["grandfathering"]
    psych = fixture("--field", "psYchology", "--cluster", "2")["results"]
    assert [r["maximum_aud_per_eftsl"] for r in psych] == [4908, 9880, 4908, 8457]
    assert [r["table"] for r in psych] == ["standard", "standard", "grandfathered", "grandfathered"]
    assert fixture("--table", "standard", "--field", "medicine")["results"][0]["maximum_aud_per_eftsl"] == 14046
    assert fixture("--table", "grandfathered", "--field", "Law")["results"][0]["maximum_aud_per_eftsl"] == 14114


if __name__ == "__main__":
    check()
    print("[PASS] fixture contribution tables, rates and filters")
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
        assert {r["table"] for r in data["results"]} == set(cli.TABLES)
        print("[PASS] live", meta["latest_data"], meta["returned"], "of", meta["total"], "listings")
