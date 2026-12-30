#!/usr/bin/env python3
"""Check Council tender fixtures and parse both sections from one live GET."""
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/tenders.html").read_text(encoding="utf-8")


def invoke(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        data = cli.lookup(list(args) + ["--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    closed, = invoke("closed", "Doc115156690")["results"]
    assert closed["closed"] == "2026-11-27" and closed["title"] == "Mowbray Park Upgrade"
    data = invoke("awarded", "CW31051")
    m = data["meta"]
    assert m["returned"] == 1 and m["total"] == 3 and m["placeholders"] == 1
    assert m["paging_complete"] and not m["partial"] and m["latest_data"] == "2026-10"
    row, = data["results"]
    assert row["awarded_to"] == "Lambert & Rehbein (SEQ) Pty Ltd"
    assert row["estimated_maximum_value"] == "$213,254" and row["potential_maximum_term"] == "19 weeks"
    assert invoke("awarded", "ICTSS.1303")["results"][0]["approval_month"] == "2022-10"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: both tables, award and month labels")
    try:
        page = cli.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=18, max_bytes=2_000_000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] live", exc)
    else:
        for mode in cli.HEADINGS:
            rows, skipped, empty, count, _ = cli.parse(page, mode, datetime.now(ZoneInfo(cli.ZONE)).date())
            print("[PASS] live", mode, len(rows), "records", count, "tables", empty, "placeholders", skipped)
