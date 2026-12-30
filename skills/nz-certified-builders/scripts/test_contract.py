#!/usr/bin/env python3
"""Check index paging, profile scope and fail-closed paths."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE, ROW = SAMPLE["profile"], SAMPLE["record"]
PROFILE = ["profile", "example-construction-limited"]
SEARCH = ["search", "construction", "--page", "2"]


def check(source, code=0, args=PROFILE):
    out = io.StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[source]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23, tzinfo=cli.nztime.NZ)):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.ROOT)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] == (0 if source == [] else 1)
    return data


def check_fixtures():
    for term in ("Hawke’s Bay", "Hawke's Bay", "Wānaka", "A-B", '"Example Homes"'):
        data = check([ROW], args=["search", term, "--page", "2"])
        query = parse_qs(urlsplit(data["meta"]["source_url"]).query)
        assert query["search"] == [term] and query["page"] == ["2"], query
    for term in ("Hāwke’s–Bay", "Hawke's Bay", "Hawkes Bay"):
        data = check([ROW], args=["search", term, "--plain"])
        assert "?search=hawkes+bay&" in data["meta"]["source_url"]
    assert "?search=new+plymouth&" in check([ROW], args=["search", "New–Plymouth", "--plain"])["meta"]["source_url"]
    broken = dict(ROW, title="Bad &amp; Co", url=cli.ROOT + "/wrong/")
    mixed = check([broken, ROW, None], args=SEARCH)
    assert mixed["results"][0]["slug"] == PROFILE[1] and mixed["meta"]["skipped_count"] == 2
    assert mixed["meta"]["skipped"] == ["result 1 (Bad & Co)", "result 3"]
    dup = dict(ROW, url=cli.PROFILES + "duplicate/")
    mixed = check([dup, ROW, dup], args=SEARCH)
    assert mixed["meta"]["skipped_count"] == 2 and mixed["results"][0]["slug"] == PROFILE[1]
    with patch.object(cli, "fetch_reply", return_value=[ROW, broken]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(SEARCH) == 0
    assert "Skipped 1" in out.getvalue() and "Bad & Co" in out.getvalue()
    data = check([ROW], args=SEARCH)
    assert "page=2" in data["meta"]["source_url"] and data["meta"]["partial"]
    assert data["meta"]["total"] is None and data["results"][0]["slug"] == PROFILE[1]
    result = check(PAGE)
    assert result["meta"]["latest_data"].endswith("+13:00")
    row, = result["results"]
    assert row["areas"] == ["Invercargill"] and len(row["services"]) == 2
    assert check(PAGE.replace("Invercargill", ""))["results"][0]["areas"] is None
    assert check(PAGE.replace("Invercargill", "East</span><span>West"))["results"][0]["areas"] == ["East", "West"]
    no_terms = PAGE.split('<span class="jet-listing-dynamic-terms__prefix">')[0] + "<p>" + PAGE.split("<p>")[1]
    assert check(no_terms)["results"][0]["services"] is None
    for old, new in (("2026", "2099"), ("</html>", ""), ("__link", "__other"), ("Areas Covered", "Phones"),
                     ("example-construction", "other"), ("</html>", '<a rel="next"></a></html>')):
        assert old in PAGE
        check(PAGE.replace(old, new, 1), 6)
    for bad in ([dict(ROW, subtype="post")], [dict(ROW, url="https://example.com")], {}, [ROW, ROW]):
        check(bad, 6, SEARCH)
    check([], 2, SEARCH)
    first = ["search", "zzqxv94726"]
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    data = check(empty, args=first)
    assert data["results"] == [] and "No profiles listed" in data["meta"]["note"]
    with patch.object(cli, "fetch_reply", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(first) == 0 and "No profiles listed" in out.getvalue()
    check("", 6)
    for args in (["profile", "../other"], ["search", "   "], SEARCH[:-1] + ["0"]):
        check(None, 2, args)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    args = ["search", "NZ homes"]

    def redirected(url, **kwargs):
        path, query = url.split("?")
        pairs = reversed(query.replace("+", "%20").split("&"))
        return body, "application/json", path + "/?" + "&".join(pairs)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirected) as fetch:
        reply = cli.run(args)
        assert "error" not in reply and reply["results"] == []
        url = fetch.call_args.args[0]
    for final in (url.split("?")[0], url.replace("search=", "other="),
                  url.replace("subtype=businesses", ""), url + "&search=other"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            error = cli.run(args)["error"]
            assert error["code"] == 6 and "Redirect" in error["message"]

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "text/html", url)):
        assert cli.run(args)["error"]["code"] == 6


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main([*SEARCH, "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_redirects()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("profile, paging, missing details and failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
