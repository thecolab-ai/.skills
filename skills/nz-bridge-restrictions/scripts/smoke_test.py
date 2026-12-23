#!/usr/bin/env python3
"""Check real bridge samples and a live state highway bridge lookup."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bridges.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
LOCAL = ["50max-local", "--query", "Ōtaki Gorge"]


def replies(layer):
    item = SAMPLES[layer]
    records = item["features"]
    ids = dict(objectIdFieldName=item["layer"]["objectIdField"], objectIds=[r["id"] for r in records])
    pages = [dict(type="FeatureCollection", crs={"properties": {"name": "EPSG:4326"}},
                  features=[record], properties=dict(exceededTransferLimit=i < len(records) - 1))
             for i, record in enumerate(records)]
    return [item["layer"], ids, *pages]


def run(argv, data=None):
    if data is None:
        data = replies(argv[0])
    with patch.object(cli, "PAGE", 1), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", side_effect=data):
        clock.now.return_value = NOW
        return cli.read(argv)


def fixtures():
    data = run(LOCAL)
    assert data["meta"]["pages_read"] == 2 and data["meta"]["source_count"] == 2
    row, = data["results"]
    assert row["OBJECTID_1"] == 1161 and row["roadName"] == "OTAKI GORGE ROAD"
    assert row["maxHPMV"] is None and row["status"] == "MOU Agreed"


def main():
    fixtures()
    print("[PASS] fixture 50MAX second page")
    result = cli.read(["50max-state", "--query", "SH 6"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["paging_complete"] and result["results"]
    print("[PASS] live 50MAX state highway layer", result["meta"]["source_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
