#!/usr/bin/env python3
"""Offline calendar coverage, freshness, CLI and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill
from smoke_test import NOW, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--month", "2027-01", "--title", "company 12", "--venue", "hall")
    assert data["meta"]["paging_complete"] and data["meta"]["listed"] == 13
    assert data["meta"]["matched"] == 1 and data["results"][0]["title"] == "Sample & Company 12"
    assert data["meta"]["timezone"] == "Australia/Sydney"
    for args in (["--month", "2027-13"], ["--title", " "], ["--venue", "nowhere"],
                 ["--title", "missing"], ["--month", "2026-01"]):
        invoke(*args, expected=2)
    # Trimmed from the live answer to a filter with no shows. It has no grid or "All shows" heading.
    blank = ("<html><title>Civic Theatre Newcastle</title><h2>Showing</h2>"
             '<div class="event-listing__empty py-10">No shows match your filters.</div></html>')
    empty = invoke(page=blank)
    assert empty["results"] == [] and empty["meta"]["listed"] == 0
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Future schedule unknown")
    for page in (re.sub(r"<article\b.*?</article>", "", PAGE, flags=re.S),
                 blank.replace("<div", "<!--<div").replace("</div>", "</div>-->"),
                 blank.replace("<div", "<div hidden><div").replace("</div>", "</div></div>"),
                 blank.replace("No shows match your filters.", "Shows unavailable"),
                 blank.replace("No shows match your filters.", "No shows on this page yet, see the full list"),
                 blank.replace("</html>", "<p>Unable to load shows</p></html>"),
                 blank.replace("</div>", ""),
                 blank.replace("</html>", "<a href='?page=10' rel='next'>More</a></html>"),
                 PAGE.replace("</html>", "<a class='next' href='/whats-on/more'>More</a></html>")):
        invoke(page=page, expected=6)
    past = invoke(page=PAGE.replace("2027", "2024", 1))
    assert "past shows" in past["meta"]["notice"] and len(past["results"]) == 13
    for old, new in (("19–20", "20–19"), ("January", "Other"), ("<h3>", "<h4>"),
                     ("show-card__category", "changed"), ("example-12", "example-11"),
                     ('class="show-card ', 'class="other '), ("</html>", ""), ("</article>", ""),
                     ("</html>", '<a href="?page=10"></a></html>')):
        invoke(page=PAGE.replace(old, new), expected=6)
    invoke(page="", expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    raise SystemExit(main())
