#!/usr/bin/env python3
"""Read public skating prices."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture family, unlimited and group prices")
    data = cli.lookup(["botany", "skating", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if len(rows) + data["meta"]["skipped_count"] != data["meta"]["total"] or not any(r["price"] for r in rows):
        print("[FAIL] live ice skating or prices missing")
        return 1
    print("[PASS] live Botany skating rates", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
