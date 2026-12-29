#!/usr/bin/env python3
"""Offline CLI contract and ASIC fees checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(group, page, data, expected=0, today=datetime(2026, 7, 1), redirect=None):
    output = io.StringIO()
    def reply(url, **kwargs):
        body = data if url == cli.URL else page
        if isinstance(body, Exception):
            raise body
        if url == cli.URL:
            body = json.dumps(data)
        return body.encode(), "", url + "/other" if url == redirect else url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output):
        clock.now.return_value = today
        code = cli.main([group, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"] in (cli.URL, cli.PAGE, cli.REVIEW)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if expected == 2:
            fetch.assert_not_called()
        return result


def check():
    page, data = check_fixtures()
    result = invoke("company", page, data)
    assert result["meta"]["total"] == 9 and result["meta"]["returned"] == 7
    assert "special purpose" in result["results"][5]["company_scope"]
    assert [r["aud"] for r in invoke("business-name", page, data)["results"]] == [221, 222]
    assert len(invoke("all", page, data)["results"]) == 9
    invoke("unknown", page, data, 2)
    swapped = [dict(r) for r in data]
    public, proprietary = (next(r for r in swapped if r["code"] == code) for code in ("A51", "A52"))
    public["description"], proprietary["description"] = proprietary["description"], public["description"]
    partial = invoke("company", page, swapped)
    assert partial["meta"]["skipped_count"] == 2 and len(partial["results"]) == 5
    invoke("all", page, data, 6, datetime(2026, 6, 30))
    assert "Old fee year" in invoke("all", page, data, today=datetime(2027, 7, 1))["meta"]["scope"]
    for bad in ([], data[:-1], {"next": 2}):
        invoke("company", page, bad, 6)
    for bad in (data[3:], data+[dict(data[0], amount="$100")],
                [dict(r, amount="$555") if r["code"] == "A51" else r for r in data],
                [dict(r, amount="") if r["code"] == "BZA" else r for r in data],
                [dict(r, description="company") for r in data], data + [None]):
        meta = invoke("company", page, bad)["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(meta["skipped"]) > 0
        assert not meta["complete_page"] and meta["returned"] >= 5
    short = [r for r in data if r["code"] != "BZA"]
    partial = invoke("“Būsiness—Name”", page, short)
    assert partial["meta"]["skipped_count"] == 1 and "BZA" in partial["meta"]["skipped"][0]
    assert [r["aud"] for r in partial["results"]] == [222]
    invoke("business-name", page, [r for r in short if r["code"] != "BZB"], 6)
    for bad in ("", "<!--" + page + "-->", page + page, page.split("three years")[0],
                page.replace("From 1 July", "From 1 May"), page + '<a rel="next">Next</a>'):
        invoke("all", bad, data, 6)
    assert invoke("all", page.replace("BZA", "BZB"), data)["meta"]["skipped_count"] == 2
    malformed = page.replace('data-fee-amount="I02"', 'data-fee-amount="unexpected"')
    partial = invoke("all", malformed, data)
    assert partial["meta"]["skipped_count"] == 1 and "I02" in partial["meta"]["skipped"][0]
    invoke("all", page + "<a rel='next'>", data, 6)
    invoke("all", page + """<a rel = 'nofollow next' href="?page=2">More</a>""", data, 6)
    partial = invoke("all", page.replace("more than", "under"), data)
    assert "LPF2_ETM" in partial["meta"]["skipped"][0] and len(partial["results"]) == 8
    for url in (cli.PAGE, cli.URL):
        invoke("all", page, data, 6, redirect=url)
    review = "<p>Current annual company fees are:</p><ul>" + "".join(
        f'<li><span data-fee-amount="{code}">{{{code}}}</span> for {label}</li>'
        for code, label in cli.REVIEW_TYPES.items()) + "</ul>"
    extended = [dict(r, description=cli.REVIEW_TYPES[r["code"]].replace("except ", "except a "))
                if r["code"] in ("A51", "A52") else r for r in data]
    extended += [dict(code="A58", amount="$123", description="<span>A special purpose company that is a proprietary company*</span>"),
                 dict(code="A53", amount="$321", description="A special purpose company that is not a proprietary company *")]
    result = invoke("annual-review", review, extended)
    assert result["meta"]["annual_review_page"] == cli.REVIEW and not result["meta"]["partial"]
    assert [r["aud"] for r in result["results"]] == [168, 123, 321, 1234]
    assert "special purpose company (public)" in result["results"][2]["item"]
    wrong = [dict(r, description="A public company (except a special purpose company)") if r["code"] == "A51"
             else r for r in extended]
    partial = invoke("annual-review", review, wrong)
    assert partial["meta"]["skipped_count"] == 1 and "A51" in partial["meta"]["skipped"][0]
    swapped = extended[:-2] + [dict(extended[-2], description=extended[-1]["description"]),
                               dict(extended[-1], description=extended[-2]["description"])]
    assert invoke("annual-review", review, swapped)["meta"]["skipped_count"] == 2
    partial = invoke("annual-review", review.replace("{A53}", "{A58}"), extended)
    assert len(partial["results"]) == 3 and "A53" in partial["meta"]["skipped"][0]
    missing = review[:review.index("<li>")] + review[review.index("</li>") + 5:]
    partial = invoke("annual-review", missing, extended)
    assert partial["meta"]["skipped_count"] == 1 and "A52" in partial["meta"]["skipped"][0]
    invoke("annual-review", page, extended, 6)
    invoke("annual-review", review, extended, 6, redirect=cli.REVIEW)
    invoke("all", cli.nzfetch.Blocked("blocked"), data, 4)
    invoke("company", page, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke("business-name", page, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-asic-fees", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
