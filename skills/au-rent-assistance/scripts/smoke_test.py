#!/usr/bin/env python3
"""Check both Rent Assistance schedules and one live page."""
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
    assert all_rows["meta"]["readable"] == len(all_rows["results"]) == 11
    assert all_rows["meta"]["latest_data"] == "2026-09-20" and not all_rows["meta"]["partial"]
    support = test(0, "--schedule", "support")["results"]
    assert len(support) == 5 and support[1]["situation"] == "single, sharer"
    assert support[1]["maximum_payment"] == "$149.20" and support[2]["rent_more_than"] == "$255.80"
    ftb = test(0, "--schedule", "ftb")["results"]
    assert len(ftb) == 6 and ftb[3]["rent_at_least_for_maximum"] == "$703.08"
    assert ftb[4]["maximum_payment"] == "$263.06"
    test(2, "--rent", "100")
    test(2, "--schedule", "bad")
    test(0, now=datetime(2026, 9, 20))
    test(6, now=datetime(2026, 9, 19))
    test(0, now=datetime(2027, 3, 19))
    test(6, now=datetime(2027, 3, 20))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>'):
        test(6, page=page)
    for old in ("your fortnightly rent is at least", "75c", "20 March", "2026-09", "<tbody>"):
        assert old in PAGE
        test(6, page=PAGE.replace(old, "unknown"))
    for old, new in (("$157.80", "$157.00"), ("$456.20", ""), ("$223.80", "$22.38"),
                     ("<td>", '<td colspan="2">'), ("single</td>", "other</td>")):
        data = test(0, page=PAGE.replace(old, new, 1))
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["support row 1"]
        assert data["meta"]["missing_situations"] == {"support": ["single"]} and len(data["results"]) == 10
    missing = PAGE.replace("Rates when paid with Family Tax Benefit", "new schedule")
    test(6, "--schedule", "ftb", page=missing)
    assert test(0, page=missing)["meta"]["skipped"] == ["ftb table"]
    assert test(0, page=PAGE.replace("single, sharer", "single"))["meta"]["skipped_count"] == 2
    duplicate = test(0, page=PAGE.replace("single, sharer", " single "))
    assert duplicate["meta"]["skipped"] == ["support row 1", "support row 2"]
    assert duplicate["results"] == all_rows["results"][2:]
    assert duplicate["meta"]["missing_situations"] == {"support": ["single", "single, sharer"]}
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture thresholds, partial rows, adjustment dates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 11 and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "situations")
