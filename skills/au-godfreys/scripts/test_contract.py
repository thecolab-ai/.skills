#!/usr/bin/env python3
"""Offline Godfreys search checks."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SKU, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_search", return_value=PAGE) as fetch:
        for args in ([" "], ["?"], ["x", "--page", "0"], ["x", "--page", "ab"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6 and run(SKU, "--page", "2")[0] == 2
        fetch.return_value = PAGE.replace("</html>", "<link rel = next href='/more'></html>")
        assert run(SKU)[0] == 6
        for key in ("</html>", "grid__item", "9.99", "AUD", "price-item", "1 result", "full-unstyled-link"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(SKU)[0] == 6, key
        slug = "i-vac-pets-s40-hepa-filter"
        encoded = "gulper%C2%AE-pro-floor-tool-32mm-copy"
        fetch.return_value = PAGE.replace(slug, encoded)
        code, doc = run(SKU)
        assert not code and doc["results"][0]["url"].endswith(encoded)
        mixed = PAGE.replace("1 result", "2 results").replace(
            "</html>", fetch.return_value[fetch.return_value.index("<li"):])
        for tag in ("del", "s", "strike", "span hidden"):
            amount = 'price-item--last">$9.99 AUD'
            changed = f'price-item--last"><{tag}>$9.99 AUD</{tag.split()[0]}>'
            fetch.return_value = mixed.replace(amount, changed, 1)
            code, doc = run(SKU)
            assert not code and doc["meta"]["skipped_positions"] == [1]
            assert doc["meta"]["skipped"] == ["Position 1: i-Vac Pets S40 HEPA Filter"]
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([SKU]) == 0
            assert "Position 1: i-Vac Pets S40 HEPA Filter" in out.getvalue()
            assert doc["meta"]["returned"] == 1 and doc["results"][0]["url"].endswith(encoded)
        for bad in ("bad%2Fpath", "bad%23tag", "%ZZ", "%C2", "%2e%2e", "bad%5Cpath", "bad%00"):
            fetch.return_value = mixed.replace(encoded, bad)
            code, doc = run(SKU)
            assert not code and doc["meta"]["partial"] and doc["meta"]["skipped_positions"] == [2]
            assert doc["meta"]["returned"] == 1 and doc["results"][0]["url"].endswith(slug)
        fetch.return_value = PAGE.replace("</s>", "$0.00 AUD</s>")
        assert run(SKU)[1]["results"][0]["crossed_out_aud"] is None
        fetch.return_value = PAGE.replace('price "', 'price price--sold-out"')
        assert run(SKU)[0] == 6
        second = PAGE.replace("1 result", "25 results").replace("Godfreys", "Page 2 – Godfreys").replace(
            "</html>", '<a aria-current="page">2</a><a aria-label="Previous page"></a></html>')
        fetch.return_value = second
        code, doc = run(SKU, "--page", "2")
        assert not code and doc["meta"]["paging_complete"] and doc["meta"]["total"] == 25
        assert run(SKU)[0] == 6
        fetch.return_value = second.replace("25 results", "26 results")
        assert run(SKU, "--page", "2")[0] == 6
        fetch.return_value = PAGE.split("<li")[0].replace("1 result", "0 results") + "No results found</html>"
        assert run(SKU)[0] == 6
        fetch.return_value = ""
        assert run(SKU)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(SKU)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(SKU)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(SKU)[0] == 5


def check_catalogue():
    for term in ("1½", "m²", "Kärcher", "A&notch"):
        with patch.object(cli, "fetch_search", return_value=PAGE.replace(SKU, cli.html.escape(term))):
            code, doc = run(term)
            assert code == 0 and doc["meta"]["query"] == term, term
    query = "i-Vac"
    url = cli.SEARCH + "?type=product&q=i-Vac&page=1"
    facets = ('<span class="facet-checkbox__text-label">In stock</span> (1)'
              '<span class="facet-checkbox__text-label">Out of stock</span> (0)')
    page = PAGE.replace(SKU, query).replace("</title>", "</title>" + facets * 2)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url)) as fetch:
        code, doc = run("“ī–Vac”")
        assert not code and doc["meta"]["query"] == query and fetch.call_args.args == (url,)
        assert doc["meta"]["availability_counts"] == {"in_stock": 1, "out_of_stock": 0}
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([query]) == 0
        assert "All search results • In stock 1 • Out of stock 0" in out.getvalue()
        assert doc["results"][0]["title"] == "i-Vac Pets S40 HEPA Filter"
        for bad in (page.replace("(1)", "(0)", 1), page.replace("(1)", "(2)"), page.replace(facets, ""),
                    page.replace("(1)", "(?)", 1)):
            fetch.return_value = (bad.encode(), "text/html", url)
            code, doc = run(query)
            assert not code and doc["meta"]["availability_counts"] is None
        fetch.return_value = (page.replace(query, "i Vac").encode(), "text/html", url)
        assert run("ī–Vac")[0] == 6
        assert run("’")[0] == 2


def check_empty_results():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    query = "zzqxxvac998831"
    final = cli.SEARCH + f"/?q={query}&type=product"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)) as fetch:
        for flags in (["--json"], []):
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([query, *flags]) == 0, out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["total"] == 0
                assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "No products listed" in out.getvalue()
        for url in (cli.SEARCH, final.replace("/search/", "/"), final.split("&")[0],
                    final + "&q=other", final + "&page=2", final.replace(query, "other")):
            fetch.return_value = (page.encode(), "text/html", url)
            assert run(query)[0] == 6
        fetch.return_value = (page.encode(), "text/html", final)
        assert run(query, "--page", "2")[0] == 6
        fetch.return_value = (page.encode(), "text/html", final + "&page=2")
        assert run(query, "--page", "2")[0] == 2
        # A live out-of-range request includes the requested number in the title.
        second = page.replace("ndash; Godfreys", "ndash; Page 2 &ndash; Godfreys")
        fetch.return_value = (second.encode(), "text/html", final + "&page=2")
        assert run(query, "--page", "2")[0] == 2
        fetch.return_value = (second.encode(), "text/html", final + "&page=3")
        assert run(query, "--page", "3")[0] == 6
        fetch.return_value = (second.encode(), "text/html", final)
        assert run(query)[0] == 6
        for bad in (page.replace("<title>", "<link rel='next'><title>"),
                    page.replace("Check the spelling", "Maintenance"),
                    page.replace("</ul>", "<li></li></ul>"), page.replace("</main>", "Unavailable</main>"),
                    page.replace('role="status"', 'role="alert"'), page.replace("</html>", "")):
            fetch.return_value = (bad.encode(), "text/html", final)
            assert run(query)[0] == 6


if __name__ == "__main__":
    check_catalogue()
    check_empty_results()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "pagination", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
