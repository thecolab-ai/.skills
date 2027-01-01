#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


def check_fixture():
    rows, meta = cli.parse(PAGE, "A & B", 1)
    assert meta["paging_complete"] and meta["total"] == 2
    assert rows[0]["price_nzd"] == "30.00" and rows[0]["copy_id"] == "x01/25"
    assert rows[0]["title"] == rows[1]["title"] == "A & B"
    assert rows[1]["price_nzd"] == "1200.50" and rows[1]["author"] is None
    assert rows[0]["publisher_line"] == "Example Press 2018"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["tramping"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live tramping", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
