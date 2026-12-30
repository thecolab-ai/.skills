#!/usr/bin/env python3
"""Exercise book and search responses offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(code, args, data):
    out = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[data]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    query = ["A & B"]
    assert "A+%26+B" in run(0, query, PAGE)["meta"]["source_url"]
    sample = PAGE.replace("A &amp; B", "Maori O&#39;Brien").replace(
        "<p><strong>PUBLISHER:", "<p>First edition, <em>VG</em> &amp; signed</p><p><strong>PUBLISHER:")
    args = ["“Māori–O’Brien”"]
    result = run(0, args, sample)
    assert "q=Maori+O%27Brien" in result["meta"]["source_url"] and "Searched for" in result["meta"]["note"]
    assert result["results"][0]["description"] == "First edition, VG & signed"
    assert result["results"][1]["description"] is None
    run(6, args, sample.replace("Maori O&#39;Brien", "Maori", 1))
    assert cli.search_terms("‘Māori–O’Brien’") == "Maori O'Brien"
    assert cli.search_terms("Writers’") == "Writers'"
    literal = PAGE.replace("A &amp; B", "Māori-English")
    exact = run(0, ["Māori-English", "--literal"], literal)
    assert "q=M%C4%81ori-English&page=1" in exact["meta"]["source_url"]
    run(6, ["Māori-English", "--literal"], literal.replace("Māori-English", "Maori English"))
    damaged = run(0, query, PAGE.replace("book-result-id", "missing-id", 1))
    assert damaged["meta"]["skipped"] == ["result 1 (A & B)"]
    with patch.object(cli, "fetch_text", return_value=sample), redirect_stdout(StringIO()) as out:
        assert cli.main(args) == 0
    assert "Seller description • First edition, VG & signed" in out.getvalue()
    for args in ([" "], ["a", "--page", "0"], ["a", "--store", "xyz"]):
        run(2, args, PAGE)
    second = PAGE.replace("1 to 2 of 2", "21 to 22 of 22")
    assert run(0, query + ["--page", "2"], second)["meta"]["last"] == 22
    run(6, query, second)
    run(6, query, PAGE.replace("</html>", "<a rel='next'>Next</a></html>"))
    price = '<div class="book-result-price">$30.00</div>'
    changed = PAGE.replace(price, "<del>" + price + "</del>")
    assert run(0, query, changed)["meta"]["skipped_count"] == 1
    run(6, ["different"], PAGE)
    run(6, query, PAGE.replace("Showing", "Was"))
    run(6, query, PAGE.replace("</html>", ""))
    run(6, query, PAGE.replace("book-result-price", "unrecognised"))
    run(6, query, PAGE.replace("<html>", "<html><h1>Service unavailable</h1>"))
    duplicate = PAGE.replace("x02", "x01-25").replace(">x01-25<", ">x01/25<")
    run(6, query, duplicate)
    third = PAGE[PAGE.rindex('<div class="book-result">'):PAGE.index('<div id="ftr-nav"')]
    mixed = duplicate.replace("2 of 2", "3 of 3").replace('<div id="ftr-nav"', third + '<div id="ftr-nav"')
    partial = run(0, query, mixed)
    assert partial["meta"]["skipped_count"] == 2 and [r["copy_id"] for r in partial["results"]] == ["x02"]
    for bad in (PAGE.replace("$30.00", "$30,00"), PAGE.replace("x02/", "z02/")):
        data = run(0, query, bad)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert not data["meta"]["paging_complete"] and len(data["results"]) == 1
    run(4, query, cli.nzfetch.Blocked("403"))
    run(5, query, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(4, query, limited)["error"]["retry_after"] == "30"
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=mixed), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "Partial" in out.getvalue() and "result 2 (x01/25)" in out.getvalue()


def check_empty():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    run(2, ["zzqxwv89137", "--page", "2"], empty)
    for flags in (["--json"], []):
        args = ['zzqxwv89137'] + flags
        out = StringIO()
        with (patch.object(cli, "fetch_text", side_effect=[empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No books listed" in text
    for conflict in ("Showing 1 to 20 of 80 results.", '<a href="?page=2">More</a>', "<h1>Service unavailable</h1>"):
        run(6, ["zzqxwv89137"], empty.replace('<div id="cont"', conflict + '<div id="cont"'))
    run(6, ["zzqxwv89137"], empty.replace("Start Over", "Maintenance"))
    run(6, ["zzqxwv89137"], empty.replace("<p>", "<!--<p>").replace("</p>", "</p>-->"))
    run(6, ["zzqxwv89137"], empty.replace("</p>", "</p><a rel='next'>more</a>"))


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_bytes()
    path = cli.SEARCH
    args = ["zzqxwv89137"]
    good = path + "?q=zzqxwv89137"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", good)):
        assert cli.lookup(args)["meta"]["returned"] == 0
    for bad in (path + "?page=1", good + "&page=2",
                good.replace("zzqxwv89137", "other"), good.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", bad)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["copy IDs", "search cards", "page range", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
