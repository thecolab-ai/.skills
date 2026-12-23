#!/usr/bin/env python3
"""Check three sample map queries and one live PHN point."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = date(2026, 12, 23)
POINT = ["--point", "130.8418", "-12.4634"]
BOX = ["--bbox", "130.75,-12.5,131.1,-12.3"]


def fixture(layer, *args, samples=None, today=NOW):
    with patch.object(cli, "read", side_effect=samples or SAMPLES.get(layer, [])):
        return cli.lookup([layer, *args], today)


def check():
    data = fixture("mmm", *BOX)
    assert [r["code"] for r in data["results"]] == ["2", "5", "6"]
    assert data["meta"]["latest_data"] == "2025-03" and data["meta"]["total"] == 3
    assert fixture("phn", *POINT)["results"] == [{"code": "PHN701", "name": "Northern Territory"}]
    gp = fixture("gp", *POINT, "--format", "geojson")
    feature, = gp["features"]
    assert feature["geometry"] == {"type": "Point", "coordinates": [130.8418, -12.4634]}
    assert feature["properties"]["matches"] == [{"code": "GP7008", "name": "Darwin City"}]
    assert "2.5 Australia" in gp["meta"]["licence"]


if __name__ == "__main__":
    check()
    print("[PASS] fixture three classifications and geometry")
    data = cli.lookup(["phn", *POINT])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        assert any("Northern Territory" in r["name"] for r in data["results"])
        print("[PASS] live PHN point", data["meta"]["returned"])
