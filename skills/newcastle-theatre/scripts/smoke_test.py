#!/usr/bin/env python3
"""Check a cumulative page fixture and the live calendar."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")
PAGE = ('<html><title>Civic Theatre Newcastle</title><h2>All shows</h2><div class="event-listing__grid">'
        + "".join(SAMPLE["card"].replace("/example", f"/example-{i}").replace("Company", f"Company {i}")
                  for i in range(13)) + "</div></html>")


def check_fixture():
    rows = cli.parse(PAGE, NOW.date())
    assert len(rows) == 13 and rows[0]["flag"] == "Sold out"
    assert rows[-1]["title"] == "Sample & Company 12" and rows[0]["end_date"] == "2027-01-20"
    assert cli.dates("28 February – 2 March 2027") == ("2027-02-28", "2027-03-02")
    print("[PASS] fixture calendar, ranges and flags")


def main():
    check_fixture()
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert result["meta"]["listed"] == len(result["results"]) > 12
    assert all(r["title"] and r["venue"] and r["url"].startswith(cli.ROOT) for r in result["results"])
    print("[PASS] live shows", len(result["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
