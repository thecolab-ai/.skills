#!/usr/bin/env python3
"""Offline checks with a shortened Tasmanian fee schedule."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/passes.html").read_text(encoding="utf-8")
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
    assert data["meta"]["latest_data"] == "2026-12-10T12:12+11:00"
    assert data["meta"]["total"] == len(data["results"]) == 6
    daily, icon, holiday, annual, two, shuttle = data["results"]
    assert daily["prices"][0]["price_aud"] == "10.10"
    assert holiday["heading"] == "Holiday Passes"
    assert annual["prices"][1]["concession_aud"] == "17.00"
    assert shuttle["prices"][0]["price_aud"] is None and shuttle["prices"][0]["inclusion"]
    assert invoke(0, "--kind", "two-year")["results"] == [two]


def errors():
    invoke(2, "--kind", "unknown")
    invoke(2, "--page", "2")
    assert "400 days old" in invoke(0, text=HTML.replace("2026", "2024"))["meta"]["notice"]
    for broken in ("", HTML[:-55], HTML + HTML,
                   HTML.replace("2026", "2027"), HTML.replace("Annual Park", "School"),
                   HTML.replace("10.10", "0.00"), HTML.replace("$6.10", ""),
                   HTML.replace("Category 1", "Category 0"), HTML.replace("Excludes", "Missing"),
                   HTML.replace(" - concession", ""), HTML.replace("</tr>", "", 1),
                   HTML.replace("shuttle conditions", ""), HTML + '<a rel="next">Next</a>',
                   HTML.replace("</html>", "<a class='next' href='?page=2'>More</a></html>")):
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
