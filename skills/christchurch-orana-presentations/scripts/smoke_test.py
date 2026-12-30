#!/usr/bin/env python3
"""Check a trimmed Christmas week, then read the current dated timetable."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/week.html").read_text(encoding="utf-8")


def run(page=PAGE, expected=0, args=(), day=24, final_url=cli.URL):
    response = (page.encode(), "text/html", final_url) if isinstance(page, str) else page
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[response]):
        clock.now.return_value = datetime(2026, 12, day, tzinfo=cli.NZ)
        data = cli.lookup(list(args))
    assert data.get("error", {}).get("code", 0) == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def fixture():
    doc = run()
    m = doc["meta"]
    assert m["returned"] == m["total"] == 7 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "2026-12-21" and m["dates_without_verified_entries"] == ["2026-12-25"]
    assert sum(r["hand_feed_marked"] for r in doc["results"]) == 6
    assert doc["results"][4] == dict(date="2026-12-24", time_label="2:00", presentation="Tiger",
                                      hand_feed_marked=False)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["returned"] == len(data["results"]) and meta["week_start"]
        print("[PASS] live", meta["week_start"], meta["returned"], meta["skipped"])
