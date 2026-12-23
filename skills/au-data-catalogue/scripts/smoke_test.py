#!/usr/bin/env python3
"""Check a trimmed catalogue page and a bounded live search."""
import json
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/rainfall.json"
    page = json.loads(path.read_text(encoding="utf-8"))
    rows, paging = cli.parse_page(page, 1, 1)
    assert paging["total"] == 1577 and paging["next_offset"] == 2 and not paging["complete"]
    row, = rows
    assert row["resource_count"] == 13 and not row["resources_complete"]
    assert len(row["resources"]) == 5 and row["resources"][1]["format"] == "GEOTIFF"
    assert row["metadata_modified"] == "2026-05-22T19:03:04.877572"
    assert row["licence"] == "Creative Commons Attribution 3.0 Australia"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture paging, date, licence and resource preview")
    result = cli.lookup(["search", "rainfall", "--limit", "1"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = result["results"]
    assert row["title"] and row["organisation"] and row["dataset_url"].startswith("https://data.gov.au/data/dataset/")
    assert result["meta"]["total"] >= 1
    print("[PASS] live catalogue count, publisher and dataset link")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
