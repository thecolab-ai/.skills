#!/usr/bin/env python3
"""Check split and merged location columns, then the live table."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/shuttles.html").read_text()


def fixture():
    rows, meta = cli.parse(SAMPLE)
    assert [r["location"] for r in rows] == ["Sample Bay", "East", "Kākā", "Test Island", "West Ridge"]
    assert rows[3]["region"] == "Example" and rows[3]["regional_phone"] == "0800 000 001"
    assert rows[4]["region"] == "Other & West" and rows[4]["regional_phone"] == "0800 000 0002"
    assert "example hours" in meta["phone_hours"] and meta["general_phone"] == "0800 0000 000"


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live Shuttle locations", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
