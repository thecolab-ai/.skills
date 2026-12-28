#!/usr/bin/env python3
"""Check the game labels and a live suggestion and edition."""
from datetime import datetime, timezone
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "game.html").read_text()
DATA = json.loads((FIX / "listing.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture():
    items, skipped = cli.suggestions(DATA)
    assert not skipped
    item, = items
    row, stamp = cli.edition(DATA, item["handle"], NOW)
    result = cli.labels(PAGE, item["url"], row)
    assert result["price_aud"] == "42.95" and result["release"] == "Q3 2027" and stamp.endswith("+11:00")
    assert result["button"] == "Pre-order" and result["players"] == "3-6" and "available" not in item


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture edition and pre-order")
    for args in (["search", "wingspan"], ["game", "wingspan-board-game"]):
        data = cli.lookup(args)
        if "error" in data:
            error = data["error"]
            skipped = error["code"] in (4, 5)
            print("[SKIP]" if skipped else "[FAIL]", error["message"])
            raise SystemExit(0 if skipped else 1)
        assert data["results"]
        if args[0] == "game":
            assert data["results"][0]["players"]
        print("[PASS] live", args[0], data["meta"]["returned"])
