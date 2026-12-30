#!/usr/bin/env python3
"""Verify the current public list of NSW convictions."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--limit", "2", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert data["results"] and not data["meta"]["partial"]
    assert all(r["heading"] and r["paragraphs"] for r in data["results"])
    print("[PASS] live SafeWork NSW", data["meta"]["latest_data"], data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
