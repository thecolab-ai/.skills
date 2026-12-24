#!/usr/bin/env python3
"""Deterministic collection, variant and failure checks."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import sys
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, SAMPLE, fixture_checks, run
from contract_test import audit_skill


@patch.object(cli, "datetime", wraps=datetime)
def checks(clock):
    clock.now.return_value = datetime(2026, 12, 24, tzinfo=timezone.utc)
    fixture_checks()
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as page, patch.object(
            cli.nzfetch, "fetch_json", return_value=SAMPLE) as feed:
        for args in (["nylon"], ["pla", "--search", " "], ["petg", "--page", "2"]):
            assert run(*args)[0] == 2
        page.assert_not_called()
        for old, new in (("AUD", "USD"), ('"AU"', '"NZ"'), ("</html>", ""), ("pla-filament", "abs-filaments"),
                         ("count", "total"), ("1,", "251,")):
            page.return_value = PAGE.replace(old, new)
            assert run("pla")[0] == 6
        feed.assert_not_called()
        page.return_value = PAGE.replace("1,", "2,")
        assert run("pla")[0] == 6
        page.return_value = PAGE.replace("1,", "0,")
        feed.return_value = {"products": []}
        code, empty = run("pla")
        assert code == 0 and empty["results"] == [] and empty["meta"]["total_products"] == 0
        from contract_test import assert_empty_text
        with patch.object(cli, "lookup", return_value=empty):
            assert_empty_text(cli.main, [], "Availability is unknown")
        feed.return_value = {"products": [], "errors": "Not loaded"}
        assert run("pla")[0] == 6
        feed.return_value = {"products": []}
        for extra in ("<link rel='next' href='?page=2'>", "<p>Unable to load products</p>"):
            page.return_value = PAGE.replace("1,", "0,").replace("</html>", extra + "</html>")
            assert run("pla")[0] == 6
        page.return_value = PAGE
        feed.return_value = SAMPLE
        assert run("pla", "--search", "Cóld–White")[1]["results"][0]["updated_at"] is None
        assert run("pla", "--search", "no matches")[0] == 2
        for bad in (None, {}, {"products": []}, {"products": [None]}, {"products": [{"variants": []}]}):
            feed.return_value = bad
            assert run("pla")[0] == 6
        for key, value in (("price", ""), ("price", "0.00"), ("price", 14), ("price", "12.3"),
                           ("available", 1), ("available", "false"), ("title", "Red"), ("product_id", 9),
                           ("updated_at", "broken"), ("updated_at", "2999-12-23T00:00:00+11:00")):
            feed.return_value = deepcopy(SAMPLE)
            feed.return_value["products"][0]["variants"][0][key] = value
            code, data = run("pla")
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0]["variant_id"] == 25568980361
            assert [r["sku"] for r in data["results"]] == ["PLA0102"]
            assert run("pla", "--search", "PLA0101")[0] == 6
        feed.return_value = deepcopy(SAMPLE)
        product = feed.return_value["products"][0]
        product["variants"][0]["id"] = 2
        assert run("pla")[0] == 6
        product["variants"].pop()
        assert run("pla")[1]["meta"]["skipped"][0]["missing_options"] == ["Cold White"]
        product["variants"][0]["sku"] = None
        assert run("pla")[1]["results"][0]["sku"] is None
        product["handle"] = "../invalid"
        assert run("pla")[0] == 6
        feed.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        code, data = run("pla")
        assert code == 4 and data["error"]["retry_after"] == "45"
        page.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("pla")[0] == 5
        page.side_effect = cli.nzfetch.Blocked("403")
        assert run("pla")[0] == 4


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
