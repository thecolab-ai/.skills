#!/usr/bin/env python3
"""Check package prices and general terms together."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/cruise.html").read_text(encoding="utf-8")
TERMS = """<html><p>All prices stated in New Zealand Dollars and include Goods and Services Tax.</p>
<li>Child rate applies to ages 4 to 14.</li><li>Children under four free with paying adult.</li></html>"""


def invoke(key="cruise"):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([key, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    package = cli.URL + cli.PACKAGES["cruise"][0]
    terms = TERMS.encode(), "text/html", cli.TERMS
    for final, expected in ((package, 0), (cli.URL, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(SAMPLE.encode(), "text/html", final), terms]):
            assert invoke()[0] == expected
    with patch.object(cli, "fetch_text", side_effect=[SAMPLE, TERMS]) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke()
        assert not code and data["meta"]["total"] == 3 and data["meta"]["partial"]
        assert [x["price"] for x in data["results"]] == ["NZ$179", "NZ$90", "Free"]
        meta = data["meta"]
        assert meta["paging_complete"] and meta["latest_data"] == "unknown"
        assert meta["quick_details"]["May - September - Departs at"] == "11.00 am & 1:30 pm"
        assert meta["terms_url"] == cli.TERMS and "paying adult" in meta["general_terms"][2]
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, '<a rel="next">' + SAMPLE, '<a rel=next>' + SAMPLE,
                       SAMPLE.replace("price__amount", "other"), SAMPLE.replace("NZ$", "US$"),
                       SAMPLE.replace("May - September", "May"),
                       SAMPLE.replace("customer-type prices__list", "other", 1)):
            fetch.side_effect = [broken, TERMS]
            assert invoke()[0] == 6
        for bad in (TERMS[:-10], TERMS.replace("Child rate", "Youth"), TERMS.replace("Dollars", "Currency")):
            fetch.side_effect = [SAMPLE, bad]
            assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = [SAMPLE, exc]
            code, error = invoke()
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: seasonal times, prices, terms and errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["quick_details"]["Departs from"] == "Milford Sound"
    assert data["meta"]["total"] == 3 and len(data["meta"]["general_terms"]) == 3
    print("[PASS] live cruise-only departures, terms and fares")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
