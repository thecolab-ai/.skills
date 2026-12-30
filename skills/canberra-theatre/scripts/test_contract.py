#!/usr/bin/env python3
"""Check dates, cross-listings, missing fields, failures and input errors offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import CARD, fixture, page
from contract_test import audit_skill

OTHER = (CARD.replace("100", "101").replace("/example/", "/other/").replace("Light &amp; Shade", "Other")
         .replace("30 April – 1 May 2027", "").replace('span class="button">CANCELLED', 'a class="button">Buy')
         .replace("</span></span>", "</span></a>"))
MIXED = page(CARD + OTHER)


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 1, tzinfo=tz)


def check(*args, html=MIXED, expected=0, failure=None, final=cli.URL, detail="", detail_url=None):
    def fetch(url, **kwargs):
        if failure:
            raise failure
        if url == cli.URL:
            return html.encode(), "text/html", final
        return detail.encode(), "text/html", detail_url or url

    with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def check_empty():
    check(html=page("", "", ""), expected=6)
    check(html=page().replace("<li", "<article").replace("</li>", "</article>"), expected=6)


if __name__ == "__main__":
    check_empty()
    check(final=cli.URL + "moved/", expected=6)
    url = f"https://{cli.HOST}/show/other/"
    detail = (f'<link rel="canonical" href="{url}" /><h1 class="no-margin">Other</h1>'
              '<a><span class="visuallyhidden">Venue: </span>Studio</a>'
              '<div class="show-more__content-child"><h2>Wednesday 5 May 2027<br />7pm</h2></div></html>')
    cancelled = MIXED.replace('class="button">Buy', 'class="button">CANCELLED')
    row, = check("Other", "--month", "2027-05", detail=detail, html=cancelled)["results"]
    assert row["button"] == "CANCELLED" and row["start"] == row["end"] == "2027-05-05"
    assert row["date_source_url"] == url and row["venue"] == "Studio" and row["advertised_time"] == "7pm"
    # A second dated line cannot establish a single advertised day.
    multi = detail.replace("7pm", "7pm<br />Thursday 6 May 2027<br />2pm")
    check("Other", "--month", "2027-05", detail=multi, expected=6)
    assert check("Other", detail=multi)["results"][0]["dates"] is None
    assert check(html=page(CARD, CARD * 2))["results"][0]["categories"] == ["Comedy", "Popular Music"]
    tag = f'<a href="https://{cli.HOST}/category/music/" rel="category tag">Popular Music</a>'
    tagged = detail.replace("</html>", tag + "</html>")
    music, = check("Other", "--category", "Popular Music", detail=tagged)["results"]
    assert music["categories"] == ["Popular Music"] and music["category_source_url"] == url
    check("Other", "--category", "Comedy", detail=tagged, expected=2)
    check("Other", "--category", "Comedy", detail=tagged.replace("Popular Music", "Other"), expected=6)
    assert check(detail=detail)["results"][1]["dates"] == "Wednesday 5 May 2027"
    check("Other", "--month", "2027-03", detail=detail, expected=2)
    for broken in (detail.replace("Wednesday", "Sunday"), detail.replace("Other", "Someone"),
                   detail.replace(url, cli.URL), detail.replace("5 May", "31 February"), detail[:-7]):
        check("Other", "--month", "2027-05", detail=broken, expected=6)
    check("Other", "--month", "2027-05", detail=detail, detail_url=cli.URL, expected=6)
    dated = detail.replace(url, url.replace("other", "example")).replace(">Other<", ">Light &amp; Shade<")
    assert "venue" not in check("Light", detail=dated)["results"][0]
    assert check("Light", detail=dated.replace("Wednesday 5 May", "30 April – 1 May"))["results"][0]["venue"] == "Studio"
    with patch.object(cli, "lookup", return_value=check("Other", detail=detail)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Studio" in out.getvalue() and "7pm" in out.getvalue()
    with patch.object(cli, "show_details", side_effect=cli.nzfetch.Blocked("403")) as fetch:
        fallback = check()
        assert fetch.call_count == 1 and "unverified" in fallback["meta"]["note"]
    many = page(CARD + "".join(OTHER.replace("101", str(i)) for i in range(110, 116)))
    with patch.object(cli, "show_details", side_effect=ValueError) as fetch:
        assert check(html=many)["meta"]["returned"] == 7 and fetch.call_count == 4
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    assert cli.dates("5 – 9 March 2027") == ("2027-03-05", "2027-03-09")
    assert cli.dates("29 February 2028") == ("2028-02-29", "2028-02-29")
    unique = CARD.replace("100", "102").replace("Light &amp; Shade", "Matinee")
    remaining = check(html=page(CARD * 2 + unique))
    assert remaining["meta"]["skipped_count"] == 2 and remaining["results"][0]["title"] == "Matinee"
    assert check()["meta"]["returned"] == 2
    other, = check("Other")["results"]
    assert other["dates"] is None and not other["categories"] and other["button"] == "Buy"
    for args in [["--category", "COMEDY"], ["--month", "2027-04"], ["--month", "2027-05"]]:
        meta = check(*args)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        assert not check("light", *args)["meta"]["partial"]
    for args in [["missing"], ["--category", "boo"], ["--month", "2027-13"], [" "], ["Light", "--month", "2027-06"]]:
        check(*args, expected=2)
    check("Other", "--month", "2027-05", expected=6)
    for broken in [OTHER.replace("show-thumb-heading", "title"), OTHER.replace("show-thumb-date", "day"),
                   OTHER.replace("canberratheatrecentre.com.au", "example.org"), OTHER.replace("Buy", "")]:
        assert check(html=page(CARD + broken))["meta"]["skipped_count"] == 1
    assert "Old calendar" in check(html=MIXED.replace("2027", "2021"))["meta"]["note"]
    for bad in ["", MIXED[:-10], page("unavailable", "", ""), page(CARD * 2),
                MIXED.replace("30 April", "31 April"), MIXED.replace("30 April", "30 May"),
                MIXED.replace("</html>", '<a rel="next">Next</a></html>'), MIXED.replace("</li>", "")]:
        check(html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
