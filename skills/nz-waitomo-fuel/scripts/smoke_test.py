#!/usr/bin/env python3
"""Check reduced site records and the live Waitomo finder."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/finder.html").read_text(encoding="utf-8")


def fixtures():
    with patch.object(cli, "MIN_SITES", 3), patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE):
        data = cli.read(["--query", "sample pa"])
        matched = cli.read(["--service", "ev", "--service", "carwash"])
    assert data["meta"]["opening_soon_returned"] == 1 and data["meta"]["returned"] == 1
    row, = data["results"]
    assert row["opening_soon"] and "Opening soon" in row["site_labels"]
    assert row["listed_services"] == ["Diesel", "GoClear", "High-flow Diesel"]
    assert [r["name"] for r in matched["results"]] == ["Sample West"]


def main():
    fixtures()
    print("[PASS] fixture finder flags, opening soon and combined services")
    data = cli.read(["--service", "diesel"])
    if "error" in data:
        err = data["error"]
        if err["code"] in (4, 5):
            print("[SKIP]", err["message"])
            return 0
        print("[FAIL]", err["message"])
        return 1
    assert data["results"] and all("Diesel" in r["listed_services"] for r in data["results"])
    print("[PASS] live finder", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
