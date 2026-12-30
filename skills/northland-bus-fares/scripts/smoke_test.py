#!/usr/bin/env python3
"""Check all table shapes offline, then one route online."""
from pathlib import Path
import cli


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = [(root / name).read_text(encoding="utf-8") for name in ("route.html", "matrix.html", "city.html")]
    for page, service in zip(pages, ("hikurangi", "mid-north-2", "citylink")):
        rows, _, notes = cli.parse(page, service)
        assert rows and "off-peak" in notes
    return pages


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup(["hikurangi"])
    if "error" in data:
        error = data["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert data["results"][0]["fares"]["ONE WAY"].startswith("$")
        print("[PASS] live Hikurangi fare", data["results"][0])
