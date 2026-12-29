#!/usr/bin/env python3
"""Real card fixtures and one Treasury index request."""
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def card(name):
    return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")


def check_fixture():
    opened = cli.parse_card(card("open"))
    closed = cli.parse_card(card("closed"))
    assert opened["published_status"] == "Open" and opened["closes"] == "2027-02-05"
    assert "Australia's payments system" in opened["title"]
    assert closed["published_status"] == "Closed" and closed["opens"] == "2026-11-30"
    assert closed["url"].endswith("/c2026-825256")


def main():
    check_fixture()
    print("[PASS] fixture: dates, status, titles and links")
    data = cli.run(["search"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["results"] and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["scanned"]
    assert max((r["opens"] for r in data["results"] if r["opens"]), default=None) == data["meta"].get("latest_data")
    print("[PASS] live: Treasury first page", data["meta"]["scanned"], "of", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
