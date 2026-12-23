#!/usr/bin/env python3
"""Check all by-line schemas and a live monthly train sample."""
import argparse
from datetime import date
from pathlib import Path

import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests/fixtures"
TODAY = date(2026, 12, 23)


def fixtures():
    for mode, line, field, expected in [
        ("vline", "geelong", "# cancelled (V/Line)", 152),
        ("train", "Glen Waverley", "% ontime (Train|dest)", 97.8),
        ("tram", "96", "% public punctuality (MR5)", 88.88),
        ("bus", "140", "% ontime (ArrDep|tp)", None),
    ]:
        args = argparse.Namespace(mode=mode, line=line, month=None)
        result = cli.select((SAMPLES / (mode + ".csv")).read_text(), args, TODAY, {})
        assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
        row, = result["results"]
        assert row["metrics"][field] == expected
        assert (field in row["unknown"]) == (expected is None)
        print("[PASS] fixture", mode, line)


if __name__ == "__main__":
    fixtures()
    data = cli.run(["train", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live train", data["meta"]["latest_data"], data["meta"]["total"])
