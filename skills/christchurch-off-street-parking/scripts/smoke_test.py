#!/usr/bin/env python3
"""Exercise the Christchurch inventory parser before checking live coverage."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/points.json").read_text())
IDS = {"objectIds": [1, 8]}
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixtures():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[IDS, SAMPLE]), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = NOW
        hospital, lichfield = cli.inventory()
    assert hospital["CasualRate"] is None and hospital["CasualSpaces"] == 0
    assert hospital["MobilitySpaces"] == 13 and hospital["older_than_year"]
    assert lichfield["last_edited"] == "2026-08-18T01:22:38Z" and not lichfield["older_than_year"]
    assert lichfield["AllDayRate"].startswith("$17") and lichfield["CasualSpaces"] == 705


def main():
    fixtures()
    print("[PASS] fixture unknown rate, zero capacity, rate text, edit dates")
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
    assert any(r["CasualRate"] for r in result["results"])
    print("[PASS] live Christchurch sites", meta["source_count"], "latest edit", meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
