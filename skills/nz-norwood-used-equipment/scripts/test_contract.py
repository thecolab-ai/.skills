#!/usr/bin/env python3
"""Exercise the catalogue against trimmed markup with illustrative records."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")


def run(code, *opts, page=PAGE, error=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*opts, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    p = run(0)
    a, b = p["results"]
    assert a["title"] == "Test & example" and a["location"] == "Auckland"
    assert a["price_display"] == "$11,900" and a["gst"] == "excl GST"
    assert b["location"] is None and b["gst"] == "incl GST" and b["listing_url"].endswith("/example-b/")
    assert p["meta"]["total"] == 2 and p["meta"]["paging_complete"]
    selected = PAGE.replace('value="10"', 'value="10" checked="checked"')
    selected = selected.replace('value="" selected="selected"', 'value=""').replace(
        'value="5"', 'value="5" selected="selected"')
    args = ("--brand", "kubota", "--location", "auckland")
    result = run(0, *args, page=selected)
    assert result["results"] == [a] and result["meta"]["skipped_count"] == 1
    assert result["meta"]["source_url"] == cli.URL + "?Location=5&Brands%5B10%5D=10"
    empty = selected[:selected.index("<li")] + selected[selected.index("</ul>"):]
    empty = empty.replace("2 results found", "No results found")
    data = run(0, *args, page=empty)
    link = '<a class="next" href="/more">2</a></html>'
    for bad in (empty.replace("No results found", "<b hidden>x</b> No results found").replace("<b hidden>x</b>", "<!--")
                .replace("results found", "results found -->"),
                empty.replace('<div id="results-meta">', '<div id="results-meta" hidden>'),
                empty.replace("</ul>", "<p>Search unavailable</p></ul>"), empty.replace("</html>", link)):
        run(6, *args, page=bad)
    run(6, page=PAGE.replace("</html>", link))
    # A filter menu cut short cannot show that a brand is unknown.
    run(6, "--brand", "bogus", page=PAGE.split("</ul>")[0])
    assert data["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=data):
        assert_empty_text(cli.main, [], "Availability is unknown")
    run(6, *args)
    for args in (("--page", "0"), ("--brand", "  "), ("--brand", "bogus"), ("--location", "Nowhere")):
        run(2, *args)
    for old, new in (("$11,900", "$11,90"), ("excl GST", ""), ("Location:", "Area:"),
                     ("Test", "&#xFFFD;"), ("Test", "�"), ("/used-equipment/", "https://invalid/")):
        result = run(0, page=PAGE.replace(old, new, 1))
        assert result["results"] == [b] and result["meta"]["partial"]
        assert result["meta"]["skipped"][0]["position"] == 1
    first = PAGE[PAGE.index("<li"):PAGE.index("</li>") + 5]
    repeated = PAGE.replace("2 results", "3 results").replace("</ul>", first + "</ul>")
    duplicate = run(0, page=repeated)
    assert duplicate["results"] == [b] and duplicate["meta"]["partial"]
    assert duplicate["meta"]["skipped_count"] == 2
    assert [r["position"] for r in duplicate["meta"]["skipped"]] == [1, 3]
    assert all(r["listing_url"] == a["listing_url"] for r in duplicate["meta"]["skipped"])
    for damaged in ("", PAGE[:-12], PAGE.replace("2 results", "3 results"), PAGE.replace("GST", ""),
                    PAGE.replace("example-b", "example-a"), PAGE.replace("results-meta", "new")):
        run(6, page=damaged)
    page2 = PAGE.replace("2 results", "20 results").replace(
        'id="pagination">', 'id="pagination"> <span class="page-num plain">2</span>')
    run(6, page=page2)
    last = run(0, "--page", "2", page=page2)["meta"]
    assert last["paging_complete"] and last["source_url"].endswith("?start=18")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
