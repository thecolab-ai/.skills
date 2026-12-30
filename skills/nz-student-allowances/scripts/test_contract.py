#!/usr/bin/env python3
"""Offline checks for weekly StudyLink rates and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None, final=None):
    out = io.StringIO()

    def fetch(url, **kwargs):
        return body.encode(), "text/html", url if final is None else final

    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or fetch):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0, ["--group", "couple-under-children"])
    assert result["meta"]["paging_complete"] and result["meta"]["listed"] == 20
    assert result["meta"]["effective_from"] == "2026-04-01" and len(result["results"]) == 4
    row = result["results"][1]
    assert row["category"].endswith("(each)") and row["net_at_m"] == "350.18" and row["gross"] == "399.01"
    loan, = invoke(0, ["--group", "loan"])["results"]
    assert loan["maximum"] == "333.48" and "gross" not in loan
    for old, new in (("</html>", ""), ("2026", "2025"), ("Gross", "Other"), ("569.40", "450"),
                     ("&quot;M&quot;", "S"), ("<td>", '<td colspan="2">'),
                     ("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, body=BODY.replace(old, new))
    group = invoke(0, ["--group", "‘Sīngle–Parent’"])
    assert group["results"][0]["group"] == "single-parent" and not group["meta"]["partial"]
    for old, new in (("286.35", "999.99"), ("321.64", "n/a"), ("<p>$286.35</p> </td> <td>", ""),
                     ("Under 24 years, at home - up to", "�"), ("<p>$286.35", " </td>note<td><p>$286.35")):
        data = invoke(0, body=BODY.replace(old, new))
        m = data["meta"]
        assert m["partial"] and m["listed"] == 20 and m["skipped_count"] == 1 and m["returned"] == 19
        assert m["skipped"][0]["group"] == "single" and m["skipped"][0]["position"] == 1
        assert m["skipped"][0]["category"] == ("�" if new == "�" else "Under 24 years, at home - up to")
        assert data["results"][0]["category"].startswith("Under 24 years, away")
    duplicate = BODY.replace("Independent Circumstances Allowance", "‘24 years or over, at hōme’")
    assert invoke(0, body=duplicate)["meta"]["skipped_count"] == 2
    bad_loan = BODY.replace("maximum a week", "per day")
    assert invoke(0, body=bad_loan)["meta"]["skipped"][0]["group"] == "loan"
    assert invoke(6, ["--group", "loan"], bad_loan)["meta"]["skipped_count"] == 1
    invoke(6, ["--group", "single-parent"], BODY.replace("535.97", "unknown"))
    weeks = """<h2>When you’ll get the increase</h2><ul>
    <li>In the week of 30 March, old rate.</li>
    <li>In the week of 6 April, both rates.<br />Tuesday exception on 3 April for Easter.</li>
    <li>In the week of 13 April, new rate.</li></ul>"""
    with_weeks = BODY.replace("<h2>New rates", weeks + "<h2>New rates")
    transition = invoke(0, body=with_weeks)["meta"]["payment_transition"]
    assert len(transition) == 3 and transition[1].endswith("both rates. Tuesday exception on 3 April for Easter.")
    for bad in (with_weeks.replace("Tuesday exception on 3 April for Easter.", ""),
                with_weeks.replace("3 April for Easter", "4 April for Easter"),
                with_weeks.replace("new rate.", ""), with_weeks.replace("old rate.", "�"),
                with_weeks.replace(weeks, weeks * 2)):
        data = invoke(0, body=bad)
        assert not data["meta"]["payment_transition"] and len(data["results"]) == 20
    assert not invoke(0, body=with_weeks.replace("30 March", "31 March"))["meta"]["payment_transition"]
    invoke(6, body="")
    invoke(6, body=BODY.replace("<main>", "<!--<main>").replace("</main>", "</main>-->"))
    invoke(6, final=cli.URL.rsplit("/", 1)[0] + "/")
    invoke(6, final=cli.URL + "/")
    invoke(2, ["--group", "unknown"])
    invoke(2, ["--page", "2"])
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
