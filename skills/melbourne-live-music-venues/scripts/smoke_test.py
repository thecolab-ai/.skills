#!/usr/bin/env python3
"""Check a trimmed venue sample and the live directory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
INFO = {"dataset_id": "live-music-venues", "metas": {"default": {
    "modified": "2026-11-24T00:32:19+00:00", "records_count": len(SAMPLE)}}}


def fixture(*args, rows=SAMPLE, info=INFO):
    with patch.object(cli, "get", side_effect=[info, rows]):
        return cli.read(args)


def check_fixture():
    data = fixture("--search", "whitehart")
    assert data["meta"]["returned"] == 1 and data["results"][0]["website"] is None
    data = fixture("--type", "performance SPACE", "--format", "geojson")
    assert data["meta"]["unknown_types"] == 1 and data["meta"]["partial"]
    point, = data["features"]
    assert point["properties"]["venue_name"] == "Melbourne Town Hall"
    assert point["geometry"]["coordinates"] == [SAMPLE[0]["lon"], SAMPLE[0]["lat"]]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture venue names, types and coordinates")
    data = cli.read(["--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert data["results"] and all(r["venue_address"] for r in data["results"])
        print("[PASS] live directory", meta["returned"], "venues,", meta["skipped_count"], "skipped")
