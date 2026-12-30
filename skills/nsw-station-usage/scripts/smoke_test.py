#!/usr/bin/env python3
"""Check Opal counts and withheld labels."""
import argparse
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/usage.csv").read_bytes()


def fixtures():
    args = argparse.Namespace(month=None, station="unknown")
    data = cli.select(SAMPLE, args, "2027-03", {})
    row, = data["results"]
    assert row["entries"] is None and row["entry_label"] == "Less than 50"
    assert row["exits"] == 115984 and row["month"] == "2026-11"
    assert "no tap off" in data["meta"]["warning"] and "stale" in data["meta"]["warning"]
    print("[PASS] fixture unknown destination, suppression and release lag")


if __name__ == "__main__":
    fixtures()
    data = cli.lookup(["Central Station"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    assert any(r["station"] == "Central Station" and r["month"] == data["meta"]["latest_data"]
               for r in data["results"])
    print("[PASS] live Central Station in", data["meta"]["total"], "listings for", data["meta"]["month"])
