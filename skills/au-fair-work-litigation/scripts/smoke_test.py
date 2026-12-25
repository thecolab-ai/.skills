#!/usr/bin/env python3
"""Check the published annual Fair Work litigation page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--year", "2025", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert not data["meta"]["partial"] and data["results"]
    assert len(data["results"]) == data["meta"]["annual_entries"]
    print("[PASS] live Fair Work annual outcomes", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
