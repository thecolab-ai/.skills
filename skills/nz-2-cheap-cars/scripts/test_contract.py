#!/usr/bin/env python3
"""Offline inventory count, sale, malformed card and network checks."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def run(code, page=SAMPLE, args=("--make", "sample"), error=None, local=False):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error) as get:
        result = cli.read([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if local:
        get.assert_not_called()
    if code:
        assert not result["results"]
    return result


def check():
    fixtures()
    data = run(0, args=["--location", "EaSt", "--model", "CITY", "--max-price", "8400"])
    m = data["meta"]
    assert m["currency"] == "NZD" and m["inventory_date"] is None
    assert m["paging_complete"] and m["total"] == 2 and m["returned"] == 1
    assert data["results"][0]["price_nzd"] == 8400 and "missing marker" in m["note"]
    assert len(run(0, args=["--location", "example"])["results"]) == 2
    for args in [[], ["--model", " "], ["--make", ""], ["--max-price", "0"], ["--max-price", "1.5"]]:
        run(2, args=args, local=True)
    for args in [["--model", "Cit"], ["--max-price", "8399"], ["--location", "North"], ["--make", "Z"]]:
        run(2, args=args)
    run(6, "")
    for old, new in [("2 cars", "3 cars"), ("2222", "1111"), ("8,400", "9,400"), ("12,345", "123"),
                     ("+ORC*", "includes ORC"), ("Now", "Save"), ("$12,900", ""),
                     ('data-location="Example East"', 'data-location="North"'),
                     ("2018 Sample Wagon GL", "Other"), ("data-price", "data-fee"),
                     ('href="/car/', 'href="//host/car/'), ("</html>", ""), ("View Car", "Sold")]:
        assert old in SAMPLE
        run(6, SAMPLE.replace(old, new, 1))
    run(6, SAMPLE + '<a rel="next">Next</a>')
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture price, count, filter and failure checks")
