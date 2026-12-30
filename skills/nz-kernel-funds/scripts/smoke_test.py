#!/usr/bin/env python3
"""Check Kernel fixtures and one live table."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture fund tables, boundaries and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["results"] and data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert all(r["fund_url"] and r["name"] for r in data["results"])
    print("[PASS] live Kernel", data["meta"]["returned"], data["meta"]["latest_data"],
          "skipped", data["meta"]["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
