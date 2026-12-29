#!/usr/bin/env python3
"""Offline checks for Marlborough recycling."""
from contextlib import redirect_stdout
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
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch, redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    if fetch.called:
        assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    for title, query in (("Car batteries", "car battery"), ("Milk, juice and yoghurt cartons", "milk cartons"),
                         ("Lithium Ion or Polymer Batteries", "“līthium–ion battery”"),
                         ("Plastic bags", "bags plastic"), ("Pizza box", "pizza boxes"),
                         ("Plastics – number 5", "plastic #5"), ("Plastics – number 5", "No. 5 plastic")):
        directory = SAMPLE.replace("Sample", title, 1)
        row, = invoke(directory, 0, "lookup", query)["results"]
        assert row["item"] == title and row["paragraphs"] == ["Sample details."]
    for query in ("car battery", "plastic #7", "milk bottle"):
        assert invoke(SAMPLE.replace("Sample", "Plastics – number 5", 1), 0, "lookup", query)["results"] == []
    # A paragraph mention may be an exclusion. Preserve the heading and full entry.
    text = SAMPLE.replace("Sample details.", "Excludes heat-proof glass (Pyrex).")
    assert invoke(text, 0, "lookup", "pyrex")["results"] == []
    assert invoke(text, 0, "lookup", "rex", "--include-text")["results"] == []
    for term in ("pyrex", "heat–proof glass"):
        row, = invoke(text, 0, "lookup", term, "--include-text")["results"]
        assert row["item"] == "Sample" and row["match"] == "paragraph"
        assert row["paragraphs"] == ["Excludes heat-proof glass (Pyrex)."]
    assert invoke(text, 0, "lookup", "lid", "--include-text")["results"][0]["match"] == "heading"
    damaged = text.replace("First line.", "\ufffd")
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged.encode(), "text/html", cli.URL)), \
            redirect_stdout(out):
        assert cli.main(["lookup", "pyrex", "--include-text"]) == 0
    assert "Mention in entry text only" in out.getvalue() and "Excludes heat-proof glass" in out.getvalue()
    assert "skipped 1" in out.getvalue() and "Example & lids" in out.getvalue()
    for href in ("https://", "https://bad host/path", "https://example.org:bad/path"):
        data = invoke(SAMPLE.replace("/more", href), 0, "items")
        assert data["meta"]["skipped_count"] == 1 and data["results"][0]["item"] == "Sample"
        invoke(SAMPLE.replace("/more", href), 6, "lookup", "lids")
    invoke(SAMPLE.replace("</article>", '<span class="mc-accordion__heading-text">Extra</span></article>'),
           6, "lookup", "lids")
    for broken in (SAMPLE.replace("details", "\ufffd"), SAMPLE.replace("details", "&#xfffd;"),
                   SAMPLE.replace("sample-2", "example-1"), SAMPLE.replace("details.", '<a href="http://[">bad</a>'),
                   SAMPLE.replace("Sample details.</p></div></section>", "Sample details.</p></div>")):
        data = invoke(broken, 0, "lookup", "lids")
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0].startswith("Sample:")
        assert data["meta"]["parsed"] == 1 and data["results"][0]["item"] == "Example & lids"
        invoke(broken, 6, "lookup", "sample")
    invoke(SAMPLE + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>', 6, "lookup", "absent")
    invoke(SAMPLE + '<a data-rel="next" rel="next-week">Calendar</a>', 0, "lookup", "absent")
    invoke(SAMPLE, 0, "lookup", "absent", final=cli.URL + "/")
    invoke(SAMPLE, 6, "lookup", "absent", final=cli.URL + "?page=2")
    names = invoke(SAMPLE, 0, "items")
    assert names["meta"]["parsed"] == 2 and not names["meta"]["partial"]
    assert names["meta"]["data_date"] is None
    assert names["results"][0]["source_url"] == cli.URL + "#example-1"
    assert invoke(SAMPLE, 0, "lookup", "LIDS")["meta"]["returned"] == 1
    miss = invoke(SAMPLE, 0, "lookup", "absent")
    assert miss["results"] == [] and "error" not in miss and miss["meta"]["returned"] == 0
    assert miss["meta"]["parsed"] == 2 and not miss["meta"]["partial"]
    for page in (SAMPLE + SAMPLE, SAMPLE.replace("lids", "\ufffd"),
                 SAMPLE.replace("sample-2", "example-1"), SAMPLE.replace("</section>", "", 1)):
        invoke(page, 6, "lookup", "absent")
    partial = invoke(SAMPLE.replace("<p>Sample details.</p>", ""), 0, "items")
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0].startswith("Sample") and len(partial["results"]) == 1
    assert invoke(SAMPLE.replace("heading-text", "title", 1), 0, "items")["meta"]["partial"]
    invoke(None, 2, "lookup", " ")
    invoke(None, 2, "items", "--unknown")
    for page in ("blocked", SAMPLE[:-15], SAMPLE.replace('heading-text', 'title'),
                 SAMPLE.replace("</article>", '<a rel="next">Next</a></article>')):
        invoke(page, 6, "items")
    invoke(cli.nzfetch.Blocked("403"), 4, "items")
    invoke(cli.nzfetch.FetchError("HTTP 405"), 4, "items")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "items")
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"), 4, "items")
    assert limited["error"]["retry_after"] == "60"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    from contextlib import redirect_stderr
    invoke("<!--" + SAMPLE + "-->", 6, "lookup", "absent")
    damaged = SAMPLE.replace("<p>Sample details.</p>", "")
    for flags in (["--json"], []):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged.encode(), "text/html", cli.URL)),
              redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
            assert cli.main(['lookup', 'absent'] + flags) == 6, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["error"]["code"] == 6
        else:
            assert err.getvalue()


if __name__ == "__main__":
    check_empty()
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
