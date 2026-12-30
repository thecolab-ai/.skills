#!/usr/bin/env python3
"""Check stock labels offline and read one product."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/stock.html").read_text(encoding="utf-8")
PATH = "/Product/123/sample-bike"


def check_fixture():
    rows, detail = cli.parse(SAMPLE, PATH)
    assert detail["locations"] == 2 and detail["variations"] == 2
    assert [r["stock"] for r in rows] == ["Out of stock", "Low Stock", "In stock", "Out of stock"]
    assert rows[1]["variation"] == "Sample S" and rows[2]["logistics_centre"]


def main():
    check_fixture()
    print("[PASS] fixture sizes, location and stock indicators")
    result = cli.lookup([cli.BASE + "/Product/654222/merida-big-nine-200-matt-grey"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    info = result["meta"]
    assert len(result["results"]) + info["skipped_count"] == info["total"] > 1
    print("[PASS] live product and stock tables", info["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
