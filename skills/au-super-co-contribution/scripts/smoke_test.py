#!/usr/bin/env python3
"""Check ATO co-contribution table."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    parts = json.loads(sample.read_text())
    page = "".join([parts["stamp"], parts["header"], *parts["rows"], parts["footer"]])

    def check(year="2026-27", body=page, failure=None):
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
            clock.now.return_value = cli.datetime(2026, 12, 23)
            return run(year)

    code, data = check()
    assert code == 0 and data["meta"]["latest_data"] == "2026-04-27" and data["meta"]["source_years"] == 24
    assert data["results"] == [dict(financial_year="2026-27", maximum_entitlement_aud=500,
                                    lower_income_threshold_aud=49293, higher_income_threshold_aud=64293)]
    assert check("2003–04")[1]["results"][0]["higher_income_threshold_aud"] == 40000
    assert check("2011-12")[1]["results"][0]["maximum_entitlement_aud"] == 1000
    assert check("2012-13")[1]["results"][0]["maximum_entitlement_aud"] == 500
    for term in ("2002-03", "2027-28", "2025-27", "2025", "unknown", ""):
        assert check(term)[0] == 2
    for bad in ("", page[:-10], page.replace("Lower income", "Other"), page.replace("2026", "2027", 1),
                page.replace("2026", "2025", 1), page.replace("$49,293", "$69,293"),
                page.replace("$49,293", "$492,93"), page.replace("$500", "", 1),
                page.replace(parts["rows"][3], ""), page.replace(parts["rows"][-1], ""),
                page.replace("2012&ndash;13", "2011&ndash;12"),
                page.replace("</html>", '<a rel="next">Next</a></html>')):
        assert check(body=bad)[0] == 6
    try:
        cli.parse(page, cli.datetime(2027, 7, 1).date())
    except ValueError as exc:
        assert "stale" in str(exc)
    else:
        raise AssertionError("Accepted stale thresholds")
    assert check(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert check(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, result = check(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert code == 4 and result["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, currency, columns and failure cases")
    code, data = run("2012-13")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["results"][0]["financial_year"] == "2012-13"
    print("[PASS] live ATO co-contribution years", data["meta"]["source_years"])
