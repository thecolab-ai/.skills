#!/usr/bin/env python3
"""Check an example and a live sale grid."""
from pathlib import Path
import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html"
PAGE = FILE.read_text(encoding="utf-8")


def check_fixture():
    rows, m = cli.parse(PAGE, 2)
    assert m["paging_complete"] and m["next_page"] is None and not m["partial"]
    assert m["returned"] == 2 and m["total"] == 14
    assert rows[0]["sale_nzd"] == "12.00" and rows[0]["regular_nzd"] == "20.00"
    assert rows[0]["sold_out_label"] == "Sold out" and rows[0]["labels"] == "ONLINE OFFER"
    assert rows[1]["sold_out_label"] is None


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["--page", "3"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["returned"] and rows[0]["url"].startswith(cli.BASE)
    print("[PASS] live", len(rows), "of", data["meta"]["total"], "skipped", data["meta"]["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
