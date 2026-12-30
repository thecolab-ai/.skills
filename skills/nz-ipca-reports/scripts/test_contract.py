#!/usr/bin/env python3
"""Verify page scope, title matches, source labels and failure behavior offline."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/listing.html").read_text(encoding="utf-8")
ARGS = ["2026", "--page", "3"]


def check(*args, doc=PAGE, code=0):
    stream = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[doc]), redirect_stdout(stream):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    blank = PAGE[:PAGE.index('<div class="MoSTDocumentListRow')] + PAGE[PAGE.index('</div>\n<div class="MoSTFormLayout'):]
    check(*ARGS, doc=blank, code=6)
    single = re.sub(r"<p><span>.*?</p>", '<p><span class="MoSTPage">1</span></p>', blank)
    check("2026", doc=single.replace("</html>", "<a rel='next'></a></html>"), code=6)
    check("2026", doc=single, code=6)
    past_end = (SKILL / "tests/fixtures/past-end.html").read_text()
    first = cli.BASE + cli.path(2026)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", first)):
        assert cli.run(ARGS)["error"]["code"] == 6
    check("2026", "--page", "100", doc=past_end, code=6)
    out = check(*ARGS)
    m = out["meta"]
    assert m["returned"] == m["page_count"] == 3 and m["partial"] and m["total"] is None
    assert not m["paging_complete"] and m["next_page"] is None and m["source_url"].endswith("?PAGE=2")
    assert m["latest_data"] == "2026-03-12" and out["results"][-1]["published"] == "2026-02-03"
    row, = check(*ARGS, "--title", "CUSTODY")["results"]
    assert row["published"] == "2026-02-26" and "/download/171844/" in row["document_url"]
    assert row["url"].endswith("custody-unit.aspx") and row["document_label"] == "Public Report"
    summary = PAGE.replace(">Public Report<", ">Public Summary Report<", 1)
    assert check(*ARGS, doc=summary)["results"][0]["document_label"] == "Public Summary Report"


def older_labels():
    final, titled = (SKILL / "tests/fixtures/older-links.html").read_text(encoding="utf-8").splitlines()
    for link, label in ((final, "Final Report"), (titled, "Use of force to arrest man in Auckland unjustified")):
        doc = re.sub(r'<a href="/download/.*?</a>', link, PAGE, count=1)
        if link == titled:
            doc = doc.replace("Officers use force to apprehend a man at Tiniroto", label)
        repeated = doc.replace(link, link + link.replace(label, "(PDF 338 KB)"))
        row = check(*ARGS, doc=repeated)["results"][0]
        assert row["document_label"] == label and row["document_url"].removeprefix(cli.BASE) in link


def partial_and_media():
    path = "/Site/publications-and-media/2026-media-releases/statement.aspx"
    link = f'<a href="{path}" title="">Media Statement&nbsp;</a>'
    doc = PAGE.replace("Public Report</a>", "Public Report</a>" + link, 1)
    row = check(*ARGS, "--title", "“Tīniroto”", doc=doc)["results"][0]
    assert row["media_statement_url"] == cli.BASE + path
    for bad in ("//other.example/statement.aspx", path.replace("media-releases", "reports-on-investigations")):
        assert check(*ARGS, doc=doc.replace(path, bad))["results"][0]["media_statement_url"] is None
    for old, new in (("MoSTDocumentListHeading", "Header"), ("2026</p>", "2025</p>"),
                     ("12&nbsp;March", "32&nbsp;March"), ("/download/", "//elsewhere/"),
                     ("Tiniroto", "Tiniro\ufffdto"), ("Public Report", "Media Release")):
        result = check(*ARGS, doc=PAGE.replace(old, new, 1))
        meta = result["meta"]
        assert meta["returned"] == 2 and meta["page_count"] == 3 and meta["skipped_count"] == 1
        assert "entry 1: Officers use force" in meta["skipped"][0] and meta["latest_data"] == "2026-02-26"
    broken = doc.replace("/download/171844/", "//other/")
    err = check(*ARGS, "--title", "custody", doc=broken, code=6)
    assert "custody" in err["meta"]["skipped"][0]
    stream = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=broken), redirect_stdout(stream):
        assert cli.main(ARGS) == 0
    assert "Skipped 1" in stream.getvalue() and cli.BASE + path in stream.getvalue()
    meta = check(*ARGS, doc=PAGE.replace("12&nbsp;March", "12&nbsp;February"))["meta"]
    assert meta["latest_data"] == "2026-02-26" and "out of order" in meta["note"]


def duplicate_links():
    for pattern in (r'(/Site/[^"]+\.aspx)', r'(/download/[^"]+\.pdf)'):
        first, second, _ = re.findall(pattern, PAGE)
        doc = PAGE.replace(second, first)
        result = check(*ARGS, doc=doc)
        assert [row["published"] for row in result["results"]] == ["2026-02-03"]
        assert result["meta"]["skipped_count"] == 2
        check(*ARGS, "--title", "Tiniroto", doc=doc, code=6)


def hostile():
    for args in (["2020"], ["2999"], ["2026", "--page", "0"], [*ARGS, "--title", ""],
                 [*ARGS, "--title", "unmatched"]):
        check(*args, code=2)
    check("2026", "--page", "2", code=6)
    check("2025", "--page", "3", code=6)
    for doc in ("", PAGE[:-10], PAGE.replace("MoSTDocumentListHeading", "Header"),
                PAGE.replace('<div class="MoSTDocumentList">', '<!--<div class="MoSTDocumentList">')
                    .replace('<div class="MoSTFormLayout', '--><div class="MoSTFormLayout'),
                PAGE.replace("MoSTPage", "Other"), PAGE.replace("?PAGE=1", "?PAGE=0"),
                PAGE.replace("2026</p>", "2025</p>"),
                PAGE.replace("/download/", "//elsewhere/"), PAGE.replace("Public Report", "Media Release"),
                PAGE.replace("/Site/", "/other/")):
        check(*ARGS, doc=doc, code=6)
    check(*ARGS, doc=cli.nzfetch.Blocked("403"), code=4)
    check(*ARGS, doc=cli.nzfetch.FetchError("timeout"), code=5)
    limited = check(*ARGS, doc=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    fixtures()
    older_labels()
    partial_and_media()
    duplicate_links()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
