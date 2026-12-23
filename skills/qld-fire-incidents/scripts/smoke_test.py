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
NOW = datetime(2026, 12, 23, 10, 48, tzinfo=timezone.utc)


def invoke(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(list(args))
    return code, json.loads(out.getvalue())


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = NOW
        code, result = invoke("--place", "baree", "--json")
        row, = result["results"]
        assert code == 0 and result["meta"]["feed_total"] == 2 and result["meta"]["partial"]
        assert row["name"].startswith("SMOKE - Baree") and result["meta"]["expired_returned"] == 1
        assert row["alert_level"] == "Notification" and row["sent"] == "2026-12-21T08:27:49+10:00"
        code, result = invoke("--bbox", "146,-21,149,-18", "--format", "geojson")
        feature, = result["features"]
        assert code == 0 and feature["geometry"]["coordinates"] == [147.09465800000001, -19.505735999999999]
        assert feature["properties"]["incident_type"] == "FIRE VEGETATION" and not feature["properties"]["expired"]
        assert invoke("--place", "Missing", "--json")[0] == 2
        assert invoke("--bbox", "nan,0,10,20", "--format=geojson")[0] == 2
        code, empty = invoke("--bbox", "1,2,3,4", "--json")
        assert code == 0 and not empty["results"] and empty["meta"]["warning"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture place, time, expiry, point coordinates and empty area")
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
