#!/usr/bin/env python3
"""Check one directory card and a live regional query."""
from pathlib import Path

import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/results.html").read_text()
ARGS = ["foodbank", "--region", "Auckland", "--page", "2"]


def fixture():
    result = cli.parse(BODY, cli.arguments(ARGS), {})
    row, = result["results"]
    assert row["name"] == "Hills Church Foodbank" and row["id"] == "FSD0003660"
    assert row["url"].endswith("viewprovider.htm?id=3660")
    assert row["updated"] == "2026-06-26" and row["local_tag"]
    assert row["phone"] is None and row["address"].startswith("179 Hillsborough Road")
    assert row["excerpt"] == "Example collection & request details..."
    assert row["notes"][-1] == "No referral required."
    assert result["meta"]["complete"] and result["meta"]["next_page"] is None


def main():
    fixture()
    print("[PASS] fixture: provider, date, service notes, local tag and last page")
    result = cli.run(["foodbank", "--region", "Wellington"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    meta = result["meta"]
    assert meta["region"] == "Wellington" and 0 < len(result["results"]) <= meta["total"]
    print("[PASS] live: Wellington foodbank matches", meta["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
