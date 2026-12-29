#!/usr/bin/env python3
"""Offline checks with a trimmed NSW campground page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/main.html").read_text(encoding="utf-8")
XML = (ROOT / "tests/fixtures/directory.xml").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, xml=XML, page=HTML, failure=None, redirect=""):
    replies_iter = iter([failure] if isinstance(failure, Exception) else failure or [xml, page])

    def fetch(url, **kwargs):
        reply = next(replies_iter)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "application/xml" if url == cli.URL else "text/html", url + redirect

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.URL, cli.PREFIX + "main-campground")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    named = XML.replace("pebbly-beach-campground-murramarang-national-park", "rock-and-river")
    match = invoke(0, "search", "Rōck & River", xml=named)
    assert match["results"][0]["slug"] == "rock-and-river"
    assert invoke(0, "search", "Rock&amp;River", xml=named)["results"] == match["results"]
    invoke(2, "search", "&", xml=named)
    broken = XML.replace("<lastmod>", "<lastmod>bad", 1)
    good = invoke(0, "search", "pebbly-beach-campground-murramarang-national-park", xml=broken)
    assert good["meta"]["partial"] and good["meta"]["total"] == 2
    assert "Skipped 1" in good["meta"]["notice"] and "main-campground" in good["meta"]["notice"]
    invoke(6, "search", "main-campground", xml=broken)
    invoke(6, "details", "main-campground", xml=broken)
    duplicate = XML.replace("pebbly-beach-campground-murramarang-national-park", "pebbly-beach-campground-yuraygir-national-park")
    data = invoke(0, "details", "main-campground", xml=duplicate)
    assert data["meta"]["partial"] and "Skipped 2" in data["meta"]["notice"]
    assert "pebbly-beach-campground-yuraygir-national-park" in data["meta"]["notice"]
    invoke(6, "search", "pebbly-beach-campground-yuraygir-national-park", xml=duplicate)
    bad_url = XML.replace("<loc>", "<loc></loc><loc>", 1)
    bad_path = XML.replace("</loc>", "/extra</loc>", 1)
    assert "/extra" in invoke(0, "search", "a", xml=bad_path)["meta"]["notice"]
    amended = XML.replace("</loc>", "?other=value</loc>", 1)
    assert "?other" not in invoke(0, "search", "a", xml=amended)["meta"]["notice"]
    assert "sitemap row 1" in invoke(0, "search", "pebbly-beach-campground-murramarang-national-park", xml=bad_url)["meta"]["notice"]

    blank = XML.split("</url>")[0].replace("/main-campground</loc>", "</loc>") + "</url></urlset>"
    invoke(6, "search", "park", xml=blank.replace("lastmod", "date"))
    invoke(6, "search", "park", xml=XML.split("<url>")[0] + "</urlset>")
    invoke(6, "details", "park", xml=blank)
    invoke(6, "search", "park", xml=blank)
    invoke(0, "search", "a", redirect="/")
    invoke(6, "search", "a", redirect="/archive")
    old = invoke(0, "details", "main-campground", xml=XML.replace("2026", "2024"))
    assert "365" in old["meta"]["notice"] and old["results"][0]["older_than_year"]
    fractional = XML.replace("01:47:04Z", "01:47:04.1234567Z")
    assert invoke(0, "search", "main", xml=fractional)["results"][0]["modified_utc"].endswith(".1234567Z")
    hits = invoke(0, "search", "Pébbly–Beach")
    assert [r["slug"].split("-")[3] for r in hits["results"]] == ["murramarang", "yuraygir"]
    assert hits["meta"]["total"] == 3 and hits["meta"]["paging_complete"]
    data = invoke(0, "details", "main-campground")
    row, = data["results"]
    assert data["meta"]["source_url"] == row["url"] == cli.PREFIX + "main-campground"
    assert data["meta"]["latest_data"] == "2026-11-17T01:47:04Z"
    assert row["park"] == "Mungo National Park" and row["name"] == "Main campground"
    assert row["accommodation"]["Number of campsites"] == "33"
    assert "Caravan site" in row["accommodation"]["Camping type"]

    for label in ("Trip Intention Form", "Personal Locator Beacon"):
        extra = f'<tr><th>{label}</th><td style="min-height: 24px;"><p>Example</p></td></tr>'
        page = HTML.replace("</table>", extra + "</table>")
        data = invoke(0, "details", "main-campground", page=page)
        assert data["results"][0]["accommodation"][label] == "Example"
        assert not data["meta"]["partial"]

    no_table = HTML.split("<table")[0] + "</html>"
    data = invoke(0, "details", "main-campground", page=no_table)
    assert data["meta"]["partial"] and "No accommodation table" in data["meta"]["notice"]
    assert data["results"] == [dict(row, accommodation={})]

    no_park = HTML.replace('<p class="tabbedPageSubTitle"> Mungo National Park</p>', "")
    data = invoke(0, "details", "main-campground", page=no_park)
    assert data["meta"]["partial"] and "park" in data["meta"]["notice"]
    assert data["results"] == [dict(row, park=None)]


    intro = '<div class="overviewIntro"><p>Beside a creek in Example National Park.</p></div>'
    page = no_park.replace("<table", intro + "<table")
    site, = invoke(0, "details", "main-campground", page=page)["results"]
    assert site["park"] is None and "Example National Park" in site["overview"]
    notes = ('<link rel="stylesheet"><section><button>Other</button></section><button>Feedback</button>'
             '<p>One barbecue.</p><p><strong>Boat access only.</strong></p>'
             '<h2>Nearby</h2><p>Unrelated description</p>')
    page = no_table.replace("</html>", intro + notes + "</html>")
    data = invoke(0, "details", "main-campground", page=page)
    assert data["meta"]["partial"] and data["results"][0]["accommodation"] == {}
    assert data["results"][0]["description"] == "One barbecue. Boat access only."
    assert "facilities are unknown" not in data["meta"]["notice"]
    invoke(6, "details", "main-campground", page=no_table.replace("</html>", "Service unavailable</html>"))


def check_damaged_duplicate():
    # A bad timestamp must not let a conflicting copy pass in either order.
    record = "<url>" + XML.split("<url>")[1].split("</url>")[0] + "</url>"
    bad = record.replace("<lastmod>", "<lastmod>bad")
    for pair in (bad + record, record + bad):
        xml = XML.replace(record, pair)
        data = invoke(0, "search", "a", xml=xml)
        assert data["meta"]["total"] == 2 and "Skipped 2" in data["meta"]["notice"]
        invoke(6, "details", "main-campground", xml=xml)


def check_fractional_dates():
    stamps = [part.split("</lastmod>")[0] for part in XML.split("<lastmod>")[1:]]
    xml = XML.replace(stamps[0], "2026-01-01T00:00:00Z").replace(stamps[1], "2026-01-01T00:00:00.1Z")
    xml = xml.replace(stamps[2], "2026-01-01T00:00:00.1234567Z")
    assert invoke(0, "search", "a", xml=xml)["meta"]["latest_data"] == "2026-01-01T00:00:00.1234567Z"
    future = XML.replace(stamps[0], "2026-12-23T10:30:00.0000001Z")
    invoke(6, "search", "main-campground", xml=future)


def check_page_links():
    paged = HTML.replace("</html>", '<a href="?page=2">Next</a></html>')
    invoke(6, "details", "main-campground", page=paged)
    unrelated = HTML.replace("</html>", '<a href="/news?page=2">News</a></html>')
    invoke(0, "details", "main-campground", page=unrelated)


def check_outage():
    for message in ("Service <b>unavailable</b>", "This website is temporarily unavailable"):
        page = HTML.replace("</html>", f"<p>{message}</p></html>")
        invoke(6, "details", "main-campground", page=page)


def check_facility_notice():
    page = HTML.replace("Tent", "Tent. Toilets temporarily unavailable")
    invoke(0, "details", "main-campground", page=page)


def errors():
    for rel in ('rel = "NEXT"', 'rel="alternate next"', 'rel=next'):
        paged = HTML.replace("</html>", f'<link {rel} href="?page=2"></html>')
        invoke(6, "details", "main-campground", page=paged)
    invoke(2, "search", "missing")
    invoke(2, "details", "main")
    invoke(2, "details", "../main")
    invoke(2, "search", "")
    invoke(2, "search", "main", "--page", "2")
    for broken in ("", XML[:-25], XML.replace("urlset", "sitemapindex"),
                   XML.replace("2026", "2030"),
                   XML.replace("campgrounds", "other")):
        invoke(6, "details", "main-campground", xml=broken)
    for broken in ("", HTML[:-25], HTML.replace("Camping type", "Other"),
                   HTML.replace("main-campground", "other"), HTML.replace("33", ""),
                   HTML.replace("</table>", ""), HTML.replace("itemDetails", "other"),
                   HTML.replace("<tr>", "<tr><tr>"), HTML + '<a rel="next">Next</a>'):
        invoke(6, "details", "main-campground", page=broken)
    invoke(4, "details", "main-campground", failure=[XML, cli.nzfetch.Blocked("blocked")])
    invoke(4, "search", "main", failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, "search", "main", failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, "search", "main", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    check_fixture()
    check_damaged_duplicate()
    check_fractional_dates()
    check_page_links()
    check_outage()
    check_facility_notice()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
