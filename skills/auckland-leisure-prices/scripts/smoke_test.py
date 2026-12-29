#!/usr/bin/env python3
"""Check example tables and a published pool price."""
from pathlib import Path
from unittest.mock import patch
import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html"
    page = path.read_text(encoding="utf-8")
    with patch.object(cli, "COUNTS", (2, 2, 3)):
        rows = cli.parse(page)
        assert rows[0]["prices"]["Casual"] == "$4.50"
        assert rows[2]["prices"]["Price per session"] is None
    return page


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup(["--centre", "Albany", "--item", "Adult Swim"])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert data["results"][0]["prices"]["Casual"].startswith("$")
        print("[PASS] live Albany adult swim", data["results"][0]["prices"])
