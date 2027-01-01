#!/usr/bin/env python3
"""Check film card counts, optional years and cast and crew labels offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "detail.html").read_text(encoding="utf-8")
SEARCH = (FIX / "source-sample.json").read_text(encoding="utf-8")
LAST = ("search", "love", "--page", "10")
SHOW = ("show", "whale-rider")


def invoke(code, response, *args, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/plain", final or url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, SEARCH, *LAST)
    assert data["meta"]["paging_complete"] and data["meta"]["partial"]
    assert data["meta"]["total"] == 181 and data["meta"]["source_url"].endswith("pg=10")
    assert data["results"][0]["production_year"] == "1998"
    assert invoke(0, SEARCH.replace('"1998"', "null"), *LAST)["results"][0]["production_year"] is None
    record, = invoke(0, PAGE, *SHOW)["results"]
    assert record["runtime"] == "101.00 minutes"
    assert record["credits"]["Cast"][0]["role"] == "Sample role"
    assert record["credits"]["Crew"][0]["role"] == "Editor"
    blank, = invoke(0, PAGE.replace("Sample role", ""), *SHOW)["results"]
    assert blank["credits"]["Cast"] == [{"name": "Example", "role": None}]
    slug = "mārama-2"
    card, = invoke(0, SEARCH.replace("fine-weekend", slug), *LAST)["results"]
    assert card["slug"] == slug
    body = PAGE.replace("whale-rider", slug).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "text/html", url)) as fetch:
        film = cli.lookup(["show", card["slug"]])
    fetch.assert_called_once_with(cli.FILMS + "m%C4%81rama-2", expect_json=False, **cli.FETCH)
    assert film["results"][0]["url"] == card["url"]

    mixed = json.loads(SEARCH)
    good, = mixed["data"]
    mixed["data"].extend([dict(good, title="Bad link", url=cli.FILMS + "../bad"), good, None])
    mixed["meta"]["pagination"].update(total=4, count=4, current_page=1, total_pages=1, links={})
    page = invoke(0, json.dumps(mixed), "search")
    assert page["meta"]["partial"] and page["meta"]["paging_complete"]
    assert page["meta"]["skipped"] == 3 and page["meta"]["returned"] == 1
    assert "Bad link" in page["meta"]["warning"] and page["results"][0]["title"] == good["title"]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, PAGE, "show", "../invalid")
    invoke(2, SEARCH, "search", "  ")
    invoke(2, SEARCH, "search", "--page", "0")
    invoke(6, PAGE, "show", "wrong")
    invoke(6, "Unavailable<!--" + PAGE.split("</html>")[0] + "--></html>", *SHOW)
    invoke(6, SEARCH, "search", "love", "--page", "2")
    empty = '{"data":[],"meta":{"pagination":{"total":0,"total_pages":0}}}'
    invoke(6, empty, "search", "missing")
    blank = (FIX / "empty.json").read_text()
    invoke(2, blank, "search", "qxzvbnmzzq", "--page", "2")
    invoke(6, blank, "search", "qxzvbnmzzq", final=cli.API)
    invoke(6, SEARCH, *LAST, final=cli.API + "?q=love")
    invoke(6, PAGE, *SHOW, final=cli.FILMS + "other")
    invoke(0, SEARCH, *LAST, final=cli.API + "/?pg=10&q=love")
    invoke(6, blank.replace('"count":0', '"count":false'), "search", "qxzvbnmzzq")
    invoke(6, blank.replace('"links":{}', '"links":{"next":"page2"}'), "search", "qxzvbnmzzq")
    for extra in ({"error": "offline"}, {"status": "maintenance"}):
        invoke(6, json.dumps(dict(json.loads(blank), **extra)), "search", "qxzvbnmzzq")
    for extra in ({"error": "offline"}, {"errors": ["Search timed out"]}):
        invoke(6, json.dumps(dict(json.loads(SEARCH), **extra)), *LAST)
    for flags in (["--json"], []):
        args = ["search", "qxzvbnmzzq"] + flags
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (blank.encode(), "application/json", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No films listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for old, new in (("pg=9", "pg=7"), ("productionYear", "year"), ("181", "182"),
                     ("false", "0"), ("love", "other"), ("www.nzfilm.co.nz", "other")):
        invoke(6, SEARCH.replace(old, new), *LAST)
    for old, new in (("dateModified", "updated"), ("2025-", "2099-"), ("</html>", ""),
                     ("sub-text", "missing"), ("body-big", "changed"), ("datum", "value")):
        invoke(6, PAGE.replace(old, new, 1), *SHOW)
    invoke(4, cli.nzfetch.Blocked("403"), *SHOW)
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    invoke(2, missing, *SHOW)
    invoke(5, missing, *LAST)
    missing.retry_after = "30"
    assert invoke(5, missing, *SHOW)["error"]["retry_after"] == "30"
    invoke(5, cli.nzfetch.FetchError("unavailable"), *LAST)
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), *LAST)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] film pages, credits, role labels, dates, schema and errors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
