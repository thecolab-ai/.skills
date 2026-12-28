#!/usr/bin/env python3
"""Check event spans, daylight saving and the live listing."""
from datetime import date
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import cli

CARDS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["cards"]
PAGE = ('<strong id="event-count">3</strong><section class="events--list">'
        + "".join(CARDS) + "</section></html>")


def fixture():
    rows, skipped = cli.parse(PAGE, ZoneInfo(cli.ZONE), date(2026, 12, 23))
    assert not skipped
    assert len(rows) == 3
    assert rows[0]["first_start"] == "2027-02-08T14:00+10:30"
    assert rows[0]["last_date"] == "2027-02-11"
    assert rows[1]["first_start"] == "2027-04-10T13:05+09:30"
    assert rows[2]["first_start"] == "2027-04-10T19:15+09:30"


def main():
    fixture()
    print("[PASS] fixture spans and both Adelaide offsets")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert all(r["first_start"][:10] <= r["last_date"] for r in data["results"])
    print("[PASS] live events", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
