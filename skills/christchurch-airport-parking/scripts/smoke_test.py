#!/usr/bin/env python3
"""Exercise the five tariff grids with substitute prices and one live GET."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/rates.html").read_text()


def fixtures():
    rows = cli.parse(SAMPLE)
    assert len(rows) == 43 and rows[0]["drive_up_rate"] == "$10.50"
    assert rows[-1]["drive_up_rate"] == "+$1.25 per day"
    assert sum(r["additional_per_day_or_part"] for r in rows) == 5


def main():
    fixtures()
    print("[PASS] fixture all five drive-up grids")
    data = cli.read([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 43 and data["meta"]["paging_complete"]
    print("[PASS] live 43 CHC price bands")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
