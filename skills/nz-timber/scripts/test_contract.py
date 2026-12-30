#!/usr/bin/env python3
"""Check card prices, status, units and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/shop.html").read_text(encoding="utf-8")


def check(code=0, *args, page=PAGE):
    stream = io.StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(stream):
        actual = cli.main([*args, "--json"])
    data = json.loads(stream.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert "latest_data" not in meta and meta["paging_complete"]
    assert meta["listed"] == 5 and meta["total"] == len(data["results"])
    return data["results"]


def check_fixtures():
    start, sale = check(0, "90×19) Premium")
    assert start["price_nzd"] == "12.21" and start["basis"] == "from" and start["badge"] == "Sale"
    assert sale["price_nzd"] == "3.39" and sale["original_nzd"] == "3.90"
    assert sale["availability"] == "unknown"
    contact, = check(0, "kwila")
    assert contact["basis"] == "contact" and contact["price_nzd"] is None
    boxing, = check(0, "boxing")
    assert boxing["basis"] == "sale" and boxing["availability"] == "marked sold out"
    assert check(0, "2400x1200")[0]["price_nzd"] == "89.64"
    for args in (("absent",), (" ",), ("--page", "2"), ()):
        check(2, *args)
    for old, new in (("item-price", "other"), ("sample-8 ", "sample-9 "),
                     ("</html>", ""), ("footer-sections", "other"),
                     ("</html>", '<button>Load more</button></html>')):
        assert old in PAGE
        check(6, "premium", page=PAGE.replace(old, new))
    check(6, "premium", page="")
    check(4, "premium", page=cli.nzfetch.Blocked("challenge"))
    check(5, "premium", page=cli.nzfetch.FetchError("unavailable"))
    error = check(4, "premium", page=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert error["retry_after"] == "15"


def check_matching():
    assert len(check(0, "90 × 19 premium decking")) == 2
    assert len(check(0, "90 x 19 mm premium")) == 2
    assert len(check(0, "smooth decking 90 by 19")) == 2
    assert check(0, "2400 x 1200 x 12 mm")[0]["price_nzd"] == "89.64"
    assert check(0, "7mm plywood", page=PAGE.replace("12MM", "07MM"))
    check(2, "50x25")
    check(2, "150x2")
    mixed = PAGE.replace("UT RS RAD Boxing", "Non–Structural Plywood")
    assert len(check(0, "structural plywood", page=mixed)) == 1
    assert check(0, "non-structural plywood", page=mixed)[0]["price_nzd"] == "2.32"
    assert check(0, "nonstructural plywood", page=mixed)[0]["price_nzd"] == "2.32"


def check_padded_thickness():
    for thickness in ("07", "09"):
        page = PAGE.replace("12MM", thickness + "MM")
        for suffix in ("", "MM"):
            query = "2400x1200x" + thickness + suffix
            assert check(0, query, page=page)[0]["price_nzd"] == "89.64"


def check_partial():
    # A product can also be linked outside the listing grid.
    extra = '<a href="/shop/p/sample-8">Decking</a>'
    assert len(check(0, "premium", page=PAGE.replace("<footer", extra + "<footer"))) == 2
    for old, new, positions in (("$89.64", "<del>$89.64</del>", [5]),
                                ("$3.90", "$2.90", [2]), ("$89.64", "$0.00", [5]), ("$3.90", "$3.901", [2]),
                                ("$0.00", "$1.00", [3]), ("Sold out", "Sale", [3, 4]),
                                ("sample-8 ", "sample-9 ", [1, 2]), ("Original Price:", "", [2, 4]),
                                ("href=/shop/p/sample-8 ", 'href="/shop/p/sample-9" ', [1, 2]),
                                ("Kwila", "Kwi�la", [3]), ("sample-16", "bad!", [3]),
                                ('product-list-item sold-out"', 'new-class"', [3]),
                                ('item-title"> 150x25', 'new-title"> 150x25', [4])):
        page = PAGE.replace(old, new)
        with patch.object(cli, "read_source", return_value=page):
            data = cli.run(["x"])
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == len(positions) and meta["listed"] == 5
            assert [r["position"] for r in meta["skipped"]] == positions
            assert all(r["title"] and r["reason"] for r in meta["skipped"])
            assert len(data["results"]) == 5 - len(positions) == meta["total"]
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["x"]) == 0 and "Skipped" in out.getvalue()
    check(6, "plywood", page=PAGE.replace("$89.64", "$0.00"))


def check_empty():
    # Preserve the live layout wrapper omitted from the trimmed card fixture.
    grid = '<div class="product-list-layout-container" style="--product-list-item-border-radius-top-left: 0px;"></div>'
    empty = PAGE.split("</title>")[0] + "</title>" + grid + "<footer" + PAGE.split("<footer")[1]
    check(6, "plywood", page=empty)
    for bad in (PAGE.replace("product-list-item", "other"), empty.replace(grid, ""), empty.replace(grid, "<!--" + grid + "-->"),
                empty.replace("</div>", "Unable to load</div>"), empty.replace("</html>", "<a rel='next'></a></html>")):
        check(6, "plywood", page=bad)

def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.run(["premium"])
        return data.get("error", {}).get("code", 0)

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        check_matching()
        check_padded_thickness()
        check_partial()
        report["checks"].append("card prices, badges and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
