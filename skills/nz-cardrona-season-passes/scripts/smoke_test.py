#!/usr/bin/env python3
"""Check both tabs, comparison and age terms before one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.json").read_text()
TERMS = ("All prices are in New Zealand dollars (NZD) and include GST. "
         "16.1 Ages a. Winter Season passes, age as at 1 June; b. Other products. "
         "16.2 The lift pass categories are: Student and other groups. "
         "16.3 Proof. Photos and identification 16.4 Details.</html>")


def page(raw):
    data = {"props": {"pageProps": {"currentCmsPage": {"cmsPageSections": json.loads(raw)}}}}
    return '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(data) + '</script></html>'


def replies(body, terms=TERMS):
    return [(body.encode(), "text/html", cli.URL), (terms.encode(), "text/html", cli.TERMS)]


def invoke(kind, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([kind, *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("day")[0] == 2 and not fetch.called
        for kind, adult in [("saver", "$1,119"), ("unlimited", "$1,579")]:
            fetch.side_effect = replies(page(SAMPLE))
            code, data = invoke(kind)
            assert not code and data["meta"]["total"] == 4 and data["meta"]["winter"] == 2027
            assert data["results"][1]["prices"]["Adult 18 - 64 years"] == adult
            assert data["results"][0]["sale_label"] == "Sold Out"
            assert data["results"][2]["sale_label"] == "Coming soon"
        for before, after in [("Adult:", "Senior:"), ("Winter 27", "Winter 23"), ("Drop 2 price", "Drop 3 price")]:
            fetch.side_effect = replies(page(SAMPLE.replace(before, after, 1)))
            assert invoke("unlimited")[0] == 6
        for body, terms in [("", TERMS), (page(SAMPLE), ""), (page(SAMPLE)+'<a rel="next">', TERMS)]:
            fetch.side_effect = replies(body, terms)
            assert invoke("saver")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("saver")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: both tabs, release labels, age columns and errors")
    code, data = invoke("unlimited")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert data["meta"]["age_terms"] and len(data["results"]) + data["meta"]["skipped_count"] == 4
        print("[PASS] live winter price panel and age terms, skipped", data["meta"]["skipped"])
