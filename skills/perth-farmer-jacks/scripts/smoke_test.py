#!/usr/bin/env python3
"""Check a trimmed store page before a single bounded live request."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def sample(filename):
    now = datetime.now(timezone.utc).isoformat()
    return (FIXTURES / filename).read_text().replace("2026-03-10T09:00:00+00:00", now)


def check_fixture():
    doc = sample("store.html")
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc):
        data = cli.request(["hours", "west town", "--json"])
        assert "error" not in data, data
        assert data["meta"]["source_url"] == cli.BASE + "west-town/"
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["latest_data"]
        assert data["meta"]["timezone"] == "Australia/Perth"
        assert data["results"] == [{"suburb": "West Town", "address": "Centre 10 Test Road West Town WA 6000",
                                    "trading_hours": ["8am – 7pm daily", "Closed Christmas Day"]}]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: trading hours, holiday note, address and dates")
    data = cli.request(["hours", "Subiaco"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    row = data["results"][0]
    assert row["suburb"] == "Subiaco" and row["trading_hours"]
    print("[PASS] live:", row["suburb"], row["trading_hours"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
