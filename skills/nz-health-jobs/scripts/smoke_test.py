#!/usr/bin/env python3
"""Check both listing link formats and the live Health NZ job feed."""
from datetime import date
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/jobs.json").read_text()
DAY = date(2026, 12, 23)


def fixture():
    (first, second), skipped = cli.listings(json.loads(SAMPLE), DAY)
    assert not skipped
    assert first["title"] == "Registered Nurse - Māori health" and first["url"].endswith("/jobs/19739/EX-123")
    assert first["closes"] == "2099-01-01" and not first["closing_date_past"]
    assert second["region"] is None and second["district"] is None
    assert second["url"].endswith("&in_jnCounter=100001") and second["closing_date_past"]


def main():
    fixture()
    print("[PASS] fixture")
    data = cli.run([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    meta = data["meta"]
    assert meta["feed_total"] - meta["skipped_count"] == meta["total"] >= len(data["results"])
    assert data["results"] or (not meta["feed_total"] and "No jobs listed" in meta["notice"])
    print("[PASS] live Health NZ advertisements", meta["total"], "skipped", meta["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
