#!/usr/bin/env python3
"""Offline coverage for Scott Seafood NZ."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def check_fixtures():
    source = (FIX / "collection.html").read_text()
    raw = (FIX / "source-sample.json").read_text()
    feed = raw.replace("2026-12-24T01:35:33+13:00", datetime.now(timezone.utc).isoformat())

    def run(args=("fresh",), code=0, page=source, sample=feed, final=None, feed_final=None):
        def fetch(url, **kwargs):
            if kwargs.get("expect_json"):
                return sample.encode(), "application/json", feed_final or url
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", final or url

        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"].endswith("fresh-products") and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        if not info["products"]:
            assert not data["results"] and not info["listed"] and "No products listed" in info["note"]
            return []
        assert info["total"] == len(data["results"])
        if info["partial"]:
            assert info["skipped_count"] == len(info["skipped"]) > 0
            return data
        assert info["listed"] == 3
        assert info["paging_complete"] and info["currency"] == "NZD" and info["latest_data"] is None
        if "2017-" in sample:
            assert "two days old" in info["note"]
        assert info["holiday_notice"].startswith("Christmas")
        return data["results"]

    rows = run()
    assert rows[0]["price_nzd"] == "13.99" and rows[0]["option"] == "250G - 300G"
    assert rows[0]["available"] and rows[0]["url"].endswith("?variant=45245009461422")
    for term in ("snapper 250g–300g", "“Snāpper” 250 g", "250G - 300G"):
        assert run(["fresh", "--search", term]) == rows[:1]
    assert run(["fresh", "--search", "bulk discount"]) == rows[2:]
    run(["fresh", "--search", "50g"], 2)
    titled = feed.replace("Fresh Snapper Fillets", "Fresh Snapper Fillets 250G")
    assert len(run(["fresh", "--search", "50g", "--title-only"], sample=titled)) == 3
    run(["fresh", "--search", "bulk discount", "--title-only"], 2)
    run(["fresh", "--search", "!!!"], 2)
    compare = feed.replace('"price":', '"compare_at_price":"17.99", "price":', 1)
    assert run(sample=compare)[0]["compare_at_price_nzd"] == "17.99"
    partial = run(sample=compare.replace("47.99", "bad"))
    assert partial["results"][0]["available"] is True  # Prices alone do not change stock counts.
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out, \
            redirect_stderr(io.StringIO()) as err:
        assert cli.main(["fresh"]) == 0
    assert "compare at NZD 17.99" in out.getvalue() and "Skipped 1 product 1" in err.getvalue()
    assert run(["fresh", "--search", "snappER", "--stock", "in"]) == rows
    for args in [["bad"], ["fresh", "--search", " "], ["fresh", "--search", "absent"],
                 ["fresh", "--stock", "out"], ["fresh", "--stock", "bad"]]:
        run(args, 2)
    assert all(r["available"] is None for r in run(page=source.replace("(1)", "(0)")))
    run(["fresh", "--stock", "in"], 6, page=source.replace("(1)", "(0)"))
    mixed = source.replace("(Unavailable) (0)", "(1)")
    assert len(run(["fresh", "--stock", "out"], page=mixed, sample=feed.replace("true", "false", 1))) == 1
    for old, new in (("NZD", "AUD"), ("1 products", "2 products"), ("1 products", "250 products"),
                     ("</html>", ""), ("</aside>", ""), ("In stock", "Stock")):
        run(code=6, page=source.replace(old, new))
    for old, new in (("13.99", "bad"), ("true", "1"), ("available", "unknown"),
                     ("250G", "500G"), ("45669105959086", "45245009461422")):
        damaged = feed.replace(old, new, 1)
        result = run(sample=damaged)
        assert result["meta"]["listed"] == 3
        assert result["meta"]["skipped_count"] == (2 if old.isdigit() else 1)
        assert "Fresh Snapper Fillets" in result["meta"]["skipped"][0]
        assert result["results"][-1]["price_nzd"] == "239.99"
        if old in ("true", "available"):
            assert all(row["available"] is None for row in result["results"])
            run(["fresh", "--stock", "in"], 6, sample=damaged)
        run(["fresh", "--search", "250g"], 6, sample=damaged)
    data = json.loads(feed)
    data["products"].append({"title": "Bad product", "handle": "bad"})
    result = run(page=source.replace("1 products", "2 products"), sample=json.dumps(data))
    assert len(result["results"]) == 3 and result["meta"]["skipped"] == ["product 2 (Bad product)"]
    run(code=6, sample=feed.replace("price", "missing"))
    data = json.loads(feed)
    data["products"][0]["variants"].pop()
    assert "missing options" in run(sample=json.dumps(data))["meta"]["skipped"][0]
    # A bad price on one row must not hide a different, absent pack.
    data["products"][0]["variants"][0]["price"] = "bad"
    damaged = json.dumps(data)
    mixed = run(sample=damaged)
    assert mixed["results"][0]["available"] is None
    assert mixed["meta"]["skipped_count"] == 2
    run(["fresh", "--stock", "in"], 6, sample=damaged)
    blank = (FIX / "empty.html").read_text()
    empty = (FIX / "empty.json").read_text()
    assert run(page=blank, sample=empty) == []
    for bad in ("<a rel='next'>Next</a>", "Unable to load", "Unavailable", '<a href="/products/test">Fish</a>'):
        run(code=6, page=blank.replace("</html>", bad + "</html>"), sample=empty)
    run(code=6, page=blank.replace("0 products", "5 products", 1), sample=empty)
    run(code=6, page=blank.replace("No products found.", "Offline"), sample=empty)
    run(code=6, page=blank, sample='{"products":[],"error":"maintenance"}')
    run(code=6, page=blank, sample=empty, final=cli.BASE + "/")
    run(code=6, page=blank, sample=empty, final=cli.BASE + "/collections/fresh-products/")
    run(code=6, page=blank, sample=empty, feed_final=cli.BASE + "/collections/fresh-products/products.json")
    run(code=6, page=blank)
    run(code=6, sample=empty)
    run(sample=raw.replace("2026-", "2017-"))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("seafood_variants")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
