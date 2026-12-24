#!/usr/bin/env python3
"""Offline Chook Manor CLI checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, fixture
from contract_test import run_contract_test


def check():
    fixture()
    html = ('<link rel="canonical" href="https://chookmanor.co.nz/collections/drinkers-feeders">'
            '<script>Shopify.currency = {"active":"NZD","rate":"1.0"};</script>'
            '<p id="CollectionProductCount" class="collection-product-count" role="status">'
            '2 products\n</p></html>')
    first = sample()[0]
    for v in first["variants"]:
        v["updated_at"] = "2000-01-01T00:00:00Z"
    second = dict(first, id=1, title="PRE ORDER ONLY", handle="sample",
                  variants=[dict(first["variants"][0], product_id=1, id=12,
                                 title="Default Title", price="0.00", sku=None)])

    def invoke(code, *args, page=html, batches=None):
        output = io.StringIO()
        if batches is None:
            batches = [{"products": [first]}, {"products": [second]}]
        with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli.nzfetch, "fetch_text", return_value=page), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=batches) as fetch, redirect_stdout(output):
            assert cli.main(["feeders-drinkers", *args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        else:
            assert fetch.call_args.args[0].endswith("limit=1&page=2")
        return data

    all_rows = invoke(0)
    assert all_rows["meta"]["latest_data"] is None
    assert all(r["updated_at"] is None for r in all_rows["results"])
    assert invoke(0, "--query", "Stéel–drinker")["meta"]["returned"] == 2
    invoke(2, "--query", "105-48")
    assert all_rows["meta"]["verified_options"] == 3 and not all_rows["meta"]["partial"]
    assert all_rows["results"][-1]["price_nzd"] is None
    assert invoke(0, "--query", "STEEL 10549")["results"][0]["available_online"] is False
    assert invoke(0, "--query", "pre order")["results"][0]["option"] is None
    invoke(2, "--query", "no-match")
    invoke(2, "--query", "")
    invoke(2, "--page", "2")
    for changed in (html[:-8], html.replace("CollectionProductCount", "Count"), html.replace("NZD", "USD")):
        invoke(6, page=changed)
    for batch in ([], [first], None):
        invoke(6, batches=[{"products": [first]}, {"products": batch}])
    for key, value in (("price", "$4"),
                       ("product_id", 9), ("available", "false")):
        broken = deepcopy(first)
        broken["variants"][0][key] = value
        pages = [{"products": [broken]}, {"products": [second]}]
        partial = invoke(0, batches=pages)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["returned"] == 2
        invoke(6, "--query", "10548", batches=pages)
    for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="7"), 4)):
        assert invoke(code, batches=[exc])["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
