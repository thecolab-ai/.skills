#!/usr/bin/env python3
"""Check sandbag point listings."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/points.json").read_text(encoding="utf-8"))


def invoke(*args, sample=SAMPLE, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=sample, side_effect=failure), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)
        code = cli.main(list(args))
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] in cli.FEEDS.values()
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke("douglas", "--json")
    assert code == 0 and data["meta"]["total"] == len(data["results"]) == 2
    assert data["meta"]["latest_data"] == SAMPLE["published"]
    assert data["meta"]["partial"] and data["meta"]["paging_complete"]
    assert data["meta"]["excluded_other_types"] == 1
    fresh, old = data["results"]
    assert fresh["record_updated"] == "2026-12-23T12:00:00.123000Z" and not fresh["over_24h_old"]
    assert old["council_note"] is None and old["over_24h_old"] and old["dashboard_label"] == "Closed"
    code, data = invoke("douglas", "--place", "test rd", "--bbox", "145,-17,146,-16", "--format", "geojson")
    feature, = data["features"]
    assert code == 0 and feature["properties"]["name"] == "Sample Oval"
    assert feature["geometry"] == {"type": "Point", "coordinates": [145.4, -16.4]}
    assert data["meta"]["viewer_url"] == "https://dashboard.douglas.qld.gov.au/"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["fraser-coast", "--json"])
    data = json.loads(out.getvalue())
    if code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    assert len(data["results"]) == data["meta"]["total"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["total"], data["results"][0]["name"], data["meta"]["latest_data"])
