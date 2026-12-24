#!/usr/bin/env python3
"""Check Gazette result markup, date conversion and live search."""
from pathlib import Path

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
BODY = (FILES / "search.html").read_text()
DETAIL = (FILES / "detail.html").read_text()
ARGS = ["--region", "Waikato", "--beginning", "--page", "2"]
REF = ["--reference", "1ABCDE"]


def fixture():
    _, params, page = cli.arguments(ARGS)
    result = cli.search(BODY, params, page, {})
    row, = result["results"]
    assert row["regions"] == "Wellington" and "Remote / online" in row["labels"]
    assert result["meta"]["total"] == 21 and result["meta"]["next_page"] is None
    item, = cli.detail(DETAIL, REF[1], {})["results"]
    assert item["closes"] == "2026-01-15T15:00:00+13:00"
    assert item["posted"].startswith("2025-12-23")


def main():
    fixture()
    print("[PASS] fixture: second page, remote label and daylight saving")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert 0 < len(result["results"]) <= 20
    print("[PASS] live: Gazette listings", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
