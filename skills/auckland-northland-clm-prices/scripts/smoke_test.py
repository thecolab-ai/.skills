#!/usr/bin/env python3
"""Check parallel pass tables and a live price page."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/prices.html").read_text(encoding="utf-8")


def fixture():
    (adult, child, visit), meta = cli.parse(PAGE, "cameron")
    assert meta["total"] == 3 and not meta["partial"] and len(meta["notes"]) == 2
    assert adult["rates"][1] == {"column": "10-Pass Price", "listed": "$68.00"}
    assert visit["rates"][0] == {"column": "Adult Swim", "listed": "$67.00"}
    assert child["rates"][0]["listed"] == "Free" and child["rates"][1]["listed"] == "–"
    assert "different" in meta["warnings"][1]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup(["cameron"])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert 0 < meta["returned"] <= meta["total"]
        print("[PASS] rates", meta["returned"], "verified", meta["skipped_count"], "skipped")
