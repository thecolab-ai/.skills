#!/usr/bin/env python3
"""Check a trimmed Gig Guide sample and a dated public calendar."""
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
DAY = cli.date(2026, 12, 31)


def check_fixture():
    rows, more, skipped = cli.cards(SAMPLE["page"], DAY, 1)
    assert not more and not skipped and len(rows) == 2 and rows[1]["venue"] == "Northcote Social Club"
    cli.details(SAMPLE["detail"], rows[0], DAY)
    assert "1:00 am, 1 January 2027" in rows[0]["when"] and rows[0]["where"].startswith("Dr Morse")

    new_year = cli.date(2027, 1, 1)
    rows, more, skipped = cli.cards(SAMPLE["single_page"], new_year, 1)
    assert not more and not skipped and len(rows) == 1 and rows[0]["date_label"] == "Friday, 1 January 2027"
    cli.details(SAMPLE["single_detail"], rows[0], new_year)
    assert rows[0]["when"] == "2:00 pm Friday, 1 January 2027"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture calendar")
    result = cli.lookup([DAY.isoformat()])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", result["error"]["message"])
    else:
        assert "error" not in result, result.get("error")
        assert result["results"] or (result["meta"]["total"] == 0 and "No events listed" in result["meta"]["note"])
        assert result["meta"]["latest_data"] == DAY.isoformat()
        print("[PASS] live calendar", result["meta"]["total"])
