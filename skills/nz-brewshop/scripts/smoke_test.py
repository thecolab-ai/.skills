#!/usr/bin/env python3
"""Check a trimmed final page and a live kegging grid."""
from pathlib import Path
import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html"
PAGE = FILE.read_text(encoding="utf-8")


def check_fixture():
    rows, m = cli.parse(PAGE, "specials", 2)
    assert m["paging_complete"] and m["next_page"] is None and not m["partial"]
    assert m["returned"] == 2 and m["total"] is None
    assert rows[0]["displayed_nzd"] == "95.61" and rows[0]["order_label"] == "Add to Cart"
    assert rows[1]["displayed_nzd"] == "1213.04" and rows[1]["order_label"] == "Out of stock"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["kegging"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["returned"] and rows[0]["url"].startswith(cli.BASE)
    print("[PASS] live", len(rows), "skipped", data["meta"]["skipped_count"], rows[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
