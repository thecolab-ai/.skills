#!/usr/bin/env python3
"""Exercise tyre grid prices and size checks offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, SIZE, check_fixture
from contract_test import audit_skill


def run(args, code, data=PAGE):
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
    query = [SIZE]
    d = run(["205/55r16", "--brand", "EXAM"], 0)
    assert d["meta"]["returned"] == 1 and not d["meta"]["paging_complete"]
    assert d["meta"]["source_url"].endswith("?tyreWidth=205&tyreProfile=55&tyreRim=16")
    spaced = run(["205 / 55 r 16", "--brand", "“Éxam”"], 0)
    assert spaced["results"] == d["results"] and spaced["meta"]["size"] == SIZE
    for label, load, speed in (("91 V", "91", "V"), ("94w XL", "94", "W"),
                               ("120 / 117Q", "120/117", "Q"), ("116TXL", "116", "T"),
                               ("120Q 10PLY", "120", "Q"), ("112T /BZ", "112", "T"),
                               ("120Q10PLY", "120", "Q"), ("112T/BZ", "112", "T"),
                               ("91", "91", None), ("Q", None, "Q"), ("other", None, None)):
        page = PAGE.replace("91 V", label)
        first = run(query, 0, page)["results"][0]
        assert first["size_and_rating"] == SIZE + " " + label
        assert (first["load_index"], first["speed_symbol"]) == (load, speed)
        assert first["rating_unknown"] == (load is None or speed is None)
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("91 V", "91")), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "91 (full rating unknown)" in out.getvalue()
    for args in (["bad"], [SIZE, "--page", "2"], [SIZE, "--brand", " "], [SIZE, "--brand", "missing"]):
        run(args, 2)
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    missing = ["999/99R99"]
    target = cli.CATEGORY + "?tyreRim=99&tyreWidth=999&tyreProfile=99"
    for url, code in ((target, 0), (cli.CATEGORY, 6), (target + "&tyreWidth=100", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)):
            assert cli.lookup(missing).get("error", {}).get("code", 0) == code
    result = run(missing, 0, empty)
    assert not result["results"] and "No tyres listed" in result["meta"]["note"]
    run(query, 6, empty)
    run(missing, 6, empty.replace("</html>", "<a rel = next>Next</a></html>"))
    run(missing, 6, empty.replace("<title>", "<!--<title>").replace("</title>", "</title>-->"))
    run(missing, 6, empty.replace("</article>", "Unable to load</article>"))
    run(missing, 6, empty.replace("<h2>", "<!--<h2>").replace("</h2>", "</h2>-->"))
    run(missing, 6, empty.replace("tyre-search-products", "maintenance"))
    run(missing, 6, empty.replace(" for your vehicle. Please call us or check with your vehicle manufacturer", ""))
    for page in ("", PAGE[:-10], PAGE.replace("205/55R16 Tyres", "215/55R16 Tyres"),
                 PAGE.replace("tyrePrice", "tyre"), PAGE.replace("NZD", "AUD"), PAGE.replace("alt=", "title=")):
        run(query, 6, page)
    bare = PAGE.replace("205/55R16 91 V", SIZE)
    tyres = run(query, 0, bare)["results"]
    assert len(tyres) == 2 and tyres[0]["size_and_rating"] == SIZE
    assert tyres[0]["rating_unknown"] and not tyres[1]["rating_unknown"]
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=bare), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "205/55R16 (rating unknown)" in out.getvalue()
    price = PAGE.index('<div class="price-area')
    end = PAGE.index("</div>", price) + len("</div>")
    first = PAGE.index('<div class="product-inner-wrapper">', PAGE.index('id="ProductGrid"'))
    after = PAGE.index("</a></div>", first) + len("</a></div>")
    for attr in ('style="display:none"', 'hidden', 'style="visibility:hidden"', 'aria-hidden="true"'):
        hidden = PAGE[:first] + f'<div class="product" {attr}>' + PAGE[first:after] + "</div>" + PAGE[after:]
        result = run(query, 0, hidden)
        assert result["meta"]["skipped_count"] == 1 and result["results"][0]["brand"] == "Sample"
    for wrapper, close in (("<!--", "-->"), ("<del>", "</del>"), ('<div class="info-area" hidden>', "</div>"),
                           ('<div style="visibility: hidden">', "</div>")):
        wrapped = PAGE[:price] + wrapper + PAGE[price:end] + close + PAGE[end:]
        result = run(query, 0, wrapped)
        assert result["meta"]["skipped_count"] == 1 and result["results"][0]["brand"] == "Sample"
    for old, new in (("349.99", "0.00"), ("$349.99", "<del>$349.99</del>"), ("Now", "Was"),
                     ("205/55R16 91 V", "<del>205/55R16 91 V</del>"),
                     ("tyrePrice grid", "tyrePrice grid hidden"),
                     ("205/55R16 91 V", "225/45R17 91V"), ("alt=", "new=")):
        bad = PAGE.replace(old, new, 1)
        result = run(query, 0, bad)
        assert result["meta"]["skipped_count"] == 1 and result["meta"]["returned"] == 1
        assert result["results"][0]["brand"] == "Sample"
    missed = run([SIZE, "--brand", "Example"], 6, bad)
    assert missed["meta"]["skipped_count"] == 1 and "/product/12" in missed["error"]["message"]
    begin = PAGE.index('<div class="product-inner-wrapper">', PAGE.index('id="ProductGrid"'))
    duplicate = PAGE[:begin] + PAGE[begin:PAGE.index("</a></div>") + 10] + PAGE[begin:]
    assert run(query, 0, duplicate)["meta"]["skipped_count"] == 2
    run(query, 4, cli.nzfetch.Blocked("403"))
    run(query, 5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(query, 4, limited)["error"]["retry_after"] == "30"
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=bad), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "Partial" in out.getvalue() and "card 1 /product/12" in out.getvalue()


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["tyre size", "price qualifiers", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
