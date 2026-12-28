#!/usr/bin/env python3
"""Check a category and the specifications of a single tent."""
from datetime import date
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "category.html").read_text()
TENT = (FIXTURES / "tent.html").read_text()


def fixture():
    index, total, pages, skipped = cli.listing(PAGE, cli.ROOT + "gear/camping/tents-hammocks/", 2)
    assert total == 25 and pages == 2 and len(index) == 1 and not skipped
    row = cli.detail(TENT, index["example-tent"], date(2026, 12, 30))
    assert row["offer"]["price_aud"] == "199.00"
    assert [f["value"] for f in row["specifications"][2:]] == ["1.36kg", "1.54kg", "2.95m²"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture weights and floor area")
    data = cli.lookup(["tents", "--item", "msr-hubba-hubba-lt-2-person-tent-sandstone"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    item, = data["results"]
    assert item["offer"] and any(f["label"] == "Packed Weight" for f in item["specifications"])
    print("[PASS] live", item["title"], item["offer"]["price_aud"], "AUD")
