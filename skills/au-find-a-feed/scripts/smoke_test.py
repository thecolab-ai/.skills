#!/usr/bin/env python3
"""Check an offline service and a single live category."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def check_fixture():
    doc = (FIXTURES / "service.html").read_text()
    with patch.object(cli, "fetch", return_value=doc):
        data = cli.request(["details", "food-pantries/west-town", "--json"])
        assert data["meta"]["source_url"] == cli.ROOT + "food-pantries/west-town/"
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["updated_at"] is None
        assert data["results"] == [{
            "name": "West Town – Food & Groceries",
            "where_when_cost": "West Town ACT\nThursday at noon\nClosed public holidays\nCost: $2 membership",
            "who_can_come": "Local residents by appointment.",
            "how_to_connect": None, "service_date": None,
        }]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: conditions, holiday exception and missing fields")
    data = cli.request(["list", "food-pantries"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["meta"]["page_total"] == len(data["results"]) + data["meta"]["skipped_count"] > 0
    assert all(r["name"] and r["url"].startswith(cli.ROOT) for r in data["results"])
    print("[PASS] live:", data["meta"]["page_total"], "food pantry listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
