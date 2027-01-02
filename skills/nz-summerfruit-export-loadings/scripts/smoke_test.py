#!/usr/bin/env python3
"""Fixture checks, then a bounded live check of the current and the previous season."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture tables, seasons, odd pages and errors")
    now = live("loadings", "loadings")
    if now:
        assert now["results"] and all(r["season_to_date_kg"] is not None for r in now["results"]), now
        print(f"[PASS] live loadings, week ending {now['meta']['latest_data']}")
    seasons = live("seasons", "seasons")
    if seasons and len(seasons["results"]) > 1:
        old = live("earlier season", "destinations", "--season", seasons["results"][1]["season"])
        if old:
            assert old["results"], old
            print(f"[PASS] live destinations for {old['meta']['season']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
