#!/usr/bin/env python3
"""Check all feed formats offline, then one live feed."""
from datetime import date
from pathlib import Path

import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def sample(key):
    return (SAMPLES / (cli.FEEDS[key][0] + ".xml")).read_text(encoding="utf-8")


def check_fixture():
    today = date(2026, 12, 23)
    bills, updated = cli.parse(sample("bills"), "bills", today)
    assert bills[0]["identifier"] == "bill-2025-048" and bills[0]["published"] == "2026-12-03"
    assert updated.isoformat() == "2026-12-03T00:00:00+10:00"
    laws, _ = cli.parse(sample("as-made"), "as-made", today)
    assert laws[0]["version_date"] is None and laws[1]["identifier"] == "sl-2026-0182"
    versions, _ = cli.parse(sample("in-force"), "in-force", today)
    assert versions[-1]["version_date"] == "2026-12-15" and versions[-1]["published"] == "2026-12-16"


def main():
    check_fixture()
    print("[PASS] fixture: all three Atom formats and separate version dates")
    data = cli.run(["recent", "in-force"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and all(r["version_date"] for r in data["results"])
    print("[PASS] live: in-force feed", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
