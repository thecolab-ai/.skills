#!/usr/bin/env python3
"""Verify trimmed listings, then check the live register."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGES = [(ROOT / f"page{i}.html").read_text(encoding="utf-8") for i in (1, 2)]
NOW = datetime(2026, 12, 23, tzinfo=ZoneInfo(cli.ZONE))


def invoke(*args, pages=PAGES, code=0, now=NOW):
    with patch.object(cli, "read_page", side_effect=pages) as fetch:
        data = cli.lookup(list(args) + ["--json"], now)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    elif data["meta"]["total"]:
        assert fetch.call_args_list[1].args[0] == cli.URL + "home?start=2"
    return data


def fixtures():
    data = invoke("--search", "local jobs first")
    m = data["meta"]
    assert m["returned"] == 2 and m["total"] == 3 and m["pages"] == 2
    assert m["paging_complete"] and not m["partial"] and m["latest_data"] == "2026-12-22"
    first, second = data["results"]
    assert first["url"].endswith("/1695") and second["url"].endswith("/1696")
    assert first["interests"] != second["interests"] and first["title"] == second["title"]
    assert first["closes"] == "2027-01-11T09:00:00+11:00" and len(second["regions"]) == 11
    kalang, = invoke("--region", "north coast", "--search", "kalang")["results"]
    assert kalang["listed"] == "2026-11-24" and kalang["closes"] == "2027-01-10T23:30:00+11:00"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: two pages, distinct ads, dates and regions")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        m = data["meta"]
        assert data["results"] or (m["total"] == 0 and "No vacancies listed" in m["note"]), data
        print("[PASS] live", m["returned"], "of", m["total"], "ads across", m["pages"], "pages. Skipped", m["skipped"])
