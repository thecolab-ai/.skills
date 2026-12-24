#!/usr/bin/env python3
"""Verify the collection, portion and failure contract without network access."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from unittest.mock import patch

from smoke_test import FEED, NOW, PAGE, ROOT, cli, fixtures
from contract_test import audit_skill


def run(expected, *args, page=PAGE, feed=FEED):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[feed]):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == expected
    d = json.loads(out.getvalue())
    assert d["meta"]["source_url"].startswith(cli.ROOT) and d["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert d["error"]["code"] == expected and not d["results"]
    return d


def checks():
    fixtures()
    for args in (["unknown"], ["cakes", "--search", " "], ["cakes", "--search", "missing"], ["cakes", "--page", "2"]):
        run(2, *args)
    result = run(0, "cakes", "--search", "04 PORTION")
    assert result["meta"]["returned"] == 1 and result["meta"]["verified_variants"] == 3
    assert result["meta"]["latest_data"] is None
    assert result["results"][0]["price_aud"] == "45.00" and not result["results"][0]["available"]
    for token in ("</html>", "AUD", '"AU"', "ProductCountDesktop", "/collections/cakes"):
        run(6, "cakes", page=PAGE.replace(token, "changed"))
    none = PAGE.replace("Showing 2 of 2", "Showing 0 of 0")
    empty = run(0, "cakes", page=none, feed={"products": []})
    for bad in (none.replace("</html>", "<a class='next' href='?page=2'>2</a></html>"),
                none.replace("</html>", "<p>Unable to load products</p></html>"),
                none.replace("<span id", "<!--<span id").replace("</span>", "</span>-->"),
                none.replace("</html>", "<table><tr></html>")):
        run(6, "cakes", page=bad, feed={"products": []})
    run(6, "cakes", page=none, feed={"products": [], "errors": ["Service unavailable"]})
    assert empty["results"] == [] and empty["meta"]["total_products"] == 0
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Availability is unknown")
    for total in (3, 251):
        run(6, "cakes", page=PAGE.replace("of 2", f"of {total}"))
    for field, value in (("price", ""), ("price", "0.00"), ("available", None), ("available", 1),
                         ("product_id", 202), ("title", "Large"), ("id", None)):
        feed = deepcopy(FEED)
        feed["products"][0]["variants"][0][field] = value
        d = run(0, "cakes", feed=feed)
        assert [r["variant_id"] for r in d["results"]] == [12, 21]
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["meta"]["skipped"][0]["variant_position"] == 1
        run(6, "cakes", "--search", "01 Portion", feed=feed)
    feed = deepcopy(FEED)
    del feed["products"][0]["variants"][0]["updated_at"]
    assert run(0, "cakes", feed=feed)["results"][0]["updated_at"] is None
    item = feed["products"][0]
    item["variants"][0]["id"] = 12
    assert run(0, "cakes", feed=feed)["meta"]["skipped_count"] == 2
    item["variants"].pop()
    assert run(0, "cakes", feed=feed)["meta"]["skipped"][0]["missing_options"] == ["04 Portion (10x12cm)"]
    item["handle"] = "../bad"
    assert run(0, "cakes", feed=feed)["meta"]["returned"] == 1
    item["id"] = 102
    run(6, "cakes", feed=feed)
    run(6, "cakes", feed={})
    run(4, "cakes", page=cli.nzfetch.Blocked("403"))
    run(5, "cakes", feed=cli.nzfetch.FetchError("timeout"))
    limit = cli.nzfetch.RateLimited("429", retry_after="45")
    assert run(4, "cakes", feed=limit)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(ROOT)
    if report["ok"]:
        checks()
        report["checks"].extend(["sizes", "market and paging", "partial collections", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
