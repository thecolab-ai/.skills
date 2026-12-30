#!/usr/bin/env python3
"""Verify programme listings offline and live."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import cli

NOW = datetime(2026, 12, 23, tzinfo=ZoneInfo("Pacific/Auckland"))
PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/shows.html").read_text(encoding="utf-8")


def fixtures():
    rows, meta = cli.parse(PAGE, NOW)
    assert len(rows) == 2 and not meta["partial"]
    assert rows[0]["subtitle"] == "Autumn Festival" and rows[0]["notice"] == "POPULAR!"
    assert rows[0]["title"] == "Stars & Sky" and rows[0]["end_date"] == "2027-05-01"
    assert not any(row["date_warning"] for row in rows)
    assert rows[1]["subtitle"] is None and "/itr-guided-tours?" in rows[1]["event_url"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] > 0 and not data["meta"]["partial"]
    print("[PASS] upcoming listings", data["meta"]["total"])
