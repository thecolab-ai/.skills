#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    year = cli.date.today().year + 1
    url = cli.ROOT + "sample"
    card = (FIXTURES / "card.html").read_text()
    page = card.format(first=f"{year}-05-11", last=f"{year}-05-13", url=url)
    detail = (f'<html><link rel="canonical" href="{url}"><h1>Example &amp; Company</h1>'
              '<ul class="pricingTable list-unstyled"><li><strong>Pass</strong> - $1 - $9</li></ul>'
              '<p>Age notice.<br /><br /><strong>EARLY BIRD TICKETS</strong><br />'
              'Sale runs from 1 May, 10 AM until&nbsp;3 May, 5 PM.<br><br>Other notes.</p>'
              '<p>Processing Fee Info:<br>Example fee applies per transaction</p></html>')
    with patch.object(cli, "fetch_text", side_effect=[page, detail]):
        code, data = invoke("--show", "sample")
        assert code == 0 and data["meta"]["latest_data"] == f"{year}-05-13"
        row, = data["results"]
        assert row["listed_prices"] == ["Pass - $1 - $9"]
        assert row["fee_notices"] == ["Example fee applies per transaction"]
        assert row["additional_price_lists"] == []
        assert row["early_bird_notices"] == [
            "EARLY BIRD TICKETS Sale runs from 1 May, 10 AM until 3 May, 5 PM."]
    second = ('<div id="scrollspy_pricing"><div class="pricingBlock"><h3>Day tickets</h3>'
              '<ul class="list-unstyled"><li><strong>Adult</strong> - $4</li>'
              '<li><strong></strong> - </li><li><strong>Family</strong> - $12</li></ul></div></div>')
    full = detail.replace("</html>", second + "</html>")
    with patch.object(cli, "fetch_text", side_effect=[page, full]):
        code, data = invoke("--show", "sample")
        row, = data["results"]
        assert code == 0 and row["listed_prices"] == ["Pass - $1 - $9"]
        assert row["additional_price_lists"] == [
            {"heading": "Day tickets", "prices": ["Adult - $4", "Family - $12"]}]
        assert "may disagree" in row["price_warning"]
    alt = full.replace("pricingBlock", "castBlock").replace("<strong>Adult</strong> - $4",
                                                            "Group - <strong>$4 (each)</strong>")
    cast = ('<div class="tab-pane " id="scrollspy_cast"><div class="castBlock"><h3>Cast</h3>'
            '<ul class="list-unstyled"><li>Performer</li></ul></div></div>')
    alt = alt.replace("</html>", cast + "</html>")
    with patch.object(cli, "fetch_text", side_effect=[page, alt]):
        code, data = invoke("--show", "sample")
        assert not code, data.get("error")
        extra, = data["results"][0]["additional_price_lists"]
        assert extra["prices"] == ["Group - $4 (each)", "Family - $12"]
    with patch.object(cli, "fetch_text", side_effect=[page, full.replace("pricingBlock", "other")]):
        assert invoke("--show", "sample")[0] == 6
    with patch.object(cli, "fetch_text", return_value=page):
        assert invoke("--show", "unknown")[0] == 2 and invoke("--date", "invalid")[0] == 2
        assert invoke("--date", f"{year}-05-12")[0] == 2
        assert invoke("--date", f"{year}-05-13")[0] == 0
    for bad in ("", page[:-10],
                '<a href="?p=2" rel="nofollow NEXT">More</a>' + page,
                '<a href="?page=2">Next</a>' + page,
                page.replace(str(year), "2001"), page + page,
                page.replace("11 May", "12 May"), page.replace("venue", "hall"),
                page.replace("</html>", '<a rel = "next">Next</a></html>')):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for bad in (detail.replace("pricingTable", "prices"), detail.replace("sample", "other"),
                detail.replace("$", ""), detail.replace("Company", "Concert")):
        with patch.object(cli, "fetch_text", side_effect=[page, bad]):
            assert invoke("--show", "sample")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] - data["meta"]["skipped_count"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
