#!/usr/bin/env python3
"""Fixture checks, then one live read of the three timetables."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture timetables, odd pages and errors")
    data = live("timetables", "latest")
    if data:
        assert data["results"] and all(r["out_now"] for r in data["results"]), data
        print(f"[PASS] live timetables, {len(data['results'])} series")
        for warning in data.get("warnings", []):
            print(f"[SKIP] live: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
