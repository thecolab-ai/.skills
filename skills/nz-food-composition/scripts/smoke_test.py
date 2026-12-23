#!/usr/bin/env python3
"""Verify the full edition with one bounded download."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture sparse cells, missing IDs and repeated IDs")
    try:
        items = cli.foods()
        assert len(items) == 1280 and sum(len(i["measures"]) for i in items) == 2854
        assert all(len(m["nutrients"]) == 34 for i in items for m in i["measures"])
        assert [i["row"] for i in items if i["food_id"] is None] == [2160, 2671]
        print("[PASS] live 2021 worksheet, 1280 foods, 2854 measures")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] workbook check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
