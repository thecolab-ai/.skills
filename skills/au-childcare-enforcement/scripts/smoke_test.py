#!/usr/bin/env python3
"""Check published enforcement entries and the source count."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "register.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch", return_value=page):
        clock.now.return_value = now
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-12-22"
    assert data["meta"]["total"] == len(data["results"]) == 3 and not data["meta"]["partial"]
    assert fixture("--name", "Mother’s Choice")["results"][0]["date_of_effect"] == "2026-11-09"
    assert fixture("--location", "nsw")["meta"]["returned"] == 2
    assert fixture("--name", "Bondi")["results"][0]["end_date"] == "2027-10-23"
    missing = fixture("--location", "punchbowl")["results"][0]
    assert missing["sanction"] is None and "30 May 2027" in missing["conditions_or_grounds"]


if __name__ == "__main__":
    check()
    print("[PASS] fixture names, locations, dates and optional fields")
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
        assert meta["paging_complete"] and not meta["partial"], meta
        assert meta["total"] == len(data["results"]) > 0
        print("[PASS] live", meta["latest_data"], meta["returned"], "entries")
