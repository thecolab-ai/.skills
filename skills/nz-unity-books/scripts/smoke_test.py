#!/usr/bin/env python3
"""Check trimmed page structures offline, then one homepage and one detail page."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def sample(name):
    return (FIXTURES / name).read_bytes()


def check_fixture():
    for url, name in ((cli.BASE + "/", "grid.html"), (cli.PRODUCT + "sample-example", "book.html")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample(name), "text/html", url)):
            rows = cli.read(url)
        assert len(rows) == 1
        assert rows[0]["title"] == "Sample & Example"
        assert rows[0]["url"] == cli.PRODUCT + "sample-example"
    assert rows[0]["auckland"] == "IN STOCK"
    assert rows[0]["wellington"] == "ON ITS WAY"
    assert rows[0]["price_nzd"] == "35.00"
    assert rows[0]["published"] == "Aug 2026"


def main():
    check_fixture()
    print("[PASS] fixture duplicate cards and distinct store labels")
    for command in (["covers"], ["book", "millie-from-milford"]):
        result = cli.lookup(command)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", command[0], error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and len(rows) == result["meta"]["total"]
        if command[0] == "book":
            assert rows[0]["isbn"] == "9781991142504"
            assert rows[0]["auckland"] and rows[0]["wellington"]
        else:
            assert all(row["handle"] for row in rows)
        print(f"[PASS] live {command[0]} returned {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
