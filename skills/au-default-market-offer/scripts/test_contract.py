#!/usr/bin/env python3
"""DMO price table, filter and date tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/annual.html").read_text()


def run(code, *args, page=PAGE, when="2026-12-23T00:00:00+00:00", error=None):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=datetime.fromisoformat(when)), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error) as get:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        get.assert_not_called()
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run(0)
    assert data["meta"]["latest_data"] == "2026-07-01" and data["meta"]["effective_through"] == "2027-06-30"
    assert data["meta"]["complete"] and len(data["results"]) == 10
    assert data["results"][0]["flat_rate_aud_per_year"] == 1899
    assert data["results"][0]["annual_usage_kwh"] == 3900
    assert data["results"][3]["other_aud_per_year"] == 1914
    business = run(0, "--customer", "small-business", "--zone", "SAPN")
    assert business["meta"]["returned"] == 1 and business["results"][0]["annual_usage_kwh"] == 10000
    assert business["results"][0]["other_aud_per_year"] == 4868
    for bad in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("Flat rate", "Daily rate", 1),
                PAGE.replace("Ausgrid", "Endeavour", 1), PAGE.replace("$1,899", "$18,99"),
                PAGE.replace("10,000", ""), PAGE.replace("30 June 2027", "30 June 2028")):
        run(6, "--zone", "energex", page=bad)
    for stamp in ("2026-06-30T14:15:00Z", "2027-06-30T14:00:00Z", "2027-12-01T00:00:00Z"):
        run(6, when=stamp.replace("Z", "+00:00"))
    run(2, "--zone", "unknown")
    run(2, "--customer", "commercial")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture DMO tables, annual dates, filters and failures")
