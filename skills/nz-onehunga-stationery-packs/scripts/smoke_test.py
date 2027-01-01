#!/usr/bin/env python3
"""Check page progression and price/description identity."""
from pathlib import Path
from unittest.mock import patch

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "page.html").read_text(encoding="utf-8")
SECOND = (PAGE.replace("2026", "2027").replace("a1.aspx", "a2.aspx").replace('link">1', 'link">2')
          .replace("page=2", "page=1").replace("Next &gt;", "&lt; Prev"))
DETAIL = (FIX / "pack.html").read_text(encoding="utf-8")


def check_fixture():
    with patch.object(cli, "PAGE_SIZE", 1):
        assert cli.parse_catalogue(PAGE, 1)[0] == 2
        end, (pack,) = cli.parse_catalogue(SECOND, 2)
    assert end == 2 and pack["price_nzd"] == "14.00" and pack["school_year"] == "2027"
    assert cli.description(DETAIL, pack)[1:] == ["2x exercise books", "1x pen"]


def main():
    check_fixture()
    print("[PASS] fixture pack and page checks")
    result = cli.lookup(["2027", "--title", "Remuera"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    print(f"[PASS] live school packs {len(rows)} of {result['meta']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
