#!/usr/bin/env python3
"""Offline checks with a trimmed NSW walk and grading pages."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/overview.html").read_text(encoding="utf-8")
XML = (ROOT / "tests/fixtures/directory.xml").read_text(encoding="utf-8")
VISITOR = (ROOT / "tests/fixtures/visitor.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, xml=XML, page=HTML, visitor=VISITOR, failure=None, redirect=""):
    replies_iter = iter([failure] if isinstance(failure, Exception) else failure or [xml, page, visitor])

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
    assert data["meta"]["source_url"] in (cli.URL, cli.PREFIX + "the-coast-track")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    named = XML.replace("birrawanna-walking-track", "rock-and-river")
    match = invoke(0, "search", "Rōck & River", xml=named)
    assert match["results"][0]["slug"] == "rock-and-river"
    assert invoke(0, "search", "Rock&amp;River", xml=named)["results"] == match["results"]
    invoke(2, "search", "&", xml=named)
    broken = XML.replace("<lastmod>", "<lastmod>bad", 1)
    good = invoke(0, "search", "birrawanna-walking-track", xml=broken)
    assert good["meta"]["partial"] and good["meta"]["total"] == 2
    assert "Skipped 1" in good["meta"]["notice"] and "the-coast-track" in good["meta"]["notice"]
    invoke(6, "search", "the-coast-track", xml=broken)
    invoke(6, "details", "the-coast-track", xml=broken)
    duplicate = XML.replace("birrawanna-walking-track", "mount-kosciuszko-summit-walk")
    data = invoke(0, "details", "the-coast-track", xml=duplicate)
    assert data["meta"]["partial"] and "Skipped 2" in data["meta"]["notice"]
    assert "mount-kosciuszko-summit-walk" in data["meta"]["notice"]
    invoke(6, "search", "mount-kosciuszko-summit-walk", xml=duplicate)
    bad_url = XML.replace("<loc>", "<loc></loc><loc>", 1)
    bad_path = XML.replace("</loc>", "/extra</loc>", 1)
    assert "/extra" in invoke(0, "search", "a", xml=bad_path)["meta"]["notice"]
    amended = XML.replace("</loc>", "?other=value</loc>", 1)
    assert "?other" not in invoke(0, "search", "a", xml=amended)["meta"]["notice"]
    assert "sitemap row 1" in invoke(0, "search", "birrawanna-walking-track", xml=bad_url)["meta"]["notice"]

    blank = XML.split("</url>")[0].replace("/the-coast-track</loc>", "</loc>") + "</url></urlset>"
    invoke(6, "search", "park", xml=blank.replace("lastmod", "date"))
    invoke(6, "search", "park", xml=XML.split("<url>")[0] + "</urlset>")
    invoke(6, "details", "park", xml=blank)
    invoke(6, "search", "park", xml=blank)
    invoke(0, "search", "a", redirect="/")
    invoke(6, "search", "a", redirect="/archive")
    hits = invoke(0, "search", "Coast Track")
    assert hits["meta"]["total"] == 3 and hits["meta"]["paging_complete"]
    assert hits["results"][0]["slug"] == "the-coast-track"
    old = XML.replace("06:11:06Z", "06:11:06.3971982Z")
    assert invoke(0, "search", "summit", xml=old)["results"][0]["older_than_year"]
    data = invoke(0, "details", "the-coast-track")
    row, = data["results"]
    assert data["meta"]["source_url"] == row["url"] == cli.PREFIX + "the-coast-track"
    assert row["visitor_url"] == row["url"] + "/visitor-info"
    assert data["meta"]["latest_data"] == "2026-08-03T00:04:04Z"
    assert row["summary"]["Distance"] == "27km one-way" and row["summary"]["Grade"] == "Grade 4"
    assert row["grading"]["Gradient"] == "Very steep" and row["grading"]["Steps"] == "Many steps"

    short = "\n".join(line for line in VISITOR.splitlines()
                      if "<h4>Steps" not in line and "<h4>Quality of path" not in line)
    partial = invoke(0, "details", "the-coast-track", visitor=short)
    assert partial["meta"]["partial"]
    assert partial["results"][0]["grading"] == {**row["grading"], "Steps": None, "Quality of path": None}

    blocks = ('<div class="detailLeftCol__grade__block"><h4>Quality of path</h4>'
              '<p><b>Formed track:</b> Example.</p></div>'
              '<div class="detailLeftCol__grade__block"><h4>Steps</h4>'
              '<p><b>Many steps:</b> First.</p><p>Second.</p></div>')
    full = invoke(0, "details", "the-coast-track", visitor=short.replace("</html>", blocks + "</html>"))
    assert not full["meta"]["partial"]
    assert full["results"][0]["grading"]["Steps"] == "Many steps: First. Second."
    assert full["results"][0]["grading"]["Quality of path"] == "Formed track: Example."

    barriers = ('<div class="detailLeftCol__grade__block"><p><b>Pinch points: </b><ul>'
                '<li>Clear at one end.</li><li>Bollards spaced at 1.7m.</li></ul></p></div>'
                '<div class="detailLeftCol__grade__block"><p><b>Gates: </b>Two gates.</p></div>')
    extra = invoke(0, "details", "the-coast-track", visitor=VISITOR.replace("</html>", barriers + "</html>"))
    assert extra["results"][0]["grading"] == {
        **row["grading"], "Pinch points": "Clear at one end. Bollards spaced at 1.7m.", "Gates": "Two gates."
    }
    assert not extra["meta"]["partial"]
    for bad in (barriers.replace("Gates:", "Steps:"), barriers.replace("Two gates.", "")):
        invoke(6, "details", "the-coast-track", visitor=VISITOR.replace("</html>", bad + "</html>"))

    older = invoke(0, "details", "the-coast-track", xml=XML.replace("2026", "2024", 1))
    assert older["results"] == [dict(row, older_than_year=True, modified_utc="2024-08-03T00:04:04Z")]
    assert "365 days" in older["meta"]["notice"]


    access = ('<div><h3 class="headingIcon icon wheelchair">Disability access level - easy</h3>'
              '<p>Concrete path.</p><ul><li>Steps beyond the lookout.</li></ul></div>'
              '<div><span class="headingIcon icon wheelchair">Parking</span></div>')
    extra = invoke(0, "details", "the-coast-track", visitor=VISITOR.replace("</html>", access + "</html>"))
    assert extra["results"][0]["accessibility_notes"] == "Disability access level - easy Concrete path. Steps beyond the lookout."
    assert "accessibility_notes" not in row
    invoke(6, "details", "the-coast-track", visitor=VISITOR.replace("</html>", "Service unavailable</html>"))


def check_damaged_duplicate():
    # A bad timestamp must not let a conflicting copy pass in either order.
    record = "<url>" + XML.split("<url>")[1].split("</url>")[0] + "</url>"
    bad = record.replace("<lastmod>", "<lastmod>bad")
    for pair in (bad + record, record + bad):
        xml = XML.replace(record, pair)
        data = invoke(0, "search", "a", xml=xml)
        assert data["meta"]["total"] == 2 and "Skipped 2" in data["meta"]["notice"]
        invoke(6, "details", "the-coast-track", xml=xml)


def check_fractional_dates():
    stamps = [part.split("</lastmod>")[0] for part in XML.split("<lastmod>")[1:]]
    xml = XML.replace(stamps[0], "2026-01-01T00:00:00Z").replace(stamps[1], "2026-01-01T00:00:00.1Z")
    xml = xml.replace(stamps[2], "2026-01-01T00:00:00.1234567Z")
    assert invoke(0, "search", "a", xml=xml)["meta"]["latest_data"] == "2026-01-01T00:00:00.1234567Z"
    future = XML.replace(stamps[0], "2026-12-23T10:30:00.0000001Z")
    invoke(6, "search", "the-coast-track", xml=future)


def check_page_links():
    paged = HTML.replace("</html>", '<a href="?page=2">Next</a></html>')
    invoke(6, "details", "the-coast-track", page=paged)
    unrelated = HTML.replace("</html>", '<a href="/news?page=2">News</a></html>')
    invoke(0, "details", "the-coast-track", page=unrelated)


def check_outage():
    for message in ("Service <b>unavailable</b>", "This website is temporarily unavailable"):
        page = HTML.replace("</html>", f"<p>{message}</p></html>")
        invoke(6, "details", "the-coast-track", page=page)


def check_facility_notice():
    page = HTML.replace("Park entry fees apply", "Park entry fees apply. Toilets temporarily unavailable")
    invoke(0, "details", "the-coast-track", page=page)


def errors():
    invoke(2, "search", "missing")
    invoke(2, "details", "coast")
    invoke(2, "details", "../coast")
    invoke(2, "search", "")
    invoke(2, "search", "track", "--page", "2")
    for broken in ("", XML[:-25], XML.replace("urlset", "sitemapindex"),
                   XML.replace("2026", "2030"), XML.replace("walking-tracks", "other")):
        invoke(6, "details", "the-coast-track", xml=broken)
    for broken in ("", HTML[:-25], HTML.replace("itemDetails", "other"),
                   HTML.replace("Time suggested", "Other"),
                   HTML.replace("the-coast-track", "other"), HTML.replace("2 days", ""),
                   HTML.replace("<dt>", "<dt><dt>")):
        invoke(6, "details", "the-coast-track", page=broken)
    for broken in ("", VISITOR[:-40], VISITOR.replace("Grade 4", "Grade 2"),
                   VISITOR.replace("27km", "28km"), VISITOR.replace("2 days", "2hrs"),
                   VISITOR.replace("<h4>Steps</h4>", ""), VISITOR.replace("Steps", "Gradient"),
                   VISITOR.replace("Steps", "Hills"), VISITOR.replace("the-coast-track", "other")):
        invoke(6, "details", "the-coast-track", visitor=broken)
    for link in ('<link rel=next href="?page=2">', "<a REL = 'next' href='?page=2'>Next</a>",
                 '<a rel="alternate next" href="?page=2">Next</a>', '<link href="?page=2" rel="NeXt prev">',
                 '<a rel="next">Next</a>'):
        for field, page in (("page", HTML), ("visitor", VISITOR)):
            paged = page.replace("</html>", link + "</html>")
            error = invoke(6, "details", "the-coast-track", **{field: paged})
            assert "paging_complete" not in error["meta"]
    unrelated = '<a rel="next-door" data-rel="next">Other</a><!-- <link rel=next> -->'
    invoke(0, "details", "the-coast-track", page=HTML.replace("</html>", unrelated + "</html>"))
    invoke(4, "details", "the-coast-track", failure=[XML, HTML, cli.nzfetch.Blocked("blocked")])
    invoke(4, "search", "track", failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, "search", "track", failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, "search", "track", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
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
