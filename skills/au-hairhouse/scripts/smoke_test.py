#!/usr/bin/env python3
"""Check substitute prices and one live salon menu."""
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
XML = (DIR / "stores.xml").read_text(encoding="utf-8")
PAGE = (DIR / "menu.html").read_text(encoding="utf-8")


def check_fixture():
    branch, = cli.directory(XML)
    assert branch["branch"] == "sample-west"
    assert cli.branch_info(PAGE, branch["url"])["postcode"] == "3000"
    rows = cli.prices(PAGE)
    assert len(rows) == 14 and rows[0]["from_aud"] == "50.00"
    assert rows[1]["from_aud"] is None and rows[1]["qualifier"] == "POA"


def main():
    check_fixture()
    print("[PASS] fixture salon menu")
    result = cli.lookup(["menu", "albury"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    assert result["meta"]["currency"] == "AUD" and result["meta"]["name"] == "Hairhouse Albury"
    assert result["results"][0]["qualifier"] in ("from", "POA")
    print("[PASS] live salon prices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
