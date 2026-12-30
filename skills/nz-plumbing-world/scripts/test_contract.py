#!/usr/bin/env python3
"""Check missing and inconsistent directory and branch data offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import INDEX, DETAIL, check_fixture


def run(code, *args, index=INDEX, page=DETAIL, redirects=None):
    output = StringIO()
    replies = iter([index, page])

    def response(url, **kwargs):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", (redirects or {}).get(url, url)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch, \
            patch.object(cli, "EXPECTED", (1, 2)), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    url = cli.BASE + "/example" if fetch.call_count == 2 else cli.INDEX
    assert result["meta"]["source_url"] == url
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    assert run(0, "--find", "test")["meta"]["returned"] == 1
    assert run(0, "--find", "northland")["meta"]["returned"] == 2
    grouped = INDEX.replace("NORTHLAND", "BOP/CENT PLATEAU")
    for term in ("Bay of Plenty", "Central Plateau"):
        m = run(0, "--find", term, index=grouped)["meta"]
        assert m["returned"] == 2 and "whole BOP/CENT PLATEAU" in m["note"]
    run(2, "--find", "bay", index=grouped)
    run(6, index=INDEX.replace("</html>", '<li class="store-link"></li></html>'))
    for damaged in (INDEX.replace("/test", "/bad/path"), INDEX.replace("Tēst", "T�st")):
        result = run(0, index=damaged)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "NORTHLAND entry 2" in m["skipped"][0]
        assert m["total"] == 2 and m["returned"] == 1 and result["results"][0]["slug"] == "example"
        run(6, "--find", "test", index=damaged)
        run(6, "--branch", "test", index=damaged)
    run(6, index=INDEX.replace('class="store-link"', 'class="other"'))
    run(6, index=INDEX.replace('<li class="store-link"', '<ol class="store-link"', 1))
    branch = ("--branch", "example")
    renamed = INDEX.replace("Example", "Ōne–Two")
    detail = DETAIL.replace("Example", "Ōne–Two")
    geo = '<meta itemprop="latitude" content="-41.3" /><meta itemprop="longitude" content="174.1" />'
    detail = detail.replace("</html>", geo + "</html>")
    row = run(0, "--branch", " One Two ", index=renamed, page=detail)["results"][0]
    assert (row["latitude"], row["longitude"]) == (-41.3, 174.1)
    assert "latitude" not in run(0, *branch, index=renamed, page=detail.replace("174.1", "200"))["results"][0]
    duplicate = detail.replace("</html>", '<meta itemprop="longitude" content="unknown" /></html>')
    assert "latitude" not in run(0, *branch, index=renamed, page=duplicate)["results"][0]
    duplicate_slug = INDEX.replace("/test", "/example").replace("Tēst", "T�st")
    run(6, *branch, index=duplicate_slug)
    assert run(0, "--branch", "‘Exāmple’")["results"][0]["slug"] == "example"
    assert run(0, *branch)["results"][0]["phone"] == "09 000 0000"
    plain = DETAIL.split('<div itemprop="department">')[0] + '</div><div class="directions"></div></html>'
    plain = plain.replace('Northland itemprop', 'Northland</span><span itemprop')
    assert run(0, *branch, page=plain)["results"][0]["trade_hours"] is None
    winter = DETAIL.replace("Trade Hours", "Winter Hours").replace(
        "<p>Open:", '<p itemprop="description">May, June, July and August</p><p>Open:'
    ).replace("7am-5pm", "8am-5pm").replace("Closed: Sundays [Showroom and Trade]", "Saturday: 9am - Midday<br/>Sunday: Closed")
    row = run(0, *branch, page=winter)["results"][0]
    assert row["trade_hours"] is None and row["opening_hours"] == "Monday-Friday 9am-5pm"
    assert row["winter_hours"] == ("May, June, July and August Open: Monday-Friday 8am-5pm "
                                   "Saturday: 9am - Midday Sunday: Closed")
    run(6, *branch, page=winter.replace("May, June, July and August", ""))
    run(2, "--branch", "../../missing")
    run(2, "--find", " ")
    run(2, "--find", "unknown")
    for old, new in (("/test", "/example"), ("</html>", ""), ("1) ", "2) "), ("<html>", '<a rel="next">')):
        run(6, index=INDEX.replace(old, new))
    for old, new in (("0123", ""), ("openingHours", "hours"), ("Trade Hours", "Other"),
                     ("Monday", ""), ("Example", "Another"), ("</html>", "")):
        run(6, *branch, page=DETAIL.replace(old, new))
    run(6, index="")
    run(6, index=INDEX.replace("</html>", "<link rel = next></html>"))
    run(6, redirects={cli.INDEX: cli.BASE})
    url = cli.BASE + "/example"
    run(6, *branch, redirects={url: cli.BASE + "/test"})
    run(0, *branch, redirects={url: url + "/"})
    run(5, *branch, page=cli.nzfetch.FetchError("HTTP 404"))
    run(4, index=cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, index=limited)["error"]["retry_after"] == "60"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["branch links", "regular and trade hours", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
