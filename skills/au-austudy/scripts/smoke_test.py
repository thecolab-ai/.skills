#!/usr/bin/env python3
"""Check Austudy tables."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.INCOME if "--income" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, failure=None, now=datetime(2026, 12, 23), final=None):
        reply = (page.encode(), "text/html", final or (cli.INCOME if "--income" in args else cli.URL))
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    income = (ROOT / "tests/fixtures/income.html").read_text(encoding="utf-8")
    test(6, final=cli.URL.split("?")[0])
    test(6, "--income", page=income, final=cli.URL)
    data = test(0)
    assert data["meta"]["latest_data"] == "2026-01-01" and data["meta"]["page_updated"] == "2026-02-02"
    assert not data["meta"]["partial"]
    rows = data["results"]
    assert [r["maximum_aud"] for r in rows] == ["$677.20", "$854.20", "$677.20", "$733.20"]
    limits = test(0, "--income", page=income)
    assert limits["meta"]["latest_data"] is None and limits["meta"]["page_updated"] == "2026-06-03"
    assert not limits["meta"]["partial"]
    values = ["$1,697.17", "$1,791.67", "$1,995.84"]
    assert [r["maximum_income_before_zero_aud"] for r in limits["results"]] == values
    for r in limits["results"]:
        assert [x["rule"] for x in r["reductions"]] == [
            "50 cents for each dollar over $539", "$53.50 plus 60 cents for each dollar over $646"]
    test(2, "--group", "student")
    test(2, "--income", "")
    for day in (1, 31):
        now = datetime(2027, 1, day, 0, 5)
        for args, source in (((), PAGE), (("--income",), income)):
            old = test(0, *args, page=source, now=now)["meta"]
            assert "stale" in old["notice"] and old["page_updated"].startswith("2026")
            assert old["latest_data"] == (None if args else "2026-01-01")
    future = PAGE.replace("1 January 2026", "5 January 2027")
    early = test(0, page=future)["meta"]
    assert early["latest_data"] == "2027-01-05" and "not yet" in early["notice"]
    assert "stale" not in test(0, page=future, now=now)["meta"]["notice"]
    test(6, "--income", page=income, now=datetime(2026, 6, 2))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("fortnightly", "weekly"),
                 PAGE.replace("2026-02-02", "2026-02-01"), PAGE.replace("January", "Unknown"),
                 PAGE.replace("$", ""), PAGE.replace("<table", "<table hidden='hidden'"), income):
        test(6, page=page)
    for bad in ("", "TBC", "$85�.20", "<s>$854.20</s>", '<span class="hidden">$854.20</span>', "<!--$854.20-->"):
        item = test(0, page=PAGE.replace("$854.20", bad))
        assert item["results"] == rows[:1] + rows[2:] and item["meta"]["partial"]
        assert item["meta"]["missing"] == [rows[1]["situation"]] and item["meta"]["skipped_count"] == 1
    assert test(0, page=PAGE.replace("$854.20", "<b>$854.20</b>&nbsp;"))["results"] == rows
    assert test(0, page=PAGE.replace("A couple, no children", " A couple, with children "))["results"] == rows[:2]
    for old, new in (("$539-$646", "$539-$645"), ("gross", "net"), ("depleted,", "depleted, sometimes")):
        test(6, "--income", page=income.replace(old, new))
    for bad in (income.replace("over $646", "over $645", 1), income.replace("$1,697.17", "nil")):
        item = test(0, "--income", page=bad)
        assert item["results"] == limits["results"][1:] and item["meta"]["partial"]
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture schedules, dates, conditions, partial rates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 4 and not data["meta"]["partial"]
        print("[PASS] live basic", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
