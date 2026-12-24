#!/usr/bin/env python3
"""Check city and terminal price fixtures, then the live city page."""
from argparse import Namespace
from datetime import datetime
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (ROOT / "city.html").read_text()
TRANSFER = (ROOT / "transfer.html").read_text()


def fixtures():
    args = Namespace(passenger="adult", period="off-peak")
    sample = cli.city(cli.content(SAMPLE), {}, args, datetime(2026, 6, 30))
    row, = sample["results"]
    assert row["gate_pass_aud"] == "18.61" and row["rail_aud"] == "3.03" and row["total_aud"] == "21.64"
    assert "six calendar" not in sample["meta"]["warning"]
    assert cli.transfer(cli.content(TRANSFER), {})["results"][0]["one_way_aud"] == "10.20"
    print("[PASS] fixture fares and components")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["city"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    print("[PASS] live city fares", result["meta"]["source_month"], result["meta"]["total"])
