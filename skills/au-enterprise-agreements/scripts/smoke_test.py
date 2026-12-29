#!/usr/bin/env python3
"""Check one annual FWC workbook without depending on live counts."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["2025", "--title", "Woolworths", "--json"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live", error["message"])
        return 0 if skipped else 1
    assert all("woolworths" in row["title"].casefold() for row in data["results"])
    assert data["meta"]["period_end"].startswith("2025-") and data["meta"]["total"]
    print("[PASS] live annual report", data["meta"]["total"], "matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
