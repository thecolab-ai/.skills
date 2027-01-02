#!/usr/bin/env python3
"""Fixtures first, then the live page. An outage there is a valid answer."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture statement, times, changed page and failures")
    data = live("now")
    if data is None:
        return 0
    row, = data["results"]
    assert "TSW" in row["text"] or "Trade Single Window" in row["text"], row
    print(f"[PASS] live page says: {row['statement'] or row['text'][:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
