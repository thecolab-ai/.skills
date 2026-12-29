#!/usr/bin/env python3
"""Check Q Theatre listings and detail slots."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/programme.html").read_text(encoding="utf-8")
SHOW = (ROOT / "tests/fixtures/show.html").read_text(encoding="utf-8")


def fixture():
    day = cli.date(2027, 3, 5)
    (a, b), skipped, total = cli.programme(PAGE, day)
    assert total == 2 and not skipped and a["categories"] == ["Theatre", "Music"]
    assert a["date_range_passed"] and b["start_date"] == "2027-05-04" and not b["date_range_passed"]
    assert not cli.details(SHOW, a, day)
    assert a["price"] == "$25 - $42 + BF" and a["duration"] == "75 minutes plus interval"
    assert a["listed_slots"] == 2 and a["times"][1]["local_start"] == "2027-02-13T19:00:00+13:00"
    assert a["times"][0]["date_passed"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        print("[PASS] shows", meta["returned"], "verified", meta["skipped_count"], "skipped")
