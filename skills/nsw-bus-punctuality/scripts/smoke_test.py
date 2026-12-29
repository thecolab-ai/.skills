#!/usr/bin/env python3
"""Verify physical cell positions, overlapping contracts and a live monthly release."""
import argparse
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/outer.json").read_text())


def fixtures():
    args = argparse.Namespace(month="2024-07", area="outer", contract=None, operator="busways")
    rows = [(n, dict(pairs)) for n, pairs in SAMPLE]
    data = cli.parse(rows, args, "2025-03", {})
    assert "stale" in data["meta"]["warning"]
    assert [(r["cell"], r["on_time_percent"]) for r in data["results"]] == [("J138", 97.6), ("J139", 95.8)]
    print("[PASS] two Busways contracts in July 2024")


if __name__ == "__main__":
    fixtures()
    data = cli.lookup(["sydney"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    assert any(r["on_time_percent"] is not None for r in data["results"])
    print("[PASS] Sydney", data["meta"]["latest_data"], data["meta"]["total"], "contracts")
