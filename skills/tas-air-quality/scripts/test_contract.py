#!/usr/bin/env python3
"""Offline checks with a shortened EPA Tasmania table."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/readings.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=HTML, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure), \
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
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-12-23T20:29+10:00"
    assert data["meta"]["table_stations"] == 3 and data["meta"]["paging_complete"]
    west, hobart, bream = data["results"]
    assert west["pm2_5_ug_m3"] == 0 and west["unavailable_reason"] is None
    assert bream["pm10_ug_m3"] == 19 and bream["pm2_5_ug_m3"] == 15
    assert bream["pm2_5_hour_ug_m3"] == 10 and bream["category"] == "Good"
    assert invoke(0, "--station", "HOBART")["results"] == [hobart]
    stale = invoke(0, text=HTML.replace("20:20", "19:20"))
    assert stale["meta"]["unavailable"] == 3 and stale["results"][0]["category"] is None
    missing = invoke(0, text=HTML.replace("<td>19</td>", "<td>No data</td>"))
    assert missing["results"][2]["pm10_ug_m3"] is None
    hidden = HTML.replace("</tr >", "<!--- <td>hidden</td >---></tr >")
    assert invoke(0, text=hidden)["results"] == data["results"]


def errors():
    invoke(2, "--station", "unknown")
    invoke(2, "--page", "2")
    for broken in ("", HTML[:-6], HTML + HTML, HTML.replace("AEST", "AEDT"),
                   HTML.replace("20:29", "18:20"), HTML.replace("20:29", "21:20"),
                   HTML.replace("<td>19", "<td>NaN"), HTML.replace("20:20", "20:30"),
                   HTML.replace("Bream Creek", "West Ulverstone")):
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
