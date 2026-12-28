#!/usr/bin/env python3
"""Offline source and repository checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, cli, fixtures, invoke
from contract_test import audit_skill


def check_schedules():
    income = (ROOT / "tests/fixtures/income.html").read_text(encoding="utf-8")

    def get(*args, page=PAGE, code=0):
        url = cli.INCOME if "--income" in args else cli.URL
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url)):
            clock.now.return_value = datetime(2026, 12, 27)
            actual, data = invoke(*args)
        assert actual == code, data
        return data

    higher = get("--higher")
    for link in ('<a href="?page=2" rel = "nofollow NEXT">2</a>', '<link rel=next href="?page=2">',
                 "<link href='/other' rel='canonical'>"):
        get("--higher", page=PAGE.replace("</html>", link + "</html>"), code=6)
    for old, new in (("<ul>", "<ul>New applicants only. "), ("</li>", "</li> Exceptions apply.")):
        get("--higher", page=PAGE.replace(old, new, 1), code=6)
    unknown = get("--higher", page=PAGE.replace("Single, no children", "Ūnknown"))
    assert unknown["meta"]["missing"] == ["Single, no children"]
    assert "Ūnknown" in unknown["meta"]["skipped"][0]
    meta = higher["meta"]
    assert meta["schedule"] == "higher rates" and meta["latest_data"] is None
    assert "English language" in meta["notice"] and meta["total_expected"] == 2
    assert " or " in meta["notice"].split("long-term income support")[1]
    assert [(r["situation"], r["maximum_aud"]) for r in higher["results"]] == [
        ("Single, no children", "$799.70"), ("A couple, no children", "$733.20")]
    args = ("--income", "--after-payment")
    other = get(*args, page=income)
    meta = other["meta"]
    assert meta["schedule"] == "personal income after another payment" and meta["latest_data"] is None
    assert "26 of the last 39" in meta["notice"] and "after turning 22" in meta["notice"]
    assert meta["returned"] == meta["total_expected"] == 2
    assert [(r["situation"], r["maximum_income_before_zero_aud"]) for r in other["results"]] == [
        ("Single, no children", "$1,904.00"), ("Member of a couple with no children", "$1,791.67")]
    assert other["results"][0]["reductions"] == get("--income", page=income)["results"][0]["reductions"]
    for flags in (("--higher", "--income"), ("--after-payment",), ("--higher", "--after-payment")):
        assert "Use --higher" in get(*flags, code=2)["error"]["message"]
    for bad in (PAGE.replace("either of", "both of"), PAGE.replace("higher rate", "old rate"),
                PAGE.replace("fortnightly payment", "weekly payment"), PAGE.replace("Other rates", "Old rates")):
        get("--higher", page=bad, code=6)
    for bad in (income.replace("turning 22", "turning 21"), income.replace("26 of", "16 of"),
                income.replace("gross income", "net income"), income.replace("If your payment reduces", "Other"),
                income.replace("both of these", "one of these")):
        get(*args, page=bad, code=6)
    variant = income.replace("’", "'").replace("$539-$646", "$539–$646").replace("Single,", "Sīngle,")
    assert get(*args, page=variant)["results"][0]["situation"] == "Single, no children"
    assert get("--income", page=variant)["meta"]["returned"] == 3
    for bad in ("?", "<s>$799.70</s>", "<b>$799.70"):
        partial = get("--higher", page=PAGE.replace("$799.70", bad))
        assert partial["results"] == higher["results"][1:] and partial["meta"]["skipped_count"] == 1
        assert "Single, no children" in partial["meta"]["skipped"][0]
    partial = get(*args, page=income.replace("$1,904.00", "nil"))
    assert partial["results"] == other["results"][1:] and partial["meta"]["missing"] == ["Single, no children"]
    basic = PAGE.replace("$854.20", "nil")
    assert "Single, with children" in get(page=basic)["meta"]["skipped"][0]
    get(page=PAGE.replace("<html>", '<html><link rel="canonical" href="elsewhere">'), code=6)
    with redirect_stdout(io.StringIO()) as out, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(basic.encode(), "text/html", cli.URL)), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 27)
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "Single, with children" in out.getvalue()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_schedules()
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
