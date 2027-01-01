#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


SIZE = "205/55R16"


def check_fixture():
    rows, meta = cli.parse(PAGE, SIZE)
    assert meta["grid_count"] == 2 and meta["partial"] and meta["total"] is None
    assert rows[0]["brand"] == "Example" and rows[0]["model"] == "Model A Set Of 4"
    assert rows[0]["price_label"] == "Now" and rows[0]["listing_price_nzd"] == "349.99"
    assert rows[1]["price_label"] == "From" and rows[1]["listing_price_nzd"] == "1139.99"
    assert rows[1]["size_and_rating"] == "205/55R16 91W"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["225/45R17"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live cards", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
