#!/usr/bin/env python3
"""Exercise the trimmed grid before checking the live source once."""
from pathlib import Path
import sys
import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "grid.html"


def check_fixture():
    page = SAMPLE.read_text(encoding="utf-8")
    rows, conditions, skipped = cli.parse(page)
    assert not skipped and "Thursday" in conditions
    assert [(r["price_nzd"], r["previous_nzd"]) for r in rows] == [
        ("22.99", None), ("13.99", "27.99")]
    assert rows[1]["name"] == "Lime Finger 1.3L"
    for broken in (page.replace("</span>", "", 1), page.replace("22.99", "TBC"),
                   page.replace(" per item", " per kg", 1)):
        good, _, skipped = cli.parse(broken)
        assert good == rows[1:] and skipped == [{"position": 1, "item_number": "273119"}]
    return page


def main():
    check_fixture()
    print("[PASS] fixture prices, visibility, conditions and skipped cards")
    doc = cli.lookup([])
    if "error" in doc:
        error = doc["error"]
        if error["code"] in (4, 5) and "404" not in error["message"] and "410" not in error["message"]:
            print("[SKIP] network error", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    m = doc["meta"]
    assert doc["results"] and m["returned"] + m["skipped_count"] == m["grid_count"]
    assert all(r["url"].startswith(cli.BASE + "/") for r in doc["results"])
    print("[PASS] live grid", m["returned"], "verified,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
