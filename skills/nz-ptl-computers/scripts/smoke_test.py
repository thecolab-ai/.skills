#!/usr/bin/env python3
"""Check displayed range, linked SKU, stock and price."""
from pathlib import Path

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/category.html").read_text(encoding="utf-8")


def check_fixture():
    rows, meta = cli.parse(PAGE, "Power Adapter", 2, "a42")
    assert rows[0]["stock_label"] == "30+" and rows[0]["price_ex_gst"] == "28.69"
    assert meta["next_page"] is None and not meta["paging_complete"]


def main():
    check_fixture()
    print("[PASS] fixture final page and stock label")
    result = cli.lookup(["laptop"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows) == result["meta"]["last"]
    print(f"[PASS] live laptop first page returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
