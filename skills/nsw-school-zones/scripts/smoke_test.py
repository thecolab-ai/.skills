#!/usr/bin/env python3
"""Read the trimmed archive, then look up a point in Sydney."""
import json
from pathlib import Path

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
ZIP = (FILES / "catchments.zip").read_bytes()
DATA = json.loads((FILES / "catalogue.json").read_text())


def fixtures():
    stamp, _ = cli.catalogue(DATA, cli.date(2026, 12, 23))
    found, totals, year = cli.matches(ZIP, 9, (151.052, -33.805), None, stamp)
    assert totals == dict(primary=1, secondary=1, future=1) and year == 2026
    row, = [f["properties"] for f in found]
    assert (row["name"], row["grade_value"]) == ("Cumberland HS", "2027")


def main():
    fixtures()
    print("[PASS] fixture three layers, future year")
    data = cli.lookup(["K", "--point", "151.208", "-33.873", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
    assert any(r["layer"] == "primary" and r["grade_value"] == "Y" for r in data["results"])
    print("[PASS] live Kindergarten", data["meta"]["latest_data"], [r["name"] for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
