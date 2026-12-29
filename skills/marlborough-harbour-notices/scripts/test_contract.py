#!/usr/bin/env python3
"""Offline harbour notice and error checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=cli.URL):
    out = io.StringIO()
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    import re
    invoke(re.sub("<li>.*?</li>", "", SAMPLE, flags=re.S), 6)
    listings = re.sub("<li>.*?</li>", "", SAMPLE, count=1, flags=re.S)
    documents = re.sub(r"(<form></form> <ul>).*?</ul>", r"\1</ul>", SAMPLE, flags=re.S)
    for page, term, kind in ((listings, "bay", "listing"), (documents, "direction", "document")):
        data = invoke(page, 0, "--search", term)
        assert data["meta"]["partial"] and data["results"][0]["kind"] == kind
        assert "unknown" in data["meta"]["warning"]
        invoke(page, 6, "--search", "absent")
    assert invoke(documents, 0)["meta"].get("latest_data") is None
    invoke(SAMPLE.replace("Bay", "B&#xfffd;y"), 6, "--search", "bay")
    invoke(listings.replace("<ul></ul>", "<ul>Unavailable</ul>"), 6)
    invoke(documents.replace("<form></form> <ul></ul>", "<form></form> <ul>Unavailable</ul>"), 6)
    invoke(SAMPLE + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>', 6)
    invoke(SAMPLE + '<a data-rel="next" rel="next-week">Calendar</a>', 0)
    invoke(SAMPLE, 0, final=cli.URL + "/")
    invoke(SAMPLE, 6, final=cli.URL + "?page=2")
    invoke(SAMPLE, 2, "--search", " ")
    invoke(SAMPLE, 2, "--search", "unknown")
    invoke("", 6)
    for term in ("99-2026", "BAY", "direction"):
        data = invoke(SAMPLE, 0, "--search", term)
        assert data["meta"]["returned"] == 1 and data["meta"]["total"] == 2
    # Separate the notice identifier from a loose substring or a posting year.
    numbered = SAMPLE.replace("Example Bay", "No.2 Long Arm").replace("99-2026", "07-2025")
    for term in ("07/2025", "Harbour Notice 7–2025", "No. 2 Long Arm", "no 2 long arm", "No.", "o.2"):
        row, = invoke(numbered, 0, "--search", term)["results"]
        assert row["notice_number"] == "07-2025" and row["title"] == "No.2 Long Arm"
    invoke(numbered.replace("07-", "47-"), 2, "--search", "7-2025")
    assert invoke(numbered.replace("07-", "07‑"), 0, "--search", "07/2025")["results"][0]["notice_number"] == "07‑2025"
    title = SAMPLE.replace("Example Bay", "Harbour Notice 09-2026").replace("Harbour Notice 99-2026.", "Bay")
    row, pdf = invoke(title, 0)["results"]
    assert row["notice_number"] == "09-2026" and pdf["notice_number"] is None
    unnumbered = title.replace("Harbour Notice 09-2026", "Local update")
    assert invoke(unnumbered, 0)["results"][0]["notice_number"] is None
    # A number can appear in the text without being a labelled identifier.
    bare = SAMPLE.replace("Harbour Notice 99-2026.", "Reference 99-2026.")
    assert invoke(bare, 0, "--search", "99-2026")["results"][0]["notice_number"] is None
    invoke(bare, 2, "--search", "9-2026")
    assert invoke(SAMPLE, 0, "--search", "Bāy")["meta"]["returned"] == 1
    for old, new, good in (("Example Bay", "", "document"), ("example.pdf", "ex&#xfffd;ample.pdf", "listing")):
        data = invoke(SAMPLE.replace(old, new), 0)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert [row["kind"] for row in data["results"]] == [good]

    listing = re.search(r"<form></form> <ul> (.*?) </ul>", SAMPLE, re.S)[1]
    extra = listing.replace("Example Bay", "South Bay").replace("example1", "second")
    for old, new in (("3:17 pm", "4:17 pm"), ("?item=", "?bad="), ("<p>", "<div>"),
                     ("second", "example1"), ("99-2026", "&#xfffd;")):
        page = SAMPLE.replace(listing, listing + extra.replace(old, new))
        data = invoke(page, 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "South Bay" in meta["skipped"][0]
        assert meta["total"] == meta["returned"] == 2 and meta["listings"] == 1
        assert data["results"][0]["title"] == "Example Bay"
        invoke(page, 6, "--search", "south")
    doc = re.search(r'<div class="mc-document-links-ffa__actual">.*?</div>', SAMPLE, re.S)[0]
    broken = doc.replace("example.pdf", "other.doc").replace("Example &amp; Direction", "North Direction")
    data = invoke(SAMPLE.replace(doc, broken + doc), 0, "--search", "direction")
    assert data["meta"]["skipped_count"] == 1 and "North Direction" in data["meta"]["skipped"][0]
    assert data["meta"]["documents"] == 1 and data["results"][0]["title"] == "Example & Direction"
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.replace(doc, broken).encode(),
                                                              "text/html", cli.URL)), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([]) == 0
    assert "North Direction" in out.getvalue() and "Entries skipped: 1" in out.getvalue()
    assert "Example Bay" in out.getvalue()
    invoke(SAMPLE.replace(listing, listing + "unexpected"), 6)
    winter = SAMPLE.replace("12-22", "07-22").replace("Dec", "Jul").replace("+13:", "+12:")
    assert invoke(winter, 0)["results"][0]["posted"].endswith("+12:00")
    archive = invoke(SAMPLE.replace("2026", "2024"), 0)
    assert archive["meta"]["latest_data"].startswith("2024") and "unknown" in archive["meta"]["warning"]
    # A bad record can be the only one of its kind. Never return it, even when
    # a good record of the other kind is available.
    for old, new in (("2026", "2028"), ("+13:", "+12:"), ("3:17 pm", "4:17 pm"),
                     ("Harbour Notices </div>", "News </div>"), ("example.pdf", "example.doc"),
                     ("<p>", "<section>"), ("?item=", "?item2=")):
        page = SAMPLE.replace(old, new)
        document_bad = old == "example.pdf"
        invoke(page, 6, "--search", "direction" if document_bad else "bay")
        data = invoke(page, 0)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert [row["kind"] for row in data["results"]] == ["listing" if document_bad else "document"]
        invoke((documents if document_bad else listings).replace(old, new), 6)
    for old, new in (("link disabled", "link enabled"), ("<span>1</span>", "<span>2</span>"),
                     ("</html>", ""), ("listing-like-item-heading", "other"), ('class="name"', 'class="other"'),
                     ("</html>", '<a rel="next">Next</a></html>')):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new), 6)
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4)["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4)["error"]["retry_after"] == "15"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
