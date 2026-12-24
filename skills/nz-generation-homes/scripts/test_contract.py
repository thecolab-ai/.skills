#!/usr/bin/env python3
"""Verify regional indexes, links, duplicate displays, dates and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill

ROOT = Path(__file__).resolve().parents[1]
INDEX, LIST, PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
SEARCH = ["search", "canterbury", "amberley"]
URL = cli.BASE + "/canterbury/house-and-land-packages/downsize-without-compromise-in-amberley"
SHOW = ["show", URL]


def check(code, args, *pages, redirect=False):
    items = iter(pages)

    def fake(url, **kwargs):
        item = next(items)
        if isinstance(item, Exception):
            raise item
        return item.encode(), "text/html", cli.HOME if redirect else url

    buf = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fake), patch.object(cli.time, "sleep") as pause, redirect_stdout(buf):
        actual = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert actual == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    if args[0] == "search":
        pause.assert_called_once_with(5)
    assert data["meta"]["total"] == len(data["results"]) and data["meta"]["paging_complete"]
    return data["results"]


def check_fixtures():
    rows = check(0, SEARCH, INDEX, LIST)
    assert len(rows) == 2 and rows[0]["url"] == URL
    assert cli.PACKAGE.fullmatch(URL + ".-new") and cli.PACKAGE.fullmatch(URL.rsplit("/", 1)[0] + "/-2")
    row, = check(0, SHOW, PAGE)
    assert row["price_nzd"] == "679000" and row["beds"] == "2"
    assert row["lot_m2"] == "400" and row["floor_m2"] == "135"
    assert row["modified"] == "2026-12-17T12:53:44+13:00"
    check(2, ["search", "unknown"])
    check(2, ["search", "canterbury", "absent"], INDEX, LIST)
    check(2, [*SEARCH, "--page", "2"])
    blank = LIST[:LIST.index("<url>")] + "</urlset>"
    assert check(0, SEARCH, INDEX, blank) == []
    with patch.object(cli, "fetch", side_effect=[INDEX, blank]), patch.object(cli.time, "sleep"):
        assert_empty_text(cli.main, SEARCH, "No packages in this regional sitemap")
    for bad in (blank.replace("</urlset>", "Unable to load</urlset>"), blank.replace("</urlset>", ""),
                blank.replace("sitemaps.org", "example.org"), "<urlset/>"):
        check(6, SEARCH, INDEX, bad)
    for url in (URL + "?x", URL + "/..", URL.replace("www.", "other.")):
        check(2, ["show", url])
    check(6, SHOW, PAGE, redirect=True)
    check(6, SEARCH, INDEX, LIST.replace(rows[1]["url"], URL))
    check(6, SEARCH, INDEX, LIST.replace("canterbury", "northland"))
    check(6, SEARCH, INDEX, LIST[:-10])
    check(6, SEARCH, INDEX.replace("houseAndLandPackages", "other"))
    for old, new in (("679,000", "679,001"), ("$679,000", "from $679,000"), ("135 ", "134 "),
                     ("&#13217;", "sq ft"), ("Lot size:", "Land:"), ("2026", "2099"), ("</html>", "")):
        assert old in PAGE
        check(6, SHOW, PAGE.replace(old, new, 1))
    check(6, SHOW, "")
    check(4, SEARCH, cli.nzfetch.Blocked("challenge"))
    check(5, SHOW, cli.nzfetch.FetchError("unavailable"))
    error = check(4, SEARCH, INDEX, cli.nzfetch.RateLimited("429", retry_after="15"))
    assert error["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("regional sitemaps, package facts and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
