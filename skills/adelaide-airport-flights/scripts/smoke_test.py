#!/usr/bin/env python3
"""Check a rollover, cancellation and the live domestic arrivals board."""
from datetime import date
import json
from pathlib import Path
import cli

SKILL = Path(__file__).resolve().parents[1]
ITEMS = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())


def fixture():
    a, b = cli.parse(ITEMS, "A", "I", date(2026, 10, 4))
    assert a["via"] == "Transit City" and a["estimated"].startswith("2026-10-05") and not a["status_label"]
    assert b["status_label"] == "CANCELLED" and b["gate"] is None and b["estimated"] is None
    print("[PASS] fixture via, next-day estimate, blank status and cancellation")


if __name__ == "__main__":
    fixture()
    data = cli.lookup(["arrivals", "domestic"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(int(not skip))
    meta = data["meta"]
    assert meta["total"] == len(data["results"]) > 0 and meta["paging_complete"]
    print("[PASS] live ADL domestic arrivals", meta["total"], meta["latest_data"])
