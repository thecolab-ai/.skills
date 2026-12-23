#!/usr/bin/env python3
"""Check an offline seasonal boundary and one live calendar."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture calendar event dates, month and NZ offsets")
    result = cli.read(["--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live calendar", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if (not rows or len(rows) != result["meta"]["upcoming"]
            or any(r["zone"] not in {"NZDT", "NZST"} or not r["title"] for r in rows)):
        print("[FAIL] live calendar count or time zone")
        return 1
    print("[PASS] live calendar", len(rows), "upcoming releases with NZ times")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
