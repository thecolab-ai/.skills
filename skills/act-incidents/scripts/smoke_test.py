#!/usr/bin/env python3
"""Exercise the incident parser and a single live report."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/listings.xml").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 50, tzinfo=timezone.utc)


def invoke(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = NOW
        code, result = invoke("--suburb", "denman prospect", "--json")
        row, = result["results"]
        assert code == 0 and result["meta"]["feed_total"] == 2 and result["meta"]["partial"]
        assert row["resource_status"] == "Resource Allocation Pending" and row["control_status"] is None
        assert row["updated_local"] == "23 Dec 2026 17:23:43.45" and row["agency"] == "Fire"
        code, result = invoke("--bbox", "149.1,-35.3,149.2,-35.2", "--format", "geojson")
        feature, = result["features"]
        assert code == 0 and feature["geometry"]["coordinates"] == [149.1567792, -35.23125063]
        assert feature["properties"]["incident_type"] == "STORM OR TREE DAMAGE"
        assert invoke("--suburb", "Missing", "--json")[0] == 2
        assert invoke("--bbox", "nan,0,10,20", "--format=geojson")[0] == 2
        code, empty = invoke("--bbox", "1,2,3,4", "--json")
        assert code == 0 and not empty["results"] and empty["meta"]["warning"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture suburb, time, dispatch status, point coordinates and empty area")
    code, data = invoke("--json")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and len(data["results"]) == data["meta"]["feed_total"]
        assert data["meta"]["latest_data"] and data["meta"]["retrieved_at"].endswith("Z")
        print("[PASS] live", data["meta"]["feed_total"], data["meta"]["latest_data"])
