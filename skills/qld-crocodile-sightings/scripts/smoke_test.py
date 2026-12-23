#!/usr/bin/env python3
"""Check case handling and the public layer count."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/cases.json").read_text(encoding="utf-8"))


def invoke(*args, sample=SAMPLE, count=2):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[{"count": count}, sample]), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.LAYER)
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    return code, data


def fixture_checks():
    code, data = invoke()
    assert code == 0 and data["meta"]["returned"] == data["meta"]["total"] == 2
    assert data["meta"]["latest_data"] == "2026-12-22T19:00:00+10:00"
    assert data["meta"]["over_30_days_old"] == 1 and data["meta"]["paging_complete"]
    latest, older = data["results"]
    assert older["observation"] == "Tracks" and older["over_30_days_old"] and older["species"] is None
    assert latest["sighting_id"] == "EXAMPLE2" and not latest["over_30_days_old"]
    code, data = invoke("--lga", "reg", "--status", "under investigation", "--id", "example2",
                        "--bbox", "145,-17,146,-16", "--format", "geojson")
    feature, = data["features"]
    assert code == 0 and feature["properties"] == latest
    assert feature["geometry"] == {"type": "Point", "coordinates": [145.7, -16.8]}


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    assert data["results"] and len(data["results"]) == data["meta"]["total"]
    print("[PASS] live", data["meta"]["total"], data["meta"]["latest_data"],
          "over 30 days", data["meta"]["over_30_days_old"])
