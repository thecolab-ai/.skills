#!/usr/bin/env python3
"""Check offline cases and a live park schedule."""
import argparse

import cli
from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        data = cli.search(argparse.Namespace(park="movieworld", ride=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] live schedule: network error", exc)
        return 0
    except ValueError as exc:
        print("[FAIL] live schedule:", exc)
        return 1
    assert data["meta"]["source_rows"] and data["meta"]["latest_data"]
    meta = data["meta"]
    assert meta["today_confirmed"] == (meta["latest_data"] == meta["queensland_today"])
    print("[PASS] live attractions", meta["source_rows"], "schedule", meta["latest_data"],
          "today confirmed", meta["today_confirmed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
