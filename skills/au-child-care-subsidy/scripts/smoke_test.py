#!/usr/bin/env python3
"""Check CCS tables and one live page."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL), side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    all_rows = test(0)
    assert len(all_rows["results"]) == all_rows["meta"]["total"] == 13
    assert all_rows["meta"]["financial_year"] == "2026-27" and not all_rows["meta"]["partial"]
    assert all_rows["meta"]["latest_data"] == "2026-10-09"
    assert test(0, "--table", "standard")["results"][0]["family_income"] == "Up to $88,520"
    assert test(0, "--table", "younger")["results"][4]["subsidy_rate"] == "50%"
    caps = test(0, "--table", "caps")["results"]
    assert caps[-1]["school_age"] == "$41.31" and caps[0]["below_school_age"] == "$15.19"
    test(2, "--table", "unknown")
    test(2, "--income", "60000")
    test(6, now=datetime(2026, 10, 8))
    test(0, now=datetime(2027, 6, 30))
    test(6, now=datetime(2027, 7, 1))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("lower", "higher")):
        test(6, page=page)
    for old, new, skip in (("2026-27", "2025-26", "standard"), ("5 or under", "6 or under", "younger"),
                           ("school-age", "other", "caps"),
                           ("$15.19", "", "Centre Based Day Care"), ("$41.31", "$4.31", "In Home Care (per family)")):
        changed = PAGE.replace(old, new, 1)
        result = test(0, page=changed)
        assert result["meta"]["partial"] and result["meta"]["skipped_tables_or_care_types"] == [skip]
        if skip in cli.TABLES:
            test(6, "--table", skip, page=changed)
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture rates, caps, partial results, dates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 13 and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
