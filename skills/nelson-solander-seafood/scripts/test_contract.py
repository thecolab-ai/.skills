#!/usr/bin/env python3
"""Offline Solander grid and CLI tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, category="fresh-fish"):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(out):
        assert cli.main([category, *args, "--json"]) == code, out.getvalue()
    if fetch.called:
        assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
        assert fetch.call_args.args[0] == cli.url(category)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.url(category if category in cli.CATEGORIES else "fresh-fish")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    full = invoke(SAMPLE, 0)
    assert full["meta"]["total"] == 2 and full["meta"]["paging_complete"]
    assert full["meta"]["data_date"] is None
    assert invoke(SAMPLE, 0, "--search", "fillets")["meta"]["returned"] == 1
    assert invoke(SAMPLE, 0, "--search", "missing")["results"] == []
    invoke(None, 2, "--search", " ")
    invoke(None, 2, category="unknown")
    for page in ("", SAMPLE[:-15], SAMPLE.replace("fresh-fish", "other"),
                 SAMPLE.replace("2</span> Items", "1 of 2</span>"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(page, 6)
    for old, new in (("$10.50", "$11.50"), ("$10.50", ""), ("$10.50", "<del>$10.50</del>"),
                     ("oldPrice", "newPrice"), ("stock unavailable", "changed"),
                     ("Special Price", "Unit price"), ("/example", "/bad?link")):
        data = invoke(SAMPLE.replace(old, new), 0)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"] == full["results"][1:]
    invoke(SAMPLE.replace("2</span> Items", "3</span> Items"), 6)
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"


def check_search_and_week():
    # Literal separators worked before multiword search was introduced.
    sample = SAMPLE.replace("Sample Fillets 500g", "Salmon Heads & Tails (800g-1.2kg) Per Kg/Fresh")
    for query in ("&", "/", "salmon 1.2kg", "1.2kg salmon"):
        assert len(invoke(sample, 0, "--search", query)["results"]) == 1, query
    assert not invoke(sample, 0, "--search", "salmon kgx")["results"]
    assert not invoke(sample, 0, "--search", "salmon 1.2")["results"]
    paired = SAMPLE.replace("Sample Fillets 500g", "Scallops Roe On 31/40 Imported 1kg Pack")
    assert len(invoke(paired, 0, "--search", "scallops 31/40")["results"]) == 1
    name = "Hapuku (Groper) Fillets Skinless Boneless per 500g/Fresh"
    sample = SAMPLE.replace("Sample Fillets 500g", name)
    for query in ("Hāpuku skinless", "500g Groper", "‘Fillets’—Hāpuku"):
        assert [r["name"] for r in invoke(sample, 0, "--search", query)["results"]] == [name]
    assert not invoke(sample, 0, "--search", "hapuku on")["results"]
    invoke(None, 2, "--search", "!!!")
    week = "fresh-this-week"
    path = "fresh-fish/fresh-fish-available-today"
    weekly = SAMPLE.replace("fresh-fish", path).replace(
        "<html>", '<html><h1 class="page-title"><span>FRESH FISH AVAILABLE THIS WEEK</span></h1>')
    data = invoke(weekly, 0, category=week)
    assert data["meta"]["source_url"] == cli.BASE + path + "?product_list_limit=all"
    assert data["meta"]["category"] == week and "This Week" in data["meta"]["note"]
    assert data["results"][1]["stock_label"] is None
    invoke(SAMPLE, 6, category=week)
    invoke(weekly.replace("THIS WEEK", "TODAY"), 6, category=week)
    bad = SAMPLE.replace("product-item-link", "different", 1)
    data = invoke(bad, 0)
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["partial"]
    assert "Sample Fillets" in data["meta"]["skipped"][0] and len(data["results"]) == 1
    miss = invoke(bad, 6, "--search", "Fillets")
    assert miss["meta"]["skipped_count"] == 1 and "Sample Fillets" in miss["error"]["message"]
    with redirect_stdout(io.StringIO()) as out:
        cli.render(data["meta"], data["results"])
    assert "1 skipped" in out.getvalue() and "Sample Fillets" in out.getvalue()
    for damaged in (SAMPLE.replace("</li>", "</li>extra", 1),
                    SAMPLE.replace("</html>", "Temporarily unavailable</html>")):
        invoke(damaged, 6, "--search", "absent")


def check_empty_listing():
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    template = '<a data-bind="attr: { href: product_url }" class="product-item-link"></a>'
    assert not invoke(empty.replace("</main>", template + "</main>"), 0)["results"]
    url = cli.url("fresh-fish")
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                empty.encode(), "text/html", url.replace("?", "/?"))), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["fresh-fish", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["total"] == 0
        assert "No products listed" in out.getvalue()
    for target in (url.split("?")[0], url + "&price=99999-100000", cli.url("shellfish")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                empty.encode(), "text/html", target)), redirect_stdout(io.StringIO()):
            assert cli.main(["fresh-fish", "--json"]) == 6
    invoke(SAMPLE.replace("$10.50", ""), 6, "--search", "missing")
    invoke(SAMPLE.replace("/second", "/example"), 6, "--search", "missing")
    grid = SAMPLE.split("<li ")[0].replace("2</span>", "0</span>") + "</ol></html>"
    doc = invoke(grid, 0)
    assert doc["results"] == [] and "No products listed" in doc["meta"]["note"]
    for bad in (empty.replace("</main>", "Failed to load products</main>"),
                empty.replace("</main>", '<form><a class="product-item-link">Fish</a></form></main>'),
                grid.replace("</ol>", "<form><a rel='next'>Next</a></form></ol>"),
                SAMPLE.replace("2</span>", "0</span>"), SAMPLE.replace("<li ", "<other "),
                grid.replace("</ol>", "unavailable</ol>"), grid.replace("</html>", "Unable to load</html>"),
                empty.replace("</main>", '<a class="product-item-link">Fish</a></main>'),
                empty.replace("find products", "load products"), empty.replace("</main>", "Unavailable</main>"),
                empty.replace("</main>", "<link rel=next></main>"), empty.replace("</html>", ""),
                empty.replace("</main>", '<p class="toolbar-amount">1 Item</p></main>')):
        invoke(bad, 6)


if __name__ == "__main__":
    check_empty_listing()
    check_search_and_week()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
