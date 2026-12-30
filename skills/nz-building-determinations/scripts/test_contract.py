#!/usr/bin/env python3
"""Exercise the CLI against trimmed MBIE register markup."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SEARCH = ["search", "--keyword", "2026/051"]


def check(args, body, expected=0, final=None):
    def fetch(url, **kwargs):
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", final or url

    stream = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fetch), redirect_stdout(stream):
        code = cli.main([*args, "--json"])
    out = json.loads(stream.getvalue())
    assert code == expected, out
    assert out["meta"]["source_url"].startswith(cli.SOURCE)
    assert out["meta"]["publisher"] == cli.OWNER and out["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert out["results"] == [] and out["error"]["code"] == expected
        return out["error"]
    assert out["meta"]["returned"] == len(out["results"])
    return out


def check_fixtures():
    page = (FIXTURES / "decision.html").read_text(encoding="utf-8")
    older = (FIXTURES / "older.html").read_text(encoding="utf-8")
    blank = page.split("<!-- START")[0].replace('value="2026/051"', 'value=""') + "</html>"
    empty = (FIXTURES / "no-results.html").read_text(encoding="utf-8")
    miss = ["search", "--keyword", "zzqxxqzz947513"]
    data = check(miss, empty)
    assert data["results"] == [] and data["meta"]["reported_total"] == 0
    assert data["meta"]["complete"] and data["meta"]["next_page"] is None
    phrase = "under maintenance zzqxxqzz947513"
    echoed = empty.replace(miss[-1], phrase)
    assert check(["search", "--keyword", phrase], echoed)["results"] == []
    check(["search", "--keyword", phrase], echoed.replace("</html>", "Site under maintenance</html>"), 6)
    check([*miss, "--page", "2"], empty, 2)
    check(SEARCH, empty, 6)
    check(miss, empty, 6, final=cli.SOURCE)
    check(miss, empty.replace('value="pool-safety"', 'value="pool-safety" selected'), 6)
    check(miss, empty.replace('value="zzqxxqzz947513"', 'data-value="zzqxxqzz947513"'), 6)
    check(miss, empty.replace('value="zzqxxqzz947513"', 'value="zzqxxqzz947513" value="other"'), 6)
    for extra in ('<a rel = "next">Next</a>', '<link rel="alternate next">',
                  '<div class="search-matches">1 Determination matches your query</div>',
                  'Service unavailable', 'Site under maintenance', '502 Bad Gateway',
                  '<div class="determination-listing-item"></div>'):
        check(miss, empty.replace("</html>", extra + "</html>"), 6)
    check(miss, empty.replace("Sorry, there are no determinations.", ""), 6)
    check(miss, empty.replace('id="results"', 'id="archive"'), 6)
    check(miss, empty.replace("zzqxxqzz947513", ""), 6)
    # A count manufactured from a positive page is insufficient.
    check(["search"], blank.replace("1 Determination matches", "0 Determinations match"), 6)
    check(SEARCH, page.split("<!-- START")[0].replace("1 Determination matches", "0 Determinations match") + "</html>", 6)
    check(SEARCH, page, final=cli.SOURCE + "/?topic=&action_doSearch=Search&keyword=2026/051")
    check(SEARCH, page, final=cli.SOURCE + "?keyword=2026%2F051")
    for target in ("", "?topic=&action_doSearch=Search", "?keyword=2026/052&topic=&action_doSearch=Search",
                   "/archive?keyword=2026/051&topic=&action_doSearch=Search"):
        check(SEARCH, page, 6, final=cli.SOURCE + target)
    check(["search"], blank, 6)
    result = check(SEARCH, page)
    row = result["results"][0]
    assert row["number"] == "2026/051" and row["issued"] == "2026-12-08"
    assert row["details"]["Council"] == "Auckland Council"
    assert row["details"]["Primary topic"] == ["Change of use"]
    assert row["pdf_url"].endswith("/2026-051.pdf") and result["meta"]["complete"]
    assert row["pdf_size"] == "199 KB"
    pair = page.replace("1 Determination matches", "2 Determinations match").replace("</html>", older + "</html>")
    partial = check(SEARCH, pair.replace("Date issued:", "Changed:", 1))
    assert [r["number"] for r in partial["results"]] == ["2002/10"]
    meta = partial["meta"]
    assert meta["skipped_count"] == 1 and meta["skipped"][0]["number"] == "2026/051"
    assert meta["skipped"][0]["position"] == 1 and meta["partial"] and not meta["complete"]
    assert meta["paging_complete"] and "2026/051" in str(meta["warnings"])
    duplicate = check(SEARCH, pair.replace("2002/10", "2026/051"))
    assert duplicate["meta"]["skipped_count"] == 1 and len(duplicate["results"]) == 1
    short = empty.replace("zzqxxqzz947513", "2026/51")
    with patch.object(cli, "get", side_effect=[short, page]) as get:
        padded = cli.run(["search", "--keyword", "2026/51"])
        assert get.call_count == 2 and padded["results"][0]["number"] == "2026/051"
        assert "2026%2F51" in padded["meta"]["original_search_url"]
        assert "2026%2F051" in padded["meta"]["source_url"]
    with patch.object(cli, "get", side_effect=[short, short]):
        assert cli.run(["search", "--keyword", "2026/51"])["error"]["code"] == 6
    check(["search", "--keyword", " ’ "], page, 2)
    old = cli.record(older)
    assert old["number"] == "2002/10" and old["summary"] is None
    assert old["issued"] == "2002-10-30"
    choices = check(["filters"], page)["results"]
    damaged = page.replace('<option value="pool-safety">', '<option value="">Broken topic</option><option value="pool-safety">')
    options = check(["filters"], damaged)
    assert options["results"] == choices and options["meta"]["skipped_count"] == 1
    assert options["meta"]["skipped"][0]["label"] == "Broken topic" and not options["meta"]["complete"]
    check(["filters"], page.replace("Pool safety", ""), 6)
    assert cli.parameters(cli.arguments(["search", "--clause", "A1"]), choices)["bcc[]"] == "a1-classified-uses"
    for label in ("Clause Ā–1", "“A1”", "A–1 – Classified Uses"):
        assert cli.parameters(cli.arguments(["search", "--clause", label]), choices)["bcc[]"] == "a1-classified-uses"
    assert cli.parameters(cli.arguments(["search", "--topic", "Pool safety"]), choices)["topic"] == "pool-safety"
    last = page.replace("1 Determination matches", "11 Determinations match").replace(
        "</html>", '<nav class="nav-pagination"><strong>2</strong></nav></html>')
    meta = check([*SEARCH, "--page", "2"], last)["meta"]
    assert meta["paging_complete"] and not meta["complete"] and meta["reported_total"] == 11
    link = f'<a href="{cli.PATH}?keyword=2026%2F051&amp;start=2" class="next">Next</a>'
    middle = last.replace("</nav>", link + "</nav>")
    # One verified record per page keeps this fixture short.
    with patch.object(cli, "SIZE", 1):
        assert check([*SEARCH, "--page", "2"], middle)["meta"]["next_page"] == 3
        for bad in (middle.replace("start=2", "start=1"), middle.replace("keyword=2026%2F051&amp;", "")):
            check([*SEARCH, "--page", "2"], bad, 6)
        filtered = middle.replace('value="a1-classified-uses"', 'value="a1-classified-uses" selected').replace(
            "start=2", "bcc%5B0%5D=a1-classified-uses&amp;start=2")
        check([*SEARCH, "--clause", "A1", "--page", "2"], filtered)
    check([*SEARCH, "--page", "2"], last, 6, final=cli.SOURCE + "?keyword=2026%2F051&topic=&action_doSearch=Search")
    check([*SEARCH, "--page", "2"], last, final=cli.SOURCE + "?start=10&keyword=2026%2F051")
    check([*SEARCH, "--page", "2"], last.split("<!-- START")[0] + "</html>", 6)
    check(SEARCH, last, 6)
    check(SEARCH, page.replace("1 Determination matches", "2 Determinations match"), 6)
    check(SEARCH, page.replace("Date issued:", "Changed:"), 6)
    # Historical records such as 2005/96 omit the entire Council pair.
    council = "<dt>Council:</dt>\n<dd>Auckland Council</dd>"
    absent = page.replace(council, "")
    details = check(SEARCH, absent)["results"][0]["details"]
    assert details.get("Council") is None and details["Primary topic"] == ["Change of use"]
    renamed = check(SEARCH, page.replace("Council:", "New:"))["results"][0]["details"]
    assert "Council" not in renamed and renamed["New"] == "Auckland Council"
    check(SEARCH, page.replace("Council:", "Primary topic:"), 6)
    for tag in ("<dt>Council:</dt>", "<dd>Auckland Council</dd>", "<dt>", "</dt>", "<dd>", "</dd>"):
        check(SEARCH, page.replace(tag, "", 1), 6)
    for label in ('class="title"', '.pdf">'):
        check(SEARCH, absent.replace(label, "", 1), 6)
    check(SEARCH, page.replace("December 2026", "December 2999"), 6)
    check(SEARCH, page.replace("</html>", ""), 6)
    check(SEARCH, "<html>Sorry, there are no determinations.</html>", 6)
    check(SEARCH, "<html></html>", 6)
    check(["search", "--topic", "missing"], page, 2)
    check(["search", "--clause", "Z10"], page, 2)
    check(["search", "--page", "0"], page, 2)
    check(["search", "--unknown"], page, 2)
    check(SEARCH, cli.nzfetch.Blocked("blocked"), 4)
    check(SEARCH, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(SEARCH, limited, 4)["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("determinations, filters, pagination and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
