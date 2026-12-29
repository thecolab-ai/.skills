#!/usr/bin/env python3
"""Check all regions and shared listings."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "providers.html").read_text(encoding="utf-8")


def fixture(*args, page=PAGE, now=datetime(2026, 12, 23)):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_text", return_value=page):
        clock.now.return_value = now.replace(tzinfo=ZoneInfo("Australia/Sydney"))
        return cli.lookup([*args, "--json"])


def check():
    data = fixture()
    assert data["meta"]["latest_data"] == "2026-12-11T10:32:49+11:00"
    assert data["meta"]["total"] == len(data["results"]) == 14 and not data["meta"]["partial"]
    south, north = fixture("--name", "galileo")["results"]
    assert south["section"] == "South" and north["section"] == "North"
    assert south["provider_url"] == north["provider_url"] and south["provider_url"].endswith("/preschool")
    assert fixture("--region", "central-north", "--name", "SPANISH")["results"] == [north]
    assert fixture("--region", "woden")["meta"]["returned"] == 2
    assert fixture("--name", "caretaker’s")["results"][0]["region"] == "Belconnen region"


if __name__ == "__main__":
    check()
    print("[PASS] fixture region labels, shared links and filters")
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
        assert meta["returned"] == len(data["results"])
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        listed = {(r["region"], r["section"]) for r in data["results"]}
        missing = {cli.REGIONS[k] for k in meta["empty_regions"]}
        assert listed | missing == set(cli.REGIONS.values()) and not listed & missing
        print("[PASS] live", meta["latest_data"], meta["returned"], "of", meta["total"], "listings")
