#!/usr/bin/env python3
"""Exercise the CLI against two small storefront samples."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


class FixtureTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 23, 10, 40, tzinfo=timezone.utc)


@patch.object(cli, "datetime", FixtureTime)
def check_fixtures():
    payload = json.loads((FIXTURES / "source-sample.json").read_text(encoding="utf-8"))
    item, hidden = payload["products"]
    page = (FIXTURES / "product.html").read_text(encoding="utf-8")
    index = ('<html><meta property="og:url" content="https://www.themeatbox.co.nz/collections/beef">'
             '<div class="filter-inner__item count-products-js"><span>2</span> Products</div></html>')
    detail = ["product", "beef", item["handle"]]
    listing = ["list", "beef"]

    def run(args, code=0, feeds=None, pages=None):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=pages or [index, page]), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=feeds or [payload]) as fetch, \
                redirect_stdout(out):
            actual = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"].startswith(cli.ROOT)
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"]
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"]) == 1
        assert data["meta"]["excluded"] == 1
        if data["meta"]["pages"] == 2:
            assert fetch.call_args.args[0].endswith("page=2")
        return data["results"][0]

    assert run(detail)["pack_label"] == "500g"
    assert run(listing + ["--search", "MINCE"])["price_nzd"] == "12.39"
    run(["list", "other"], 2)
    run(listing + ["--search", "absent"], 2)
    run(["product", "beef", hidden["handle"]], 2)
    run(listing, 6, [{"products": []}])
    run(listing, 6, [{"products": [item]}])
    run(listing, 6, pages=[index.replace("Products", "Items")])
    run(detail, 6, pages=[index, page.replace("12.39", "1.99")])
    run(detail, 6, pages=[index, page.replace("InStock", "OutOfStock")])
    with patch.object(cli, "LIMIT", 1):
        first = {"products": [item]}
        assert run(listing, feeds=[first, {"products": [hidden]}])["listed_available"]
        run(listing, 6, [first, first])
    for key, bad in (("price", None), ("available", 1), ("updated_at", "bad"), ("title", "New option")):
        changed = deepcopy(payload)
        changed["products"][0]["variants"][0][key] = bad
        run(listing, 6, [changed])
    older = deepcopy(payload)
    older["products"][0]["variants"][0]["updated_at"] = "2020-01-01T10:00:00+13:00"
    assert "stale" in run(listing, feeds=[older])["warning"]
    run(listing, 4, pages=[cli.nzfetch.Blocked("challenge")])
    run(listing, 5, [cli.nzfetch.FetchError("timeout")])
    error = run(listing, 4, [cli.nzfetch.RateLimited("HTTP 429", retry_after="10")])
    assert error["retry_after"] == "10"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("collection_and_product")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
