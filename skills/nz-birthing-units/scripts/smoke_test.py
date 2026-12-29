#!/usr/bin/env python3
"""Check region selector and category grids."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/region.html").read_text()
SELECTOR = (Path(__file__).resolve().parents[1] / "tests/fixtures/selector.html").read_text()


def fixture():
    assert cli.regions(SELECTOR)[1]["url"].endswith("/37")
    rows = cli.parse(BODY, "Northland")
    assert rows[0]["name"] == "Kaitaia Hospital" and rows[0]["category"] == "Birthing Units"
    assert rows[1]["category"] == "Hospitals" and rows[1]["name"] == "Whangārei Hospital"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--region", "Wairarapa"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all(row["url"].startswith(cli.BASE) for row in result["results"])
    print("[PASS] live Wairarapa facilities", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
