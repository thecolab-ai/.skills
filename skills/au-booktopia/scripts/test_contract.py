#!/usr/bin/env python3
"""Offline edition identity and failure checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import fixtures, ISBN, PAGE, URL


def check(value, code, page=PAGE):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(output):
        if isinstance(page, Exception):
            fetch.side_effect = page
        else:
            fetch.return_value = (page.encode(), "text/html", URL)
        assert cli.main([value, "--json"]) == code
        assert fetch.call_count == (0 if code == 2 else 1)
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    assert check(URL + "?ref=x", 0)["meta"]["source_url"] == cli.BASE + "/book/" + ISBN + ".html"
    assert check("978-0-7333-4475-6", 0)["results"][0]["isbn13"] == ISBN
    for value in ("9780733344757", "unknown", URL.replace("www.", "other."), ""):
        check(value, 2)
    for bad in ("", PAGE[:-15], PAGE.replace(ISBN, "9781923135444", 1),
                PAGE.replace("AUD", "NZD"), PAGE.replace("salePrice", "oldPrice"),
                PAGE.replace("27.99", "2.99", 1), PAGE.replace("false", "true"),
                PAGE.replace("2026-11-30", "2026-02-30"), PAGE.replace("Booktopia", "Other")):
        check(ISBN, 6, bad)
    check(ISBN, 4, cli.nzfetch.Blocked("403"))
    check(ISBN, 5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("429", retry_after="120")
    assert check(ISBN, 4, limited)["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
