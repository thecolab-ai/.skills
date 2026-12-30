#!/usr/bin/env python3
"""Offline CLI and hostile layout checks for NSW fishing tables."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, TODAY, TRIMMED, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=None):
    final = final or cli.BASE + args[0] + "water-bag-and-size-limits"
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    out = io.StringIO()
    with patch.object(cli, "TABLES", TRIMMED), patch.object(cli, "local_date", return_value=TODAY), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    page = (SAMPLES / "salt.html").read_text()
    url = cli.BASE + "saltwater-bag-and-size-limits"
    invoke(page, 6, "salt", "tuna", final=cli.BASE)
    result = invoke(page, 0, "salt", "albaCORE", final=url + "/")
    assert result["meta"]["total_groups"] == 3 and result["meta"]["returned"] == 1
    assert len(result["results"][0]["rows"]) == 5 and result["meta"]["paging_complete"]
    assert "charter boat" in invoke(page, 0, "salt", "anchovy")["results"][0]["table"]
    fresh = (SAMPLES / "fresh.html").read_text()
    assert len(invoke(fresh, 0, "fresh", "silver perch")["meta"]["listed_dams"]) == 2
    assert "listed_dams" not in invoke(fresh, 0, "fresh", "cod")["meta"]
    for args in (("other", "tuna"), ("salt", "  "), ("salt", "unknown"), ("salt", "tuna", "--page", "2")):
        invoke(page, 2, *args)
    old = invoke(page.replace("January 2026", "October 2025"), 0, "salt", "tuna")
    assert "12 months old" in old["meta"]["notice"]
    for bad in ("", page[:-10], page.replace("Bag limit</th>", "Daily</th>"),
                page.replace("January 2026", "January 2027"),
                page.replace('rowspan="4"', 'rowspan="3"'), page.replace('rowspan="5"', 'rowspan="6"'),
                page.replace("+ All lobsters", ""), page.replace("<table>", "<table hidden>", 1),
                page.replace("Fish shrinkage:", "<del>Fish shrinkage:</del>"),
                page.replace("<tr>", "<section><tr>", 1).replace("</tr>", "</tr></section>", 1),
                page.replace("</html>", '<a REL = next href="?page=2">More</a></html>'),
                page + '<a rel="next">Next</a>'):
        invoke(bad, 6, "salt", "tuna")
    invoke(fresh.replace("*Note: Catfish", "Other"), 6, "fresh", "cod")
    invoke(cli.nzfetch.Blocked("blocked"), 4, "salt", "tuna")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "salt", "tuna")
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4, "salt", "tuna")
    assert limited["error"]["retry_after"] == "30"


def check_visible_rows():
    page = (SAMPLES / "fresh.html").read_text()
    row, = [line for line in page.splitlines() if "Murray Cod" in line]
    archive = row.replace("55 cm to 75 cm", "archived length")
    result = invoke(page.replace(row, f"<!-- {archive} -->{row}"), 0, "fresh", "cod")
    assert result["meta"]["returned"] == 1
    assert result["results"][0]["rows"][0]["Legal length"] == "55 cm to 75 cm"
    invoke(page.replace("<p>*Note: Catfish", "<!-- <p>*Note: Catfish").replace(
        "flowing streams.</p>", "flowing streams.</p> -->"), 6, "fresh", "cod")


def check_span_attributes():
    page = (SAMPLES / "fresh.html").read_text()
    normal = invoke(page, 0, "fresh", "perch")["results"]
    for changed in (page.replace('rowspan="2"', 'rowspan=" 2 "'),
                    page.replace('rowspan="2"', 'rowspan="000002"'),
                    page.replace('rowspan="2"', 'rowspan="&#50;"'),
                    page.replace("<td><p>Murray Cod", '<td data-rowspan="2"><p>Murray Cod')):
        assert invoke(changed, 0, "fresh", "perch")["results"] == normal


def check_paging():
    page = (SAMPLES / "salt.html").read_text()
    invoke(page.replace("</html>", '<a href="?page=2" rel="nofollow next">Next</a></html>'), 6, "salt", "tuna")


def check_hidden_limit():
    page = (SAMPLES / "fresh.html").read_text()
    invoke(page.replace("55 cm to 75 cm", '<span aria-hidden = "true">55 cm to 75 cm</span>'), 6, "fresh", "cod")


def check_names():
    salt = (SAMPLES / "salt.html").read_text()
    tuna = invoke(salt, 0, "salt", "yēllowfin–tuna")["results"]
    assert tuna == invoke(salt, 0, "salt", "Tuna (Yellowfin)")["results"]
    assert len(tuna[0]["rows"]) == 5
    assert invoke(salt, 0, "salt", "southern bluefin tuna")["results"] == tuna
    invoke(salt, 2, "salt", "yellowfin bluefin")
    fresh = (SAMPLES / "fresh.html").read_text().replace("Murray Cod", "Crayfish, Murray")
    assert invoke(fresh, 0, "fresh", "Mūrray crayfish")["results"][0]["rows"][0]["Species"] == "Crayfish, Murray"
    crab = salt.replace("Abalone", "Crab (Blue Swimmer) +")
    assert invoke(crab, 0, "salt", "blue–swimmer crab")["meta"]["returned"] == 1
    dog = salt.replace("Tuna (Bigeye)", "Harrisson's").replace("> Tuna <", "> Dogfish <")
    assert invoke(dog, 0, "salt", "Harrisson’s Dogfish")["meta"]["returned"] == 1


def check_limit_text():
    page = (SAMPLES / "salt.html").read_text()
    page = page.replace("Abalone", "Trevallies").replace("11.7 cm", "(silver trevally only) 30 cm")
    group, = invoke(page, 0, "salt", "silver trevally")["results"]
    assert group["matched_in"] == cli.SALT[1] and group["rows"][0]["Species"] == "Trevallies"
    out = io.StringIO()
    with redirect_stdout(out):
        cli.display(invoke(page, 0, "salt", "silver trevally"))
    assert "limit text only" in out.getvalue()
    whiting = page.replace("Trevallies", "Whiting").replace("silver trevally only", "sand only")
    assert invoke(whiting, 0, "salt", "sand whiting")["results"][0]["matched_in"] == cli.SALT[1]
    assert "matched_in" not in invoke(page, 0, "salt", "Trevallies")["results"][0]
    page = page.replace("2 in total *", "Only smooth hammerheads")
    assert invoke(page, 0, "salt", "hammerhead")["results"][0]["matched_in"] == "Bag limit"
    invoke(page, 2, "salt", "protected and threatened")


def check_links():
    page = (SAMPLES / "fresh.html").read_text()
    profile = "https://www.dpird.nsw.gov.au/fishing/fish-species/species-list/murray-cod"
    page = page.replace("Murray Cod", f'<a href="{profile}">Murray Cod</a>')
    page = page.replace("<h2>", f'<ul><li><a href="{cli.BASE}measure">How to measure fish</a></li></ul><h2>')
    data = invoke(page, 0, "fresh", "cod")
    assert data["results"][0]["species_links"] == [{"label": "Murray Cod", "url": profile}]
    measure, gazette = data["meta"]["related"]
    assert measure["url"] == cli.BASE + "measure"
    assert gazette["url"].endswith("/gazette/2023/3/2023-105.pdf") and "trout" in gazette["label"]
    out = io.StringIO()
    with redirect_stdout(out):
        cli.display(data)
    assert profile in out.getvalue() and gazette["url"] in out.getvalue()
    bad = page.replace("www.dpird.nsw.gov.au", "example.org").replace("gazette.nsw.gov.au", "example.org")
    data = invoke(bad, 0, "fresh", "cod")
    assert not data["meta"]["related"] and "species_links" not in data["results"][0]


def check_partial():
    salt = (SAMPLES / "salt.html").read_text().replace("11.7 cm", "")
    invoke(salt, 6, "salt", "abalone")
    assert "Abalone" in invoke(salt, 0, "salt", "tuna")["meta"]["skipped"][0]
    fresh = (SAMPLES / "fresh.html").read_text()
    for broken in ("", "<del>55 cm to 75 cm</del>", "&#xfffd;", "&broken;"):
        page = fresh.replace("55 cm to 75 cm", broken)
        data = invoke(page, 0, "fresh", "perch")
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "Murray Cod" in data["meta"]["skipped"][0] and data["meta"]["returned"] == 2
        error = invoke(page, 6, "fresh", "Murray Cod")
        assert error["meta"]["skipped"] == data["meta"]["skipped"]
    page = fresh.replace("<td> Silver Perch, Catfish </td>", "<td></td>", 1)
    data = invoke(page, 0, "fresh", "silver perch")
    assert "Ben Chifley" in data["meta"]["skipped"][0]
    assert data["meta"]["listed_dams"][1]["rows"][0]["Dam/Weir"] == "Glenbawn"
    page = fresh.replace("Estuary Perch", "<s>Estuary Perch</s>")
    data = invoke(page, 0, "fresh", "perch")
    assert data["meta"]["skipped_count"] == 2 and data["meta"]["returned"] == 1
    assert "Australian Bass" in data["meta"]["skipped"][0] and "Estuary Perch" in data["meta"]["skipped"][1]
    assert data["results"][0]["rows"][0]["Species"] == "Silver Perch"
    out = io.StringIO()
    with redirect_stdout(out):
        cli.display(data)
    assert "Skipped 2" in out.getvalue() and "Estuary Perch" in out.getvalue()


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    check_visible_rows()
    check_span_attributes()
    check_paging()
    check_hidden_limit()
    check_names()
    check_limit_text()
    check_links()
    check_partial()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
