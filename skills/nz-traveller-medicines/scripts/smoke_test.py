#!/usr/bin/env python3
"""Fixtures first, then the live page."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture rules, topics, dates and failures")
    data = live("rules")
    if data is None:
        return 0
    text = " ".join(row["text"] for row in data["results"])
    assert len(data["results"]) >= 4 and "supply" in text and "letter from your doctor" in text, data["results"]
    print(f"[PASS] live page dated {data['meta'].get('latest_data', '(no date)')} has {len(data['results'])} medicine parts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
