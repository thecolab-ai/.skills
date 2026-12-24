#!/usr/bin/env python3
"""Deterministic collection and filter checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PLANT, GRID, check_fixture


def run(args, code, page=GRID):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    category = ["category", "sample"]
    plant = ["plant", "sample/one"]
    item = run(category + ["--name", "TWO"], 0)
    assert item["meta"]["total"] == 2 and item["meta"]["returned"] == 1
    assert item["meta"]["updated_at"] is None
    assert item["results"][0]["title"] == "Two"
    for args in (category + ["--name", "missing"], category + ["--page", "2"],
                 ["plant", "../../cart"], ["category", "../unknown"]):
        run(args, 2)
    for old, new in (("of 2", "of 3"), ("NZD", "AUD"), ("data-card-stock", "changed"),
                     ("</html>", ""), ("sample/two", "sample/one")):
        run(category, 6, GRID.replace(old, new))
    assert run(plant, 0, PLANT)["meta"]["paging_complete"]
    unnamed = PLANT.replace('"name":"2L Pot",', '')
    assert run(plant, 0, unnamed)["results"][0]["option"] is None
    short = GRID.replace("sample/one", "one")
    assert run(category, 0, short)["results"][0]["path"] == "one"
    assert run(["plant", "one"], 0, unnamed.replace("sample/one", "one"))["results"][0]["sku"] == "TEST1"
    run(["plant", "one/two/three"], 2)
    empty = GRID[:GRID.index("<li>")] + GRID[GRID.index("<p data-pager-status>"):]
    blank = empty.replace("1 – 1 of 2", "0 – 0 of 0")
    assert run(category, 0, blank)["results"] == []
    pager = ("<nav class=collection-pager><a class=collection-pager__link--next "
             "href='/products/sample/?pagination=2'>Next</a></nav>")
    paged = GRID.replace("<p data-pager-status>", pager + "<p data-pager-status>")
    assert run(category, 0, paged)["meta"]["total"] == 2
    run(category, 6, paged.replace("sample/?pagination=2", "other/?pagination=2"))
    for page in (GRID, paged, blank):
        for link in ("<link rel='next' href='?page=2'>", "<a class='next' href='?page=2'>More</a>"):
            run(category, 6, page.replace("</html>", link + "</html>"))
    run(category, 6, blank.replace("<p data", "<p>Unable to load products</p><p data"))
    run(category, 6, blank.replace("<p data", "<p hidden data").replace("<p hidden data-pager-status>", "<p data-pager-status>"
                                                                         "<!--", 1).replace("</p>", "--></p>", 1))
    run(category, 6, empty)
    run(category, 6, GRID.replace("1 – 1 of 2", "0 – 0 of 0"))
    partial = PLANT.replace("</html>", '<span class=variant-row__name>2L Pot</span></html>')
    assert not run(plant, 0, partial)["meta"]["paging_complete"]
    for token in ("priceCurrency", "NZD", "12.00", "sku", "availability"):
        run(plant, 6, PLANT.replace(token, "bad"))
    run(category, 6, "")
    run(category, 6, cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(category, 5, cli.nzfetch.FetchError("timeout"))
    run(category, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(category, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["collection", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
