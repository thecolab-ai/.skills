#!/usr/bin/env python3
"""Check Federal Court publication dates in the register."""
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "feed.xml"


def check_fixture():
    rows, age = cli.parse(SAMPLE.read_text(), datetime(2026, 12, 24, tzinfo=timezone.utc))
    assert age.days == 0 and len(rows) == 2
    assert rows[0]["citation"] == "[2026] FCA 2058"
    assert rows[1]["court"] == "FCAFC" and "fcafc0169" in rows[1]["url"]


def main():
    check_fixture()
    print("[PASS] fixture: aligned citations and RSS links")
    data = cli.run(["--limit", "3"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and data["results"][0]["published_at"] == data["meta"]["latest_data"]
    print("[PASS] live:", data["meta"]["total"], "entries through", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
