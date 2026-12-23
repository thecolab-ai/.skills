#!/usr/bin/env python3
"""Offline checks with a shortened Queensland CSV."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/tides.csv").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=CSV, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["latest", "--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-12-23T20:00+10:00"
    assert data["meta"]["file_sites"] == 3 and data["meta"]["paging_complete"]
    current, delayed, absent = data["results"]
    assert current["latest_interval"] == current["last_measurement"]
    assert current["last_measurement"]["water_level_m"] == 2.717
    assert current["last_measurement"]["residual_m"] == 0.109
    assert delayed["latest_interval"]["water_level_m"] is None
    assert delayed["latest_interval"]["prediction_m"] == 0.741
    assert delayed["last_measurement"]["time"].endswith("19:50+10:00")
    assert delayed["last_measurement"]["prediction_m"] == 0.740
    assert absent["last_measurement"] is None and absent["measurement_stale"] is None
    assert invoke(0, "--site", "Bundaberg")["results"] == [current]
    assert invoke(0, text=CSV.replace("0.109", "-0.109"))["results"][0]["latest_interval"]["residual_m"] == -0.109


def errors():
    invoke(2, "--site", "unknown")
    invoke(2, "--page", "2")
    for broken in ("", CSV[:-6], CSV + CSV, CSV.replace("Residual,", "H,"),
                   CSV.replace("20:05", "16:20"), CSV.replace("20:05", "21:20"),
                   CSV.replace("2.717", "NaN"), CSV.replace("1798020000", "0"),
                   CSV[:CSV.rfind("abellpoint")], CSV + CSV.splitlines(keepends=True)[-1]):
        invoke(6, text=broken)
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
