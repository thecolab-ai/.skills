#!/usr/bin/env python3
"""Check both open activity feeds against their published counts."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "activities.json"


def check_fixture():
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    today = date(2026, 12, 23)
    health = cli.parse(sample["health"], "health", 1, today)
    tga = cli.parse(sample["tga"], "tga", 2, today)
    assert len(health) == 1 and len(tga) == 2
    assert tga[0]["end_date"] == health[0]["end_date"] == "2027-01-15"
    assert tga[1]["end_date"] == "2100-01-01"


def main():
    check_fixture()
    print("[PASS] fixture: both hubs and long-running activities")
    data = cli.run(["find"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    for hub, source in data["meta"]["sources"].items():
        assert sum(r["hub"] == hub for r in data["results"]) == source["total"]
    print("[PASS] live:", data["meta"]["total"], "public activities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
