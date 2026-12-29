#!/usr/bin/env python3
"""Read one complete historical period from the current daily capture export."""
import cli


def main():
    data = cli.lookup(["--period", "2025"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["paging_complete"] and not m["skipped"] and m["total_captures"] > 0
    assert all(r["first"].startswith("2025-") and r["first"] <= r["last"] for r in data["results"])
    print("[PASS]", m["workbook_rows"], "daily records,", m["total_captures"], "captures in 2025")


if __name__ == "__main__":
    raise SystemExit(main())
