#!/usr/bin/env python3
"""Exercise road notice boundaries and schedule conflicts offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "notices.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    parts = PAGE.split(cli.PANEL)
    blank = cli.PANEL.join(parts[:1] + parts[3:])
    run(page=blank.replace(cli.PANEL, "<p>Unable to load notices</p>" + cli.PANEL, 1), expected=6)
    uncertain = run(page=blank, expected=6)["meta"]
    assert uncertain["schedule"] == run()["meta"]["schedule"]
    assert not uncertain["paging_complete"] and "total" not in uncertain
    assert "schedule" not in run(page=blank.replace("<em>", ""), expected=6)["meta"]
    m = run()["meta"]
    assert m["total"] == m["returned"] == 2 and not m["partial"] and m["paging_complete"]
    assert m["source_updated"] is None and "stale" in m["notice"]
    assert m["schedule"]["caption"] == "10 February" and "1 February" in m["schedule"]["file_title"]
    assert m["schedule"]["url"].endswith("/example.pdf")
    road, = run("--search", "test BAY")["results"]
    assert road["paragraphs"] == ["Works in Test Bay until 1 January 2020.", "Except 10am – 11am."]
    event, = run("--search", "Tapu")["results"]
    assert event["title"] == "Example concert" and len(event["paragraphs"]) == 1
    for args in (("--search", " "), ("--search", "unlisted"), ("--page", "2")):
        run(*args, expected=2)
    for old, new in (("</html>", ""), ("</h3>", ""),
                     ("Weekly planned works", "old"), ("<em>", ""), ("/files/", "//example.net/"),
                     ("</html>", '<a rel="next">Next</a></html>'), (cli.CONTENT, "")):
        assert old in PAGE
        run(page=PAGE.replace(old, new, 1), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE, "<link rel = 'next' href='?page=2'>" + PAGE):
        run(page=bad, expected=6)
    for bad in ("", "<img>", "<p>", "<s>Cancelled time</s></p>"):
        broken = PAGE.replace("</p>", bad, 1)
        m = run(page=broken)["meta"]
        assert m["partial"] and m["skipped"] == ["Example Road opening"] and m["returned"] == 1
        missed = run("--search", "Road", page=broken, expected=6)["meta"]
        assert missed["skipped_count"] == 1 and missed["skipped"] == m["skipped"]
    for broken in (PAGE.replace("Example concert", "Example Road opening"), PAGE.replace("Tāpū", "T�pū"),
                   PAGE.replace("Example concert", "<del>Example concert</del>")):
        m = run(page=broken)["meta"]
        assert m["returned"] == 1 and m["skipped_count"] == 1 and m["skipped"][0].startswith("Example")
    run(final=cli.SOURCE + "/elsewhere", expected=6)
    roads = PAGE.replace("Test Bay", "State Highway 25, Tāpū–Test Rd").replace(
        "Minor delays", "SH25<br />Minor delays on Lake Drive")
    for term in ("SH 25", "sh25", "State Highway 25"):
        assert run("--search", term, page=roads)["meta"]["returned"] == 2
    for term in ("SH2", "SH25A"):
        run("--search", term, page=roads, expected=2)
    assert run("--search", "Tapu-Test Road", page=roads)["results"][0]["title"] == "Example Road opening"
    assert run("--search", "Example Rd.")["meta"]["returned"] == 1
    row, = run("--search", "Lake Dr.", page=roads)["results"]
    assert row["paragraphs"][0].startswith("SH25 Minor delays")
    assert run("--search", "SH", page=roads)["meta"]["returned"] == 1
    pdf = "https://www.tcdc.govt.nz/files/assets/public/v/1/route-times.pdf"
    related = PAGE.replace("<!--normalTemplateEnd-->", f'<a href="{pdf}">Travel times around our district</a>'
                           '<!--normalTemplateEnd-->')
    assert run(page=related)["meta"]["travel_times_url"] == pdf
    assert "travel_times_url" not in run(page=related.replace("www.tcdc.govt.nz", "other.invalid"))["meta"]
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    run(failure=cli.nzfetch.UnexpectedReply("HTTP 404"), expected=6)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
