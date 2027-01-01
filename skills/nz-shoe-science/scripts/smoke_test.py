#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


SHOE = (FIXTURES / "shoe.html").read_text()


def check_fixture():
    rows, meta = cli.search(PAGE, "A & B", 1)
    assert meta["paging_complete"] and rows[0]["terrain"] == "Trail"
    assert rows[1]["terrain"] is None and rows[0]["name"] == "A & B"
    sizes, info = cli.sizes(SHOE, "test-shoe")
    assert info["width"] == "B - Standard" and info["total"] == 2
    assert sizes[0]["size_us"] == "7" and sizes[0]["available_online"]
    assert not sizes[1]["available_online"] and sizes[1]["price_nzd"] == "280.00"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["sizes", "gel-trabuco-14-women-b-green"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live sizes", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
