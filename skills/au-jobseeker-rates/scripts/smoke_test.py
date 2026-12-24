#!/usr/bin/env python3
"""Check JobSeeker Payment rates and income cut-offs."""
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
    assert data["meta"]["source_url"] == (cli.INCOME_URL if "--income" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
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
    payments = test(0)
    assert payments["meta"]["latest_data"] == "2026-10-29"
    assert payments["meta"]["effective_from"] == "2026-09-20"
    assert len(payments["results"]) == 6 and payments["results"][0]["amount_aud"] == "$824.90"
    assert payments["results"][-1]["situation"].endswith("large family.")
    assert payments["results"][-1]["amount_aud"] == "$1,068.20"
    limits = test(0, "--income", page=income)
    assert len(limits["results"]) == 9 and limits["meta"]["effective_from"] is None
    partner = limits["results"][-2]
    assert partner["amount_aud"] == "$2,711.67" and partner["income_basis"] == "your partner’s income"
    assert limits["results"][-1]["income_basis"] == "combined income"
    test(2, "--partner")
    test(0, now=datetime(2027, 3, 19))
    test(6, now=datetime(2027, 3, 20))
    test(6, now=datetime(2026, 10, 28))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("20 September 2026", "20 March 2026"),
                 PAGE.replace("Your situation", "Amount"), PAGE.replace("taxable", "non-taxable")):
        test(6, page=page)
    test(6, "--income", page=income.replace("working credits", "new credits"))
    test(6, "--income", page=income.replace("29 October", "28 October"))
    for old, new in (("$824.90", "$24.90"), ("home schooling", ""), ("15 hours", "1 hour")):
        data = test(0, page=PAGE.replace(old, new))
        assert data["meta"]["partial"] and len(data["results"]) == 5
    for old, new in (("</ul>", "</ul>This higher rate only applies for the first 12 weeks."),
                     ("<ul>", "Extra condition<ul>"), ("</li>", "</li>New restriction")):
        changed = test(0, page=PAGE.replace(old, new, 1))
        assert changed["meta"]["partial"] and changed["meta"]["skipped"] == ["payment row 6"]
        assert changed["results"] == payments["results"][:5]
    bold = test(0, page=PAGE.replace("$755.10", "<strong>$755.10</strong>"))
    assert bold["results"] == payments["results"] and not bold["meta"]["partial"]
    struck = test(0, page=PAGE.replace("$755.10", "<del>$755.10</del>"))
    assert struck["meta"]["skipped"] == ["payment row 5"] and len(struck["results"]) == 5
    duplicate = test(0, page=PAGE.replace(">Partnered<", "> Single, no children <"))
    assert duplicate["meta"]["skipped"] == ["payment row 1", "payment row 5"]
    for old, new in (("your partner’s income", "your income"), ("$2,711.67", ""),
                     ("$150.", "$50."), ("combined income</td>", "your income</td>")):
        data = test(0, "--income", page=income.replace(old, new))
        assert data["meta"]["partial"] and len(data["results"]) == 8
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture rates, income basis, partial rows, adjustment dates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 6 and not data["meta"]["partial"]
        print("[PASS] live payments", data["meta"]["effective_from"], data["meta"]["returned"], "rows")
