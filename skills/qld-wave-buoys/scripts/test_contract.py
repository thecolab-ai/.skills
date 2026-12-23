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
CSV = (ROOT / "tests/fixtures/waves.csv").read_text(encoding="utf-8")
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
    assert data["meta"]["latest_data"] == "2026-12-23T18:30:00+10:00"
    assert data["meta"]["file_sites"] == 3 and data["meta"]["paging_complete"]
    latest, stale, alt = data["results"]
    assert latest["significant_height_m"] == 1.476 and latest["peak_period_s"] == 7.69
    assert latest["peak_from_deg_true"] == 77.3 and not latest["stale"]
    assert stale["sea_surface_temperature_c"] is None and stale["stale"]
    assert stale["missing"] == ["sea_surface_temperature_c"]
    assert alt["site_number"] == "4805tx" and alt["max_height_m"] == 1.51
    lines = CSV.splitlines(keepends=True)
    shuffled = "".join(lines[:2] + lines[2:][::-1])
    for key in ("4", "mooloolaba"):
        assert invoke(0, "--site", key, text=shuffled)["results"] == [latest]


def errors():
    invoke(2, "--site", "unknown")
    invoke(2, "--page", "2")
    for broken in ("", CSV[:-6], CSV + CSV, CSV.replace("Hs,", "H,"),
                   CSV.replace("20:20", "16:20"), CSV.replace("20:20", "21:20"),
                   CSV.replace("1.476", "NaN"), CSV.replace("1798014600", "0"),
                   CSV + CSV.splitlines(keepends=True)[-1]):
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
