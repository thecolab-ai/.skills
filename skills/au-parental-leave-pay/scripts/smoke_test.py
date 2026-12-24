#!/usr/bin/env python3
"""Check Parental Leave Pay tables."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/leave.html").read_text(encoding="utf-8")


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

    data = test(0)
    rows = data["results"]
    assert data["meta"]["latest_data"] == "2026-07-01" and not data["meta"]["partial"]
    assert [r["schedule"] for r in rows] == ["payment"]*2 + ["family"]*3 + ["partner"]*3
    assert [r["value"] for r in rows[:2]] == ["$189.62 a day or $948.10 per 5 day week",
                                             "$200.94 a day or $1,004.70 per 5 day week"]
    assert [r["value"].split()[0] for r in rows[2:]] == ["110", "120", "130", "10", "15", "20"]
    assert rows[-1]["period"] == "1 July 2026" and rows[1]["period"] == "2026-27"
    test(2, "--year", "2026")
    test(2, "--claim")
    test(6, now=datetime(2026, 6, 30))
    test(0, now=datetime(2027, 6, 30))
    test(6, now=datetime(2027, 7, 1))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("2026-07-01", "2026-07-02"),
                 PAGE.replace("</html>", "<a rel=next>Next</a></html>"),
                 PAGE.replace("is a taxable", "is an exempt"), PAGE.replace("your partner", "a friend"),
                 PAGE.replace("give approval", "ask"), PAGE.replace("<table", '<table hidden="hidden"')):
        test(6, page=page)
    for old, new, i in (("$189.62", "$189.61", 0), ("$200.94", "$201.00", 1),
                        ("<tr><td>2025-26", '<tr style="visibility:collapse"><td>2025-26', 0),
                        ("<tr><td>2025-26", "<tr hidden><td>2025-26", 0),
                        ("2025-26", "2025-<br>26", 0),
                        (">110 days", ">120 days", 2), (">15 days", ">15 weeks", 6),
                        (">20 days<", "><s>20 days</s><", 7), (">20 days<", "><!--20 days--><", 7),
                        (">20 days<", "><span style='display: none'>20 days</span><", 7),
                        (">20 days<", ">2� days<", 7)):
        partial = test(0, page=PAGE.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == rows[:i] + rows[i+1:]
        assert partial["meta"]["missing"] == [rows[i]["schedule"] + " " + rows[i]["period"]]
    header = test(0, page=PAGE.replace("Your family can get up to", "Minimum"))
    assert header["results"] == rows[:2] + rows[5:] and len(header["meta"]["missing"]) == 3
    dupe = test(0, page=PAGE.replace(">2025-26<", "> 2026-27 <"))
    assert dupe["results"] == rows[2:] and dupe["meta"]["skipped_count"] == 2
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture payment years, day limits, missing values and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["meta"]["returned"] == 8 and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
