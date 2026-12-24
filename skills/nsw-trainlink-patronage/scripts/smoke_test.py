#!/usr/bin/env python3
"""Check reporting months across the July financial year boundary."""
import argparse
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/journeys.json").read_text())


def fixtures():
    months = cli.dates(SAMPLE["1"], SAMPLE["2"])
    assert months["D"] == "2021-07" and months["BK"] == "2026-06"
    assert months["BL"] == "2026-07" and months["BP"] == "2026-11"
    rows = {str(i): {k[:-len(n)]+str(i): v.strip() for k, v in cells.items()}
            for i, (n, cells) in enumerate(SAMPLE.items(), 1)}
    args = argparse.Namespace(month=None, service="330", text=None)
    data = cli.parse(rows, args, "2027-03", {})
    row, = data["results"]
    assert row["trip_label"] == "0-10" and row["estimated_trips"] is None
    assert row["month"] == "2026-11" and "stale" in data["meta"]["warning"]
    print("[PASS] financial years, withheld journeys and reporting lag")


if __name__ == "__main__":
    fixtures()
    data = cli.lookup(["--service", "ST21"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    row, = data["results"]
    assert row["service"] == "ST21" and row["mode"] == "Train"
    print("[PASS] ST21", row["month"], row["trip_label"], "of", data["meta"]["total"], "services")
