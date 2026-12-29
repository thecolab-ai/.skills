#!/usr/bin/env python3
"""Check synthetic event pages and one live search."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixture(body, *args):
    with patch.object(cli, "fetch", return_value=body):
        return cli.read(args)


def check_no_cost():
    page = SAMPLE["event"].replace("Cost</h2>", "Categories</h2>Outdoors")
    result = fixture(page, "event", "sample-1")
    assert "error" not in result, result
    assert result["results"][0]["when"].endswith("1 January 2027, 1:00 AM")
    assert not result["meta"]["partial"]


def check_recurring():
    for action in ("Show", "Load"):
        page = SAMPLE["event"].replace("<h2> Cost", SAMPLE["sessions"].format(action=action) + "<h2> Cost")
        result = fixture(page, "event", "sample-1")
        assert "error" not in result, result
        assert result["meta"]["partial"] and not result["meta"]["paging_complete"]
        assert "more dates" in result["meta"]["note"].lower()
        assert result["results"][0]["when"].endswith("2 January 2027, 9:00 AM 9 January 2027, 9:00 AM")


def check_fixture():
    check_no_cost()
    check_recurring()
    event = fixture(SAMPLE["event"], "event", "sample-1")
    assert event["results"][0]["when"].endswith("1 January 2027, 1:00 AM")
    assert event["meta"]["latest_data"] == "1 day ago"
    card = SAMPLE["card"].format(number=1, venue=SAMPLE["venue"])
    result = fixture(SAMPLE["search"].format(cards=card, links=""), "search", "festival")
    assert result["meta"]["total"] == 1 and result["results"][0]["where"] == "Example Hall"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture calendar and overnight event")
    data = cli.read(["search", "geelong"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] calendar unavailable", data["error"]["code"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["returned"] == len(data["results"]) > 0
        print("[PASS] live calendar", data["meta"]["returned"], "events, pages", data["meta"]["pages"])
