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
    acts, updated = cli.parse(sample("acts"), "acts", today)
    assert acts[0]["identifier"] == "act-2026-034" and acts[0]["published"] == "2026-12-23"
    assert updated.date() == today
    rules, _ = cli.parse(sample("rules"), "rules", today)
    assert rules[0]["identifier"] == "sr-2026-102"
    assert rules[-1]["version_date"] == "2026-12-21" and rules[-1]["published"] == "2026-12-18"


def main():
    check_fixture()
    print("[PASS] fixture: both Atom feeds and separate version dates")
    data = cli.run(["recent", "acts"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and all(r["version_date"] for r in data["results"])
    print("[PASS] live: acts feed", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
