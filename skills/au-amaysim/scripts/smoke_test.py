#!/usr/bin/env python3
"""Check amaysim offer durations and live plan cards."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def card(data):
    offer = bool(data["price_duration"])
    terms = "Ongoing is $45 for 95GB/28 days. Ends 6th January. New online services only." if offer else ""
    return """<article class="product-card product-card-plan test" data-plan-id="{id}" data-base-price="{price}" data-base-data="{gb}">
    <span data-mp-flag>{flag}</span><span data-mp-data>{shown_gb}</span>GB
    <div data-mp-data-sub></div><div data-mp-data-sub2>{data_duration}</div>
    $<span data-mp-price>{shown_price}</span><div data-mp-price-sub></div>
    <div data-mp-price-sub2>{price_duration}</div><div data-mp-terms>{terms}</div>
    <div class="product-card-renewal">{days} day renewal</div>
    <ul class="product-card-inclusions"><li>{label}</li><li>5G at max {cap}Mbps</li>
    <li>Critical Information Summary</li></ul></article>""".format(**data, terms=terms, flag="Bonus" if offer else "")


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    mobile, data = map(card, json.loads(sample.read_text()))
    page = (mobile + data + data + '"repo:modifyDate":"2026-01-03T08:40:38Z","xdm:text":"&lt;p>New online services only. All for use'
            '<p>New online services only. All for use in Australia. Personal use only.</p></html>')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)) as fetch:
        assert run("--days", "0")[0] == run("--kind", "voice")[0] == 2
        fetch.assert_not_called()
        code, result = run("--kind", "mobile", "--days", "28")
        row, = result["results"]
        assert not code and result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
        assert row["ongoing_aud"] == 45 and row["advertised_aud"] == 13 and row["price_duration"] == "first renewal"
        assert row["ongoing_gb"] == 95 and row["advertised_gb"] == 125 and row["data_duration"] == "three renewals"
        assert row["max_mbps"] == 200 and row["kind"] == "mobile"
        assert run("--kind", "data")[1]["results"][0]["offer"] is None
        assert run("--days", "99")[0] == 2
        for bad in ("", page[:-8], page.replace(data, ""), page.replace("data-base-price", "base"),
                    page.replace("2026-", "2099-"), page.replace("Mbps", ""), page + '<a rel="next">'):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert run()[0] == 6
        for partial in (page.replace("150Mbps", "100Mbps", 1), page.replace("three renewals", ""),
                        page.replace("95GB", "100GB")):
            fetch.return_value = (partial.encode(), "text/html", cli.URL)
            code, doc = run()
            assert code == 0 and doc["meta"]["skipped_count"] == 1 and len(doc["results"]) == 1
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        code, result = run()
        assert code == 4 and result["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: plan terms, durations, duplicates and failures")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert all(r["ongoing_aud"] > 0 and r["renewal_days"] > 0 for r in data["results"])
    print("[PASS] live SIM plans", len(data["results"]))
