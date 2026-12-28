#!/usr/bin/env python3
"""Read one DGR listing and check published entity matches."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["funds", "--name", "library", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert data["meta"]["report_rows"] >= data["meta"]["total"] > 0
    assert all("library" in (r["entity_name"] + " " + (r["fund_name"] or "")).lower() for r in data["results"])
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"], "library matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
