#!/usr/bin/env python3
"""Check Age Pension limits rates."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/assets.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.INCOME if "income" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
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

    income = (ROOT / "tests/fixtures/income.html").read_text(encoding="utf-8")
    args = ("--test", "income")
    data = test(0)
    assert data["meta"]["latest_data"] == "2026-09-20" and not data["meta"]["partial"]
    rows = data["results"]
    assert len(rows) == 24 and rows[0]["limit_aud"] == "$333,000" and rows[0]["effective"] is None
    assert rows[9]["limit_aud"] == "$1,012,750" and rows[9]["column"] == "Non-homeowner"
    assert rows[9]["effective"] == "2026-09-20" and rows[9]["schedule"] == "part"
    assert rows[-1]["schedule"] == "transitional" and rows[-1]["limit_aud"] == "$1,302,500"
    other = test(0, *args, page=income)
    assert other["meta"]["returned"] == 6 and not other["meta"]["partial"]
    assert other["results"][1]["limit_aud"] == "$4,128.00 combined"
    test(2, "--test", "")
    test(2, "--test", "pension")
    test(6, now=datetime(2027, 3, 20))
    test(6, *args, page=income, now=datetime(2026, 9, 19))
    test(0, now=datetime(2027, 3, 19))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("Non-homeowner", "Homeowner"),
                 PAGE.replace("2026-09-20", "2026-09-21"), PAGE.replace("$", ""), income):
        test(6, page=page)
    for old in ("Work Bonus", "Fortnightly", "lower if"):
        test(6, *args, page=income.replace(old, "unknown"))
    for extra in ("<p>Work Bonus applies only to single pensioners.</p>",
                  "<ul><li>Additional conditions apply.</li></ul>", "<h2>Exceptions</h2>"):
        test(6, *args, page=income.replace("</table>", "</table>" + extra))
    test(6, *args, page=income.replace("lit-children", "unknown"))
    for bad in ("", "TBC", "$33\ufffd,000", "<s>$333,000</s>", '<span style="text-decoration:line-through">$333,000</span>'):
        item = test(0, page=PAGE.replace("$333,000", bad))
        assert item["results"] == rows[1:] and item["meta"]["partial"] and item["meta"]["skipped_count"] == 1
    assert test(0, page=PAGE.replace("$333,000", "<b>$333,000</b>&nbsp;"))["results"] == rows
    assert test(0, page=PAGE.replace("Single", " A couple, combined ", 1))["results"] == rows[4:]
    for old in ("20 September 2026", "Rent Assistance", "a part pension"):
        item = test(0, page=PAGE.replace(old, "changed", 1))
        assert item["results"] == rows[:8]+rows[16:] and item["meta"]["partial"]
    for old, claim in (("part pensions cancel", "part"), ("your pension will reduce", "reduce"),
                       ("transitional rate pensions cancel", "transitional")):
        changed = test(0, page=PAGE.replace(old, "changed", 1))
        assert changed["meta"]["partial"] and len(changed["results"]) == 16
        assert claim not in changed["meta"]["notice"].lower(), changed["meta"]["notice"]
    full = test(0, page=PAGE.replace("Rent Assistance", "different payment"))
    assert full["results"] == rows[:8] and "Rent Assistance" not in full["meta"]["notice"]
    for extra in (" This only applies to single homeowners.", "</p><p>Only homeowners qualify."):
        limited = test(0, page=PAGE.replace("point is higher.", "point is higher." + extra))
        assert limited["meta"]["partial"] and limited["results"] == rows[:8]
        assert "Rent Assistance" not in limited["meta"]["notice"]
    one = test(0, page=PAGE.replace("Finder</a>.", "Finder</a>. More conditions apply.", 1))
    assert one["results"] == rows[:8]+rows[16:] and one["meta"]["partial"]
    missing = test(0, *args, page=income.replace(" combined", "", 1))
    assert missing["results"] == other["results"][:1] + other["results"][2:] and missing["meta"]["partial"]
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture asset and income limits, dates, conditions, partial rates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 24 and not data["meta"]["partial"]
        print("[PASS] live asset limits", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
