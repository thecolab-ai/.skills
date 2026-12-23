#!/usr/bin/env python3
"""Verify two WCC examples offline and then probe the live inventory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/points.json").read_text())
IDS = {"objectIds": [1, 67]}


def fixtures():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[IDS, SAMPLE]):
        rows = cli.inventory()
    cuba, thorndon = rows
    assert cuba["road_id"] == "CUBA ST" and cuba["installed_utc"] is None
    assert cuba["restrictions"][0]["class"] == "Metered Mobility"
    assert thorndon["installed_utc"] == "2025-04-25T00:00:00+00:00"
    assert thorndon["count_mismatch"] and len(thorndon["restrictions"]) == 5
    assert thorndon["restrictions"][4]["start_day"] == "Saturday"


def main():
    fixtures()
    print("[PASS] fixture mobility rules, installation date and inconsistent count")
    result = cli.read([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = result["meta"]
    assert meta["paging_complete"] and meta["source_count"] == len(result["results"]) > 0
    assert meta["mapped_spaces"] >= meta["source_count"]
    print("[PASS] live WCC points", meta["source_count"], "mapped spaces", meta["mapped_spaces"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
