#!/usr/bin/env python3
"""Check both Age Pension schedules and one live page."""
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
                patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    all_rows = test(0)
    assert all_rows["meta"]["total"] == len(all_rows["results"]) == 8
    assert all_rows["meta"]["latest_data"] == "2026-09-20" and all_rows["meta"]["paging_complete"]
    normal, older = test(0, "--category", "combined")["results"]
    assert normal["amounts_aud"]["Total"] == "$1,866"
    assert older["amounts_aud"]["Total"] == "$1,608.80" and "2009" in older["note"]
    row, = test(0, "--schedule", "normal", "--category", "each")["results"]
    assert row["amounts_aud"]["Maximum Pension Supplement"] == "$66.50"
    assert row["amounts_aud"]["Total"] == "$933.00"
    assert test(0, "--category", "apart")["results"][0]["heading"] == "Couple apart due to ill health"
    test(2, "--category", "couple")
    test(2, "--schedule", "unknown")
    test(2, "--bad")
    test(0, now=datetime(2026, 9, 20))
    test(6, now=datetime(2026, 9, 19))
    test(0, now=datetime(2027, 3, 19))
    test(6, now=datetime(2027, 3, 20))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>'):
        test(6, page=page)
    for old, new in (("$933.00", "$933.01"), ("$10.60", ""), ("$982.90", "$98.2"),
                     ("Couple each", "Couple combined"), ("<td>", '<td colspan="2">'),
                     ("before tax", "after tax"), ("Per fortnight", "Weekly"), ("2026-09", "2026-03"),
                     ("Energy Supplement", "Rebate"), ("20 March", "21 March"), ("2009", "2010")):
        assert old in PAGE
        test(6, page=PAGE.replace(old, new))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture amounts, column headings, adjustment dates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == len(cli.COLUMNS) * len(cli.COMPONENTS)
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "rate columns")
