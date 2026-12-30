#!/usr/bin/env python3
"""Check both panels offline and one live request per island."""
from datetime import datetime, timezone
from pathlib import Path

import cli

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGES = {key: (FIXTURES / (key + ".html")).read_text(encoding="utf-8") for key in cli.PATHS}


def fixtures():
    quail, ripapa = [cli.parse(page, k, NOW)["results"][0] for k, page in PAGES.items()]
    assert [r["price"] for r in quail["fares"]] == ["$45", "$22", "$110", "Free"]
    assert "3:30 pm / 3:40 pm" in quail["sailings"][1] and "3:15 pm" in quail["sailings"][2]
    assert ripapa["operating_dates"] == ["2026-12-06", "2027-01-10", "2027-02-14", "2027-03-14"]
    assert "2:00 pm sailing on Sunday 10 January" in ripapa["sailings"][1]
    assert "11.15am" in ripapa["trip_faq"] and "11.30am" in ripapa["trip_faq"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture fares, dates and seasonal departures")
    for key in cli.PATHS:
        doc = cli.lookup([key])
        if "error" in doc:
            if doc["error"]["code"] in (4, 5):
                print("[SKIP] network error", key, doc["error"]["message"])
                break
            print("[FAIL]", key, doc["error"]["message"])
            raise SystemExit(1)
        row, = doc["results"]
        assert row["island"] == cli.TITLES[key] and row["fares"] and row["sailings"]
        print("[PASS] live", key, doc["meta"]["latest_data"])
