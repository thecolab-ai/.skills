#!/usr/bin/env python3
"""Fixture check, then one live read of the newest month."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTAGE = {4, 5}


def main() -> int:
    offline = subprocess.run([sys.executable, str(HERE / "test_offline.py"), "-q"], capture_output=True, text=True, timeout=60, check=False)
    if offline.returncode:
        print("[FAIL] fixture trade files\n" + offline.stderr[-1500:])
        return 1
    print("[PASS] fixture trade files: columns, totals, units, missing months")

    live = subprocess.run(
        [sys.executable, str(HERE / "cli.py"), "trade", "--product", "lamb", "--by", "country", "--limit", "3", "--json"],
        capture_output=True, text=True, timeout=80, check=False,
    )
    data = json.loads(live.stdout)
    if live.returncode in OUTAGE:
        print(f"[SKIP] live trade: network error: {data['error']['message'][:200]}")
        return 0
    if live.returncode:
        print(f"[FAIL] live trade: {data['error']['message'][:300]}")
        return 1
    top = data["results"][0]
    assert top["value_nzd"] > 0 and top["quantity_unit"] == "kilograms" and top["average_value_nzd_per_unit"] > 0, top
    assert data["meta"]["latest_data"] >= "2026-11" and data["meta"]["retrieved_at"].endswith("Z"), data["meta"]
    print(f"[PASS] live lamb exports for {data['meta']['latest_data']}, {data['meta']['rows_found']} countries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
