#!/usr/bin/env python3
"""Check charge units and optional scan types."""
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text(encoding="utf-8")


def check_fixture():
    with patch.object(cli, "FORMATS", {"35mm": 1, "APS": 1}):
        (one, two), extras, terms = cli.parse(PAGE)
    assert one["prices"]["Develop only"] == "$9"
    assert two["film"] == "APS" and two["prices"]["TIFF"] is None
    assert "per order" in extras[1] and "includes developing" in terms


def main():
    check_fixture()
    print("[PASS] fixture scan names and optional prices")
    result = cli.lookup(["110"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert len(rows) == 2 and all(r["prices"]["Standard scan"] for r in rows)
    print("[PASS] live 110 of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
