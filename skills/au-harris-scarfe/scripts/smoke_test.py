#!/usr/bin/env python3
"""Check substitute listing prices and one live search page."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text(encoding="utf-8")


def check_fixture():
    rows, total, pages, skipped = cli.parse(SAMPLE, "socks")
    assert len(rows) == 2 and total == 5 and pages == 3
    assert rows[0]["sale_aud"] == "$7-$9.99" and rows[0]["friends_aud"] is None
    assert rows[1]["sale_aud"] is None and rows[1]["friends_aud"] == "$25.99"


def main():
    check_fixture()
    print("[PASS] fixture full, range and member prices")
    result = cli.lookup(["socks"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    assert result["meta"]["returned"] == len(result["results"])
    assert result["results"][0]["full_aud"]
    print("[PASS] live AUD product listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
