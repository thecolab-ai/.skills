#!/usr/bin/env python3
"""Offline checks with a shortened NCA report."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/report.html").read_text(encoding="utf-8")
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
    assert data["meta"]["latest_data"] == "2026-12-17"
    assert data["meta"]["sample_date"] == "2026-12-14"
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    bay, beach = data["results"]
    assert bay["beach_status"] == "OPEN" and bay["comments"] == "Example comment"
    assert beach["beach_status"] == "CLOSED" and beach["comments"] == "Sample restriction"
    assert invoke(0, "--location", "sample BEACH")["results"] == [beach]


def errors():
    invoke(2, "--location", "unknown")
    invoke(2, "--page", "2")
    for broken in ("", HTML[:-12], HTML + HTML, HTML.replace("Comments", "Changed"),
                   HTML.replace("17 December", "14 December"), HTML.replace("17 December", "24 December"),
                   HTML.replace("Monday", "Tuesday"), HTML.replace("Showing 2", "Showing 3"),
                   HTML.replace("Example weekly results", "all areas are OPEN"),
                   HTML.replace("Sample Beach", "Example Bay"), HTML + '<a rel="next">Next</a>'):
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
