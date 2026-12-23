#!/usr/bin/env python3
"""Check both listing formats offline and sample one live page."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/jobs.html"
ARGS = ["--keywords", "analyst", "--location", "Auckland", "--page", "2"]


def fixture():
    result = cli.parse_page(SAMPLE.read_text(), *cli.arguments(ARGS), date(2026, 12, 24), {})
    assert result["meta"]["total"] == 22 and result["meta"]["complete"]
    first, second = result["results"]
    assert first["url"].endswith("&in_jnCounter=123") and first["closing"] == "2027-01-10"
    assert second["url"].endswith("/jobs/Auckland/DEMO-123")
    assert second["title"] == "Analyst, Test & Review" and second["location"] == "Tāmaki Makaurau"


def main():
    fixture()
    print("[PASS] fixture: second page, dates and both link formats")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"][0]["title"] and result["meta"]["total"] >= len(result["results"])
    assert result["meta"]["first"] == 1 and result["meta"]["latest_data"]
    print("[PASS] live: first page of", result["meta"]["total"], "jobs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
