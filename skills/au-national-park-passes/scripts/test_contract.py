#!/usr/bin/env python3
"""Offline tests of fees, units, labels, dates, notices and transport conditions."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import page, fixture
from contract_test import audit_skill


def check(park, html="", expected=0, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([park, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    for park in cli.URLS:
        html = page(park)
        meta = check(park, html)["meta"]
        assert not meta["partial"] and meta["currency"] == "AUD"
        for bad in ["", html[:-10], html.replace("2026-11-", "2020-11-"), html.replace("2026-11-", "2999-11-"),
                    html.replace("</html>", '<a rel="next">Next</a></html>'), html.replace("</tr>", "", 1),
                    html.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')]:
            check(park, bad, expected=6)
    for park, price in (("uluru", "$12"), ("kakadu", "$3 per pass"), ("booderee", "$2 per pass")):
        m = check(park, page(park).replace(price, ""))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == m["total"] - 1
    for park, text in [("uluru", 'rowspan="2"'), ("uluru", "excludes tour or hire vehicles"),
                       ("uluru", "under 18"), ("kakadu", "Dry Season"), ("kakadu", "October 2026"),
                       ("kakadu", "7 days"), ("kakadu", "carer"), ("booderee", "concession"),
                       ("booderee", "on foot or by bicycle"), ("booderee", "pre-purchase")]:
        check(park, page(park).replace(text, ""), expected=6)
    check("unknown", expected=2)
    check("kakadu", expected=4, failure=cli.nzfetch.Blocked("403"))
    check("uluru", expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check("booderee", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
