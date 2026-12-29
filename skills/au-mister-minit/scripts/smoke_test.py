#!/usr/bin/env python3
"""Check page structure and one branch."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/branch.html").read_text()


def fixture():
    row = cli.branch(PAGE, {"url": cli.PREFIX + "branch-example"})
    assert row["regular_hours_local"]["Friday"] == "07:00 – 16:00"
    assert row["regular_hours_local"]["Sunday"] is None
    assert row["categories"] == ["Shoe repair shop", "Engraver"]
    assert row["address"] == "Example Centre, QLD 4000, AU"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture regular hours, address and categories")
    data = cli.lookup(["branch", "elizabeth-city-centre"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    item, = data["results"]
    assert item["country"] == "AU" and item["address"] and len(item["regular_hours_local"]) == 7
    print("[PASS] live", item["name"])
