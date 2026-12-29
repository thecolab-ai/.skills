#!/usr/bin/env python3
"""Check FRNSW station joins and one live station."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "tests/fixtures/index.html").read_text(encoding="utf-8")
XML = (ROOT / "tests/fixtures/stations.xml").read_text(encoding="utf-8")


def invoke(*args, index=INDEX, xml=XML):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", side_effect=[index, xml]), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 2, tzinfo=timezone.utc)
        code = cli.main(list(args))
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke("--number", "9", "--json")
    row, = data["results"]
    assert code == 0 and row["number"] == "009" and row["roster"] == "Both"
    assert data["meta"]["feed_total"] == 2 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2026-01-28T17:53:37+12:00"
    code, data = invoke("--name", "SAMPLE", "--postcode", "2333", "--bbox", "151,-33,152,-32", "--format", "geojson")
    feature, = data["features"]
    assert code == 0 and feature["properties"]["address"].startswith("Cnr North & South")
    assert feature["geometry"] == {"type": "Point", "coordinates": [151.3, -32.2]}


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--number", "001", "--json"])
    data = json.loads(out.getvalue())
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", data["error"]["message"])
        raise SystemExit(0)
    if code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    row, = data["results"]
    assert row["number"] == "001" and data["meta"]["paging_complete"]
    print("[PASS] live", row["name"], row["address"], data["meta"]["feed_total"], data["meta"]["latest_data"])
