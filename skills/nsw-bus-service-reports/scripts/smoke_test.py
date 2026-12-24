#!/usr/bin/env python3
"""Check published flags, blank placeholders and live regional coverage."""
from argparse import Namespace
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/months.json").read_text())


def fixtures():
    rows = [(n, dict(cells)) for n, cells in SAMPLE]
    data = cli.parse(rows, Namespace(region=None, month=None, all=False), date(2027, 4, 1), {})
    assert data["meta"]["latest_data"] == "2026-11" and "stale" in data["meta"]["warning"]
    assert data["meta"]["blank_months_excluded"]["GS"] == ["2026-12"]
    assert data["results"][0]["untracked_percent"] == 5.0
    assert data["results"][1]["complaints_per_100k_boardings"] == 34
    print("[PASS] reported months and blank placeholders")


if __name__ == "__main__":
    fixtures()
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert {r["region"] for r in result["results"]} == {"GS", "ROM"}
    print("[PASS] live regions", result["meta"]["latest_data"], result["meta"]["total"])
