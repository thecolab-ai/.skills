#!/usr/bin/env python3
"""Offline collection directory and pagination checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import FIXTURES, PAGE, check_fixture
from contract_test import audit_skill

INDEX = """<sitemapindex>
<sitemap><loc>https://www.moorewilsons.co.nz/sitemap/collections/1.xml</loc></sitemap>
</sitemapindex>"""
DIRECTORY = (FIXTURES / "collections.xml").read_text()
LAST = PAGE.split("<a data-pagination")[0].replace("test-", "other-") + "</main>"


def run(args, code, *pages, index=INDEX, directory=DIRECTORY):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, directory, *pages]) as fetch, redirect_stdout(out):
        assert cli.main([*args.split(), "--json"]) == code, out.getvalue()
    for call in fetch.call_args_list:
        assert call.kwargs["allowed_hosts"] == {"www.moorewilsons.co.nz"}
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    assert run("collections sam", 0)["results"][0]["lastmod"] == "2025-11-03T02:12:44Z"
    assert run("collections xyz", 0)["results"] == []
    run("prices unknown", 2)
    run("prices sample --pages 0", 2)
    run("collections", 6, index="<broken")
    run("collections", 6, directory=DIRECTORY.replace("www.moorewilsons.co.nz", "example.com"))
    args = "prices sample"
    data = run(args, 0, PAGE, LAST)
    assert len(data["results"]) == 4 and data["meta"]["paging_complete"]
    assert data["results"][2]["page"] == 2 and not data["meta"]["partial"]
    meta = run(args + " --pages 1", 0, PAGE)["meta"]
    assert meta["partial"] and not meta["paging_complete"] and meta["next_url"]
    data = run(args, 0, LAST.replace("NZ$25.00", "TBC"))
    assert len(data["results"]) == 1 and data["meta"]["partial"]
    assert "Second cup" in data["meta"]["skipped"][0]
    empty = PAGE.split("</select>")[0] + "</select></div></main>"
    assert run(args, 0, empty)["results"] == []
    run(args, 6, PAGE, PAGE)
    for page in (PAGE.replace("sample?", "another?"), PAGE.replace("Load more", "Next"),
                 PAGE.split("</main>")[0], LAST.replace("_productPrices_", "_unknown_"),
                 LAST.replace("_productItemContainer_", "_unknown_"), "<main>blocked</main>"):
        run(args, 6, page)
    run(args, 4, cli.nzfetch.Blocked("403"))
    run(args, 5, PAGE, cli.nzfetch.FetchError("timeout"))
    data = run(args, 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert data["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
