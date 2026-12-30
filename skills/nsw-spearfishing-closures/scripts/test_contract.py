#!/usr/bin/env python3
"""Offline tests for NSW spearfishing closure sections."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

from smoke_test import PAGE, ROOT, TODAY, cli, fixtures
from contract_test import audit_skill


def invoke(source, code, *args, final=cli.URL):
    reply = source if isinstance(source, Exception) else (source.encode(), "text/html", final)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        clock.now.return_value = datetime.combine(TODAY, datetime.min.time())
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    invoke(PAGE, 6, final=cli.ROOT)
    data = invoke(PAGE, 0, "--search", "  manning   river ", final=cli.URL + "/")
    assert data["meta"]["returned"] == 2 and data["meta"]["total"] == 4
    assert data["meta"]["paging_complete"] and "20 metres" in data["meta"]["ocean_beaches"]
    assert invoke(PAGE, 0, "--search", "Swimming Lagoon")["results"] == data["results"][1:]
    for term in ("", "unknown"):
        invoke(PAGE, 2, "--search", term)
    old = invoke(PAGE.replace("2026", "2024"), 0)
    assert "predates last year" in old["meta"]["note"]
    for bad in ("", PAGE[:-10], PAGE.replace("<h1>", '<a rel="next"><h1>'),
                PAGE.replace("2026", "2027"),
                PAGE.replace("<h2>Crescent Head</h2>", "<h3>Crescent Head</h3>"),
                PAGE.replace("<h2>Crescent Head</h2>", ""),
                PAGE.replace("inland waters", ""), PAGE.replace("Ocean Beaches", "other"),
                PAGE.replace("</h2>", "", 1)):
        invoke(bad, 6)
    for changed in (PAGE.replace("<h2>", "<h2 hidden>", 1), PAGE.replace("October 2025", "&#xfffd;", 1),
                    PAGE.replace("31&deg;", "<del>31&deg;</del>"), PAGE.replace(".PDF", ".exe")):
        result = invoke(changed, 0)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert "Crescent Head" in result["meta"]["skipped"][0] and len(result["results"]) == 3
        invoke(changed, 6, "--search", "Crescent")
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    invoke(cli.nzfetch.Blocked("403"), 4)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="45"), 4)
    assert limited["error"]["retry_after"] == "45"


def check_missing_heading():
    # A missing second heading must not transfer the lagoon to the first map.
    heading = "<h2>Manning River</h2>"
    before, _, after = PAGE.rpartition(heading)
    invoke(before + after, 6, "--search", "Harrington Swimming Lagoon")
    invoke(PAGE.replace(heading, "", 1), 6, "--search", "Crescent Head")


def check_paging():
    invoke(PAGE.replace("</html>", '<a href="?page=2" rel="nofollow next">Next</a></html>'), 6)
    invoke(PAGE, 2, "--page", "2")


def check_hidden_boundary():
    page = PAGE.replace("Harrington Swimming Lagoon", '<span aria-hidden = "true">Harrington Swimming Lagoon</span>')
    invoke(page, 6, "--search", "Swimming Lagoon")


def check_document_markup():
    heading = "<h2>Manning River</h2>"
    before, first, second = PAGE.split(heading)
    link, description, _ = first.strip().split("</p>")
    moved = heading.join([before, description + "</p>" + link + "</p>", second])
    assert invoke(moved, 0)["results"] == invoke(PAGE, 0)["results"]
    page = PAGE.replace('Map of Manning River', 'Map of Hidden Bay').replace('<a href=', '<a\nhref=')
    row, = invoke(page, 0, "--search", "Hīdden Bay")["results"]
    assert row["matched_in"] == "document label" and row["position"] == 2
    invoke(page.replace("manning-river-spearfishing.pdf", "bad.exe"), 6, "--search", "Hidden Bay")


def check_document_search():
    page = PAGE.replace("Map of Manning River", "Map of Cape Byron Marine Park and Manning River")
    data = invoke(page, 0, "--search", "Cāpe–Byron Marine Park")
    assert data["meta"]["returned"] == 1
    row, = data["results"]
    assert row["position"] == 2 and row["water"] == "Manning River"
    assert row["matched_in"] == "document label" and "Cape Byron" not in row["boundary"]
    assert "Cape Byron" in row["documents"][0]["label"]
    assert "matched_in" not in invoke(page, 0, "--search", "Manning River")["results"][0]
    invoke(page, 2, "--search", "814772")
    invoke(page.replace("manning-river-spearfishing.pdf", "bad.exe"), 6, "--search", "Cape Byron")
    out = io.StringIO()
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(out):
        assert cli.main(["--search", "Cape Byron"]) == 0
    assert "document label only" in out.getvalue()


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    fixtures()
    check()
    check_missing_heading()
    check_paging()
    check_hidden_boundary()
    check_document_markup()
    check_document_search()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
