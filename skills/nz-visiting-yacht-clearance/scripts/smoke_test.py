#!/usr/bin/env python3
"""Fixtures first, then the live page."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture port lists, notices, stages and failures")
    data = live("ports")
    if data is None:
        return 0
    listed = {row["published_under"] for row in data["results"] if row["kind"] == "port"}
    assert listed == {"Ports of arrival", "Ports of departure"}, listed
    assert any("Opua" in row["text"] for row in data["results"])
    print(f"[PASS] live page dated {data['meta'].get('latest_data', '(no date)')} has {len(data['results'])} port lines and notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
