#!/usr/bin/env python3
"""Verify product flags, pagination and refusal paths offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def total(count, **changes):
    return dict({"status": 200, "headers": {"X-WP-Total": count, "X-WP-TotalPages": 0}, "body": []}, **changes)


def run(page, code, *args, confirm=None):
    output = StringIO()
    replies = [page] if confirm is None else [page, confirm]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies) as fetch, redirect_stdout(output):
        assert cli.main(["search", "pump+", "--json", *args]) == code
    result = json.loads(output.getvalue())
    if fetch.called:
        assert fetch.call_count == len(replies)
        assert result["meta"]["source_url"] == fetch.call_args_list[0].args[0]
        if confirm is not None:
            assert fetch.call_args.args[0] == result["meta"]["source_url"] + "&_envelope=1"
        assert "search=pump%2B" in result["meta"]["source_url"]
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    products = [dict(SAMPLE, id=i+1) for i in range(6)]
    first = run(products, 0)["meta"]
    assert first["next_page"] == 2 and first["total"] is None and first["returned"] == 5
    second = run(products[-1:], 0, "--page", "2")["meta"]
    assert "offset=5&" in second["source_url"] and second["partial"] and second["paging_complete"]
    assert second["total"] == 6 and second["next_page"] is None
    back = dict(SAMPLE, is_on_backorder=True,
                stock_availability={"class": "available-on-backorder", "text": "~2 weeks delivery"})
    assert run([back], 0)["results"][0]["availability"] == "available-on-backorder"
    sale = dict(SAMPLE, on_sale=True, prices=dict(SAMPLE["prices"], regular_price="2500"))
    assert run([sale], 0)["results"][0]["regular_nzd"] == "25.00"
    assert "Stock unknown" in run([], 0, confirm=total(0))["meta"]["note"]
    for unproven in ([], {}, total(3), total(None), total(False), total(0, status=500), total(0, body=[SAMPLE]),
                     total(0, headers={}), total(0, error="Service unavailable")):
        run([], 6, confirm=unproven)
    run([], 2, "--page", "2", confirm=total(5))
    run([], 6, "--page", "2", confirm=total(6))
    from contract_test import assert_empty_text
    with patch.object(cli.nzfetch, "fetch_json", side_effect=lambda url, **kw: total(0) if "_envelope" in url else []):
        assert_empty_text(cli.main, ["search", "sample"], "Stock unknown")
    run([], 2, "--page", "0")
    run([SAMPLE, SAMPLE], 6)
    assert run([SAMPLE], 0)["results"][0]["sku"] is None
    item = dict(SAMPLE, sku="AB123")
    for result, code in (([item], 0), ([SAMPLE], 6), ([dict(item, sku="ab12")], 6),
                         ([item, dict(item, id=102)], 6), ([], 0)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[result, total(0)]) as fetch:
            data = cli.lookup(["sku", "AB123"])
            assert "sku=AB123&" in fetch.call_args.args[0]
            assert data.get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_json") as fetch:
        assert cli.lookup(["sku", "a,b"])["error"]["code"] == 2
        assert cli.lookup(["sku", "example", "--page", "2"])["error"]["code"] == 2
        fetch.assert_not_called()
    for change in (dict(sku=None), dict(is_in_stock=False), dict(is_on_backorder=1),
                   dict(is_password_protected=True), dict(on_sale=True), dict(stock_availability=None)):
        run([dict(SAMPLE, **change)], 6)
    for change in (dict(currency_code="AUD"), dict(currency_minor_unit=3), dict(price=""), dict(price_range={})):
        run([dict(SAMPLE, prices=dict(SAMPLE["prices"], **change))], 6)
    run({}, 6)
    run(cli.nzfetch.FetchError("timeout"), 5)
    run(cli.nzfetch.Blocked("blocked"), 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(limited, 4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["product flags", "pagination", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
