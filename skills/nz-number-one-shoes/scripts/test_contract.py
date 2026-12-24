#!/usr/bin/env python3
"""Verify the CLI handles redirects, pricing, bad pages and network errors offline."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, page, fixture
from contract_test import audit_skill


def run(expected, response, number=2):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]), redirect_stdout(StringIO()) as out:
        assert cli.main(["school", "--page", str(number), "--json"]) == expected
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE + "/search")
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if expected:
        assert not data["results"] and data["error"]["code"] == expected
    return data


def checks():
    fixture()
    sample = page(SAMPLE)
    last = run(0, sample)["meta"]
    assert last["returned"] == 1 and last["next_page"] is None and not last["paging_complete"]
    first = deepcopy(SAMPLE)
    first["pagination"]["currentPage"] = 1
    first["items"][0]["stylecolour"]["variants"] = [dict(currency="NZD", unitprice="55.00")]
    result = run(0, page(first), 1)
    assert result["meta"]["next_page"] == 2 and result["results"][0]["promotion"] is None
    run(6, page(first))
    run(2, page(first), 3)
    run(2, sample, 0)
    run(2, page(dict(SAMPLE, type="category")))
    run(2, "<html>Sorry, we couldn't find any products to match your search.</html>")
    run(4, "<html>Client Challenge</html>")
    run(6, "")
    run(6, page(dict(SAMPLE, items=[])))
    for old, new in (("NZD", "AUD"), ("79.99", "79.90"), ("79.99", "0"),
                     ("2027-01-04", "2027-02-31"), ("school", "other"),
                     ("</html>", ""), ("unitprice", "rrp"), ("/sample-", "//other-")):
        run(6, sample.replace(old, new, 1))
    run(5, cli.nzfetch.FetchError("timeout"))
    run(4, cli.nzfetch.Blocked("403"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert run(4, limited)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["pagination", "variant pricing", "redirects", "network"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
