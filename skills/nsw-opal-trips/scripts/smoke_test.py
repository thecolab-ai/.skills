#!/usr/bin/env python3
"""Check fractional Opal estimates offline, then one live month."""
import argparse
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/opal.csv"


def fixtures():
    args = argparse.Namespace(month=None, mode="metro", card="adult")
    data = cli.select(SAMPLE.read_text(), args, date(2026, 12, 23), {})
    assert data["meta"]["latest_data"] == "2026-11" and data["meta"]["total"] == 10
    assert data["results"] == [dict(month="2026-11", card_type="Adult", travel_mode="metro",
                                    estimated_trips="2587524.39")]
    print("[PASS] out-of-order months and fractional trips")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    print("[PASS] live Opal rows", result["meta"]["latest_data"], result["meta"]["total"])
