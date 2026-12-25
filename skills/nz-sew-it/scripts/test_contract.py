#!/usr/bin/env python3
"""Offline checks for Sew It option identities, prices and coverage."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SEARCH, PRODUCT, TODAY, check_fixture
from contract_test import audit_skill


def run(args, code, page=PRODUCT):
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


@patch.object(cli.nztime, "now", return_value=TODAY)
def checks(_now):
    check_fixture()
    search = ["suggest", "needle"]
    item = ["product", "thread"]
    assert run(search, 0, SEARCH)["meta"]["total"] is None
    run(search, 0, '{"resources":{"results":{"products":[]}}}')
    run(search, 6, "{}")
    for changed in ('{"resources":{"results":{"products":[]}},"error":{"message":"Service unavailable"}}',
                    '{"resources":{"results":{"products":[],"next":"/search/suggest.json?page=2"}}}',
                    '{"resources":{"errors":["down"],"results":{"products":[]}}}'):
        run(search, 6, changed)
    run(item, 6, PRODUCT.replace("</html>", "<a href='?page=2' class='next'>2</a></html>"))
    assert run(search, 0, SEARCH.replace("title", "unknown", 1))["meta"]["skipped"] == ["suggestion 1"]
    for args in (["suggest", " "], search + ["--page", "2"], ["product", "../wrong"],
                 item + ["--find", " "], item + ["--find", "unknown"]):
        run(args, 2)
    assert run(item + ["--find", "bei"], 0)["results"][0]["sku"] == "C2"
    assert run(item + ["--find", "c1"], 0)["results"][0]["option"] == "Blue"
    for old, new in (("NZD", "AUD"), ("2030", "2020"), ("thread", "other"),
                     ("</html>", ""), ("$9.40", "$12.90"), ("data-label", "caption")):
        run(item, 6, PRODUCT.replace(old, new))
    run(item, 6, PRODUCT.replace('"price"', '"old"') + ' Enquire Now')
    for old, new in (("NZD", "EUR"), ("2030", "2020"), ("OutOfStock", "InStock"), ('"C2"', '"C9"')):
        bad = PRODUCT.replace(old, new, 1)
        result = run(item, 0, bad)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["variant=2"]
        assert result["meta"]["returned"] == 1 and result["results"][0]["sku"] == "C1"
    run(item + ["--find", "beige"], 6, bad)
    commented = PRODUCT.replace("<span", "<!--<span", 1).replace("</span>", "</span>-->", 1)
    renamed = PRODUCT.replace("data-label=", "old-data-label=", 1)
    for changed in (commented, renamed):
        result = run(item, 0, changed)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["variant=1"]
        assert [row["option"] for row in result["results"]] == ["Beige"]
        run(item + ["--find", "Blue"], 6, changed)
    duplicate = PRODUCT.replace("</div>", PRODUCT[PRODUCT.index("<span"):PRODUCT.index("</span>")+7] + "</div>")
    assert run(item, 0, duplicate)["meta"]["skipped_count"] == 2
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=bad), redirect_stdout(out):
        assert cli.main(item) == 0
    assert "Partial" in out.getvalue() and "Skipped 1 variant=2" in out.getvalue()
    run(search, 4, cli.nzfetch.Blocked("403"))
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    error = run(item, 2, missing)["error"]
    assert error["type"] == "invalid_input" and error["message"] == "Product not found"
    run(search, 5, missing)
    after_wait = cli.nzfetch.FetchError("HTTP 404")
    after_wait.status = 404
    after_wait.asked_to_wait = True
    run(item, 5, after_wait)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(search, 4, limited)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["suggestions", "variant joins", "price dates", "failure handling"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
