#!/usr/bin/env python3
"""Offline tests for column spans, price units, period rules and network failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def check(code, *argv, page=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0)
    assert data["meta"]["currency"] == "AUD" and data["meta"]["effective_date"] is None
    assert "9:01 am" in data["meta"]["travel_periods"]["off_peak"][0]
    assert check(0, page=SAMPLE.replace("2026-10", "2024-10"))["meta"]["page_over_year_old"]
    row, = check(0, "--group", "student", "--product", "28-day")["results"]
    assert row["both_periods"] == "$10.30" and row["peak"] is None and row["off_peak"] is None
    assert check(0, "--group", "concession", "--product", "Seniors")["results"][0]["both_periods"] == "FREE"
    check(2, "--group", "child")
    check(2, "--product", "unknown")
    check(2, "--group", "student", "--product", "Tap and Pay")
    for old in ("$4.75", "Peak travel time", "card fee", "Tap and Pay", "All day Saturday.",
                'colspan="2"', "Off-peak travel time", "Seniors Card", 'headers="table39060r1c3"'):
        check(6, page=SAMPLE.replace(old, "", 1))
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("2026-10", "2099-10"),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        check(6, page=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
