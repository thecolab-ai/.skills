#!/usr/bin/env python3
"""Offline checks with the ACT hourly extract."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/readings.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, data=DATA, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    result = invoke(0)
    assert result["meta"]["latest_data"] == "2026-12-23T20:00:00+10:00"
    assert result["meta"]["partial"] and result["meta"]["hour_stations"] == 3
    civic, florey, monash = result["results"]
    assert civic["missing"] == ["no2_1h_ppm"] and civic["no2_1h_ppm"] is None
    assert civic["pm10_1h_ug_m3"] == 0 and florey["site_aqi"] == 29
    assert monash["pm2_5_1h_ug_m3"] == 6.3 and monash["co_8h_ppm"] == 0.27
    selected = invoke(0, "--station", "monash")
    assert selected["results"] == [monash] and not selected["meta"]["partial"]


def errors():
    invoke(2, "--station", "unknown")
    invoke(2, "--page", "2")
    for bad in ([], DATA[:3], DATA + DATA, [DATA[0]] + DATA[:3],
                [DATA[1]] + DATA[1:], [dict(DATA[0], datetime=None)] + DATA[1:],
                [dict(DATA[0], co="NaN")] + DATA[1:],
                [dict(r, datetime=r["datetime"].replace("12-23", "12-22")) for r in DATA],
                [dict(r, datetime=r["datetime"].replace("12-23", "12-24")) for r in DATA]):
        invoke(6, data=bad)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
