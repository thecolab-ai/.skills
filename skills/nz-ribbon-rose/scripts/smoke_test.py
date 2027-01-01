#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


URL = cli.BASE + "/product/12/thread"


def check_fixture():
    rows, meta = cli.parse(PAGE, URL)
    assert meta["product"] == "Sample thread"
    assert meta["total"] == 2 and not meta["partial"]
    assert rows[0]["sku"] == "TEST-1" and rows[0]["in_stock"]
    assert rows[1]["price_nzd"] == "3.90" and not rows[1]["in_stock"]


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup([cli.BASE + "/product/34740/dmc-happy-chenille"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"])
    print("[PASS] live options", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
