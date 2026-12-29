#!/usr/bin/env python3
"""Check the current report and an AustralianSuper search."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--name", "AustralianSuper", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert data["meta"]["report_rows"] >= data["meta"]["total"] > 0
    assert all(r["usi"] and "australiansuper" in (r["fund"] + r["product"]).lower() for r in data["results"])
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"], "matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
