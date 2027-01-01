#!/usr/bin/env python3
"""Check embedded tables and a published trade."""
from pathlib import Path
import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FILES / "trade.html").read_text()
INDEX = (FILES / "index.html").read_text()


def fixture():
    item = cli.index(INDEX)["example"]
    rows, meta = cli.fees(PAGE, item["trade"])
    assert not meta["partial"] and meta["duration"] == "1 - 2 years"
    assert rows[1]["first_year"] is None and rows[1]["remaining_years"] == "$123 each"
    assert rows[2] == dict(optional_strands="Sample", charge="No extra charge")


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run(["flooring"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["meta"]["trade"] == "Flooring" and data["results"]
    print("[PASS] live Flooring rows", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
