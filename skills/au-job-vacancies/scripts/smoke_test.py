#!/usr/bin/env python3
"""Check the August 2026 excerpt before a live survey lookup."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/release.html").read_text()
TODAY = date(2026, 12, 23)


def fixtures():
    data = cli.parse(SAMPLE, None, TODAY)
    assert data["meta"]["latest_data"] == "2026-08" and data["meta"]["released"] == "2026-10-01"
    assert data["meta"]["next_release"] == "2027-01-13"
    assert data["meta"]["total"] == len(data["results"]) == 8
    assert data["results"][0] == dict(state="NSW", total=96.5, private=83.7, public=12.7)
    assert data["results"][-1] == dict(state="ACT", total=6.1, private=4.2, public=2.0)


def main():
    fixtures()
    print("[PASS] fixture survey period, dates and original estimates")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 8 and data["meta"]["adjustment"] == "original"
    assert all(r["total"] > 0 for r in data["results"])
    print("[PASS] live eight jurisdictions", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
