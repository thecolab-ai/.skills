#!/usr/bin/env python3
"""Check historical EVRoam examples before a bounded live lookup."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/stations.json").read_text())
IDS = {"objectIds": [769846, 769999]}
LAYER = {"editingInfo": {"dataLastEditDate": 1798018252347}}
NOW = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)


def fixtures():
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[LAYER, IDS, SAMPLE]), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = NOW
        (ormiston, newmarket), latest = cli.inventory()
    assert latest == "2026-12-23T09:30:52.347000Z"
    assert ormiston["numberOfConnectors"] == 14 and ormiston["hasChargingCost"] is False
    assert ormiston["connectors"][0]["kw"] == 32
    assert newmarket["carParkCount"] == 3 and newmarket["numberOfConnectors"] == 8
    groups = newmarket["connectors"]
    assert [(g["operating_status"], g["count"]) for g in groups if g["plug"] == "CHAdeMO"] == [
        ("Inoperative", 2), ("Operative", 1)]
    assert groups[-1]["operating_status"] == "Unknown"


def main():
    fixtures()
    print("[PASS] fixture grouped connector status, counts, flags and timestamp")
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
    assert all(r["connectors"] for r in result["results"])
    print("[PASS] live EVRoam sites", meta["source_count"], "edited", meta["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
