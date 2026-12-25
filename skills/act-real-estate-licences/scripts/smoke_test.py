#!/usr/bin/env python3
"""Check public corporate licence rows and a live exact lookup."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/companies.json").read_text())


def fixtures():
    row, = cli.parse(SAMPLE[:1], "18400161", "agent", 1)
    assert row["issue_date"] == "2025-07-01"
    assert row["expiry_date"] == "2028-06-30"
    assert row["organisation_type"] == "Organisation" and row["licence_class"] is None
    other, = cli.parse(SAMPLE[1:], "18404364", "agent", 1)
    assert other["issue_date"] == "2025-12-24"


def main():
    fixtures()
    print("[PASS] fixture corporate dates and missing class")
    data = cli.lookup(["18400161", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["licence_number"] == "18400161" and r["licence_type"] for r in data["results"])
    print("[PASS] live agent register", data["meta"]["latest_data"], data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
