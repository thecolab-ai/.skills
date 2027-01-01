#!/usr/bin/env python3
"""Offline verification of Law Society search and profile results."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, SEARCH, PROFILE, fixtures
from contract_test import run_contract_test

ARGS = ["Example", "--page", "2"]


def check(code, args=ARGS, page=SEARCH, profile=PROFILE):
    def fetch(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        body = page if url.startswith(cli.SEARCH) else profile
        return body.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 10)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixtures()
    detail = [*ARGS, "--record", "1"]
    data = check(0, detail)
    assert data["results"][0]["registered_name"] == "Test Example"
    assert data["meta"]["paging_complete"] and not data["meta"]["all_matches_returned"]
    assert data["results"][0]["profile_retrieved_at"].endswith("Z")
    page = SEARCH.replace('data-page="2"', 'data-page="1"').replace('size="2"', 'size="1"')
    page = page.replace("</small>", "Example &amp; Co</small>").replace(
        "</h3>", '</h3><span><small class="c-lawyer-list__city">Test City</small></span>')
    data = check(0, ["Example"], page)
    assert data["meta"]["next_page"] == 2 and data["results"][0]["workplace"] == "Example & Co"
    assert data["results"][0]["city"] == "Test City"
    for args in ([], ["Li"], ["  "], ["123"], ["Example", "--page", "0"], [*ARGS, "--record", "2"]):
        check(2, args)
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["Zzqxvzxq"]
    for url, code in ((cli.SEARCH + "?page=1&Name=Zzqxvzxq", 0), (cli.SEARCH, 6),
                      (cli.SEARCH + "?Name=Zzqxvzxq&page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)):
            assert cli.run(args).get("error", {}).get("code", 0) == code
    data = check(0, args, empty)
    assert data["results"] == [] and "No lawyers listed" in data["meta"]["note"]
    with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0 and "No lawyers listed" in out.getvalue()
    for bad in ("Unable to load", "<a rel='next'>Next</a>", "<a rel = next>Next</a>", "Showing 0 of 3 results"):
        check(6, args, empty.replace("</ul>", "</ul>" + bad))
    check(6, page=SEARCH.replace("<ul", "Showing 0 of 0 results<ul"))
    check(0, page=SEARCH.replace("<ul", "Showing 1 of 3 results<ul"))
    check(6, args, empty.replace("Showing 0 of 0 results", "Maintenance"))
    check(6, args, empty.replace("Zzqxvzxq", "Someone"))
    check(2, args + ["--page", "2"], empty.replace('page="1"', 'page="2"'))
    for old, new in (("</html>", ""), ("__company", "__other"), ('total="3"', 'total="4"'),
                     ('page="2"', 'page="1"'), ("/register/", "//other/"), ('value="Example"', 'value="Other"')):
        check(6, page=SEARCH.replace(old, new))
    for old in ("Test Example", "Admitted", "</dl>", "expires on", "</html>", "Regulatory details"):
        check(6, detail, profile=PROFILE.replace(old, "Changed"))
    check(6, detail, profile=PROFILE.replace("2027", "2024"))
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    check(5, page=cli.nzfetch.FetchError("timeout"))


def regressions():
    item = SEARCH[SEARCH.index("<li"):SEARCH.index("</li>") + 5]
    second = item.replace("test-example", "second-example").replace("Test (Demo) Example", "Second Examples")
    page = SEARCH.replace('total="3"', 'total="4"').replace("</ul>", second + "</ul>")
    rows = check(0, page=page)["results"]
    assert [r["name_contains_terms"] for r in rows] == [True, False]
    for bad in (item.replace("__company", "__other"), item.replace("/register/", "//other/"),
                item.replace("test-example", "second-example").replace("__name", "__bad")):
        partial = page.replace(item, bad).replace("<ul", "Showing 2 of 4 results<ul")
        data = check(0, page=partial)
        assert data["results"] == rows[1:] and data["results"][0]["record"] == 2
        meta = data["meta"]
        assert meta["page_count"] == 2 and meta["returned"] == meta["skipped_count"] == 1
        assert "record 1" in meta["skipped"][0] and "Skipped 1" in meta["note"]
        assert not meta["all_matches_returned"]
        check(6, [*ARGS, "--record", "1"], partial)
        record = check(0, [*ARGS, "--record", "2"], partial, PROFILE.replace("Test Example", "Second Examples"))
        assert record["results"][0]["registered_name"] == "Second Examples"
    duplicate = check(0, page=page.replace(second, item))
    assert duplicate["meta"]["skipped"] == ["record 2 (Test (Demo) Example)"]
    query = "Mārie O’Test–Example"
    page = SEARCH.replace('value="Example"', f'value="{query}"').replace("Test (Demo) Example", "Marie O'Test-Example")
    assert check(0, ["Ma\u0304rie O’Test–Example", "--page", "2"], page)["results"][0]["name_contains_terms"]
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    check(6, ["Zzqxvzxq"], "<h2>Maintenance</h2>" + empty)
    for name in ("Maintenance", "Unavailable"):
        page = empty.replace("Zzqxvzxq", name)
        assert check(0, [name], page)["meta"]["total"] == 0
        check(6, [name], "<h2>Service <b>unavailable</b></h2>" + page)
    # A pasted display name includes parentheses around the preferred name.
    name = "Test (Demo) Example"
    page = SEARCH.replace('value="Example"', f'value="{name}"')
    assert check(0, [name, "--page", "2"], page)["results"][0]["name_contains_terms"]


if __name__ == "__main__":
    regressions()
    checks()
    raise SystemExit(run_contract_test(ROOT))
