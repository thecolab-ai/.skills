#!/usr/bin/env python3
"""Offline weekly bestseller, filtering and failure checks."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/chart.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", cli.SOURCE)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixture():
    # Extend a single factual row with invented books to test all 30 positions.
    header, rest = SAMPLE.split("<h2>")
    head, tail = rest.split("</table>")
    sections = []
    for index, category in enumerate(cli.CATEGORIES.values()):
        rows = "".join(f"<tr><td>{r}</td><td>97812345678{index}{r}</td><td>Title {r}</td>"
                       "<td>Writer</td><td>Press</td><td>$12.00</td></tr>" for r in range(2, 6))
        section = head.replace("NZ Fiction - Adults", category).replace("</tbody>", rows + "</tbody>")
        if index:
            section = section.replace("The Flying Girls", "Sample").replace("9781869718534", f"97812345678{index}1")
        sections.append("<h2>" + section + "</table>")
    return header + "".join(sections) + tail


@patch.object(cli, "today", return_value=date(2026, 12, 24))
def check_search_and_omissions(clock):
    page = fixture()
    for query in ("978-1-86971-853-4", "978 1 86971 853 4", "978–1–86971–853–4"):
        row, = invoke(0, page, "--query", query)["results"]
        assert row["isbn"] == "9781869718534"
    printed = page.replace("9781869718534", "978-1-86971-853-4")
    assert invoke(0, printed, "--query", "9781869718534")["results"][0]["rank"] == 1
    for category in ("NZ Non–Fiction", "nz non fiction", "NZ Non-Fiction - Adults"):
        rows = invoke(0, page, "--category", category)["results"]
        assert len(rows) == 5 and all(r["category"] == "nz-nonfiction" for r in rows)
    invoke(6, page.replace("<h1>", "<a rel='next'>Next</a><h1>"))
    invoke(6, page.replace("Example author", ""), "--query", "Example author")
    invoke(6, page.replace("9781869718534", ""), "--query", "978-1-86971-853-4")
    for damaged in (page.replace("<td>Press</td>", "", 1), page.replace("<td>2", "<td>?", 1),
                    page.replace("<tr><td>2", "<tr hidden><td>2", 1),
                    re.sub(r"<tr><td>2</td>.*?</tr>", "", page, count=1)):
        result = invoke(0, damaged)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["nz-fiction #2"]
        assert meta["returned"] == 29 and meta["source_total"] == 30
        assert [r["rank"] for r in result["results"][:4]] == [1, 3, 4, 5]
        invoke(6, damaged, "--category", "nz-fiction", "--query", "Title 2")


@patch.object(cli, "today", return_value=date(2026, 12, 24))
def check_fixture(clock):
    page = fixture()
    data = invoke(0, page)
    assert data["meta"]["source_total"] == len(data["results"]) == 30
    assert data["meta"]["week_ending"] == "2026-12-12" and data["meta"]["age_days"] == 12
    assert data["meta"]["warning"] and data["meta"]["currency"] == "NZD"
    row, = invoke(0, page, "--query", "9781869718534")["results"]
    assert row["title"] == "The Flying Girls" and row["rank"] == 1 and row["price_nzd"] == "37.99"
    assert len(invoke(0, page, "--category", "nz-fiction")["results"]) == 5
    assert len(invoke(0, page, "--query", "Writer")["results"]) == 24
    for args in (("--query", "missing"), ("--query", " "), ("--category", "bad")):
        invoke(2, page, *args)
    invoke(6, "")
    invoke(6, SAMPLE)
    for isbn in ("", "bad", "9781234567802"):
        changed = page.replace("9781869718534", isbn)
        result = invoke(0, changed, "--category", "international-children")
        assert "nz-fiction #1" in result["meta"]["warning"] and len(result["results"]) == 5
        row, = invoke(0, changed, "--query", "Flying Girls")["results"]
        assert row["isbn"] is None and row["rank"] == 1
    damaged = page.replace("The Flying Girls", "").replace("9781869718534", "")
    result = invoke(0, damaged)
    assert result["meta"]["skipped"] == ["nz-fiction #1"] and result["results"][0]["rank"] == 2
    for price in ("", "37", "<del>$37.99</del>", '<span style="text-decoration:line-through">$37.99</span>'):
        changed = page.replace("$37.99", price, 1)
        result = invoke(0, changed)
        assert result["meta"]["partial"] and result["results"][0]["price_nzd"] is None
        assert result["results"][1]["rank"] == 2 and result["results"][1]["price_nzd"] == "12.00"
        children = invoke(0, changed, "--category", "international-children")
        assert len(children["results"]) == 5 and "nz-fiction #1" in children["meta"]["warning"]
        assert "12 days" in children["meta"]["warning"]
    for old, new in (("NZ Fiction - Adults", "Other"), ("<td>2", "<td>3"),
                     ("</table>", ""), ("<td>Press</td>", ""),
                     ("12th", "13th"), ("<h1>", '<a rel="next">Next</a><h1>')):
        invoke(6, page.replace(old, new))
    clock.return_value = date(2026, 12, 13)
    assert "warning" not in invoke(0, page)["meta"]
    clock.return_value = date(2026, 12, 11)
    invoke(6, page)
    clock.return_value = date(2027, 1, 10)
    varied = page.replace("Title 2", "<em>Title</em> <a>2</a>").replace("Writer", "").replace("Press", "")
    old = invoke(0, varied, "--query", "Title 2")
    assert len(old["results"]) == 6 and old["meta"]["warning"] and old["meta"]["age_days"] == 29
    assert all(not row["author"] and not row["publisher"] for row in old["results"])


def check_visible_text():
    page = fixture().replace("The Flying Girls", "The Hidden Story").replace("<tr>", '<tr aria-hidden="false">', 1)
    row, = invoke(0, page, "--query", "Hidden Story")["results"]
    assert row["title"] == "The Hidden Story"
    for attr in ('aria-hidden="true"', 'class="hidden"', 'hidden'):
        invoke(6, page.replace('aria-hidden="false"', attr), "--query", "Hidden Story")


def check_duplicate_rank():
    page = fixture().replace("<td>2</td>", "<td>3</td>", 1)
    data = invoke(0, page, "--category", "nz-fiction")
    assert [row["rank"] for row in data["results"]] == [1, 4, 5]
    assert data["meta"]["skipped"] == ["nz-fiction #2", "nz-fiction #3"]


def check_scoped_miss():
    page = fixture().replace("<td>Press</td>", "", 1)
    invoke(2, page, "--category", "nz-children", "--query", "absent")
    invoke(6, page, "--category", "nz-fiction", "--query", "absent")


def check_next_link():
    invoke(6, fixture() + '<link rel="nofollow next" href="?offset=12">')


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_search_and_omissions()
    check_visible_text()
    check_duplicate_rank()
    check_scoped_miss()
    check_next_link()
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] weekly charts, ranks, dates, currency, filters and failures")
    return 0


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout, redirect_stderr
    from unittest.mock import patch
    import cli

    partial = fixture().replace("The Flying Girls", "").replace("9781869718534", "")
    blank = re.sub(r"<tr\b.*?</tr>", "", fixture(), flags=re.S)
    for empty, message in ((blank, "Expected five"), (partial, "Skipped")):
        for flags in (["--json"], []):
            out = io.StringIO()
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), None, cli.SOURCE)), redirect_stdout(out), redirect_stderr(out):
                assert cli.main(["--query", "Flying Girls", *flags]) == 6, out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert message in out.getvalue()


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
