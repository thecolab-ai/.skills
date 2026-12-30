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
    blank = html.replace("2 products", "0 products")
    first = sample()[0]
    for v in first["variants"]:
        v["updated_at"] = "2000-01-01T00:00:00Z"
    second = dict(first, id=1, title="PRE ORDER ONLY", handle="sample",
                  variants=[dict(first["variants"][0], product_id=1, id=12,
                                 title="Default Title", price="0.00", sku=None)])

    def invoke(code, *args, page=html, batches=None, redirect=None, collection="feeders-drinkers"):
        output = io.StringIO()
        if batches is None:
            batches = [{"products": [first]}, {"products": [second]}]
        replies = iter([page, *batches])

        def respond(url, **kwargs):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            body = reply if isinstance(reply, str) else json.dumps(reply)
            return body.encode(), kwargs["accept"], redirect(url) if redirect else url

        with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=respond) as fetch, \
                redirect_stdout(output):
            assert cli.main([collection, *args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        else:
            last = 2 if data["results"] else 1
            assert fetch.call_args.args[0].endswith(f"limit=1&page={last}")
        return data

    empty = {"products": []}
    doc = invoke(0, "--query", "water", page=blank, batches=[empty])
    assert not doc["results"] and "No products listed" in doc["meta"]["warning"]
    with patch.object(cli, "fetch", side_effect=[blank, empty]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["feeders-drinkers"]) == 0 and "No products listed" in out.getvalue()
    for marker in ("<a rel='next'>Next</a>", '<a href="?page=2">2</a>', "Unable to load",
                   '<a href="/products/test">Test</a>'):
        invoke(6, page=blank.replace("</html>", marker + "</html>"), batches=[empty])
    for batch in ({"products": [first]}, dict(empty, next="page2"), dict(empty, error="Unavailable")):
        invoke(6, page=blank, batches=[batch])
    invoke(6, page="<html>Maintenance</html>")
    invoke(6, redirect=lambda url: url.replace("page=2", "page=1"))
    invoke(6, redirect=lambda url: url.split("?")[0])
    invoke(6, redirect=lambda url: url.replace("drinkers-feeders", "food"))
    invoke(0, redirect=lambda url: url.replace("limit=1&page=2", "page=2&limit=1"))
    all_rows = invoke(0, collection="‘Fēeders–Drinkers’")
    assert all_rows["meta"]["latest_data"] is None
    assert all(r["updated_at"] is None for r in all_rows["results"])
    assert invoke(0, "--query", "Stéel–drinker")["meta"]["returned"] == 2
    invoke(2, "--query", "105-48")
    sized = deepcopy(first)
    sized.update(title="Farmer’s Drinker 3L and 9L", body_html="<p>Automatic waterer</p>")
    sized["variants"][0].update(sku="OL-DA-18-P05", compare_at_price="59.90")
    sized["variants"][1].update(compare_at_price="12.00")
    feed = [{"products": [sized]}, {"products": [second]}]
    match = invoke(0, "--query", "‘ŌL–DA–18–P05’", batches=feed)
    assert len(match["results"]) == 1 and match["results"][0]["compare_at_price_nzd"] == "59.90"
    match = invoke(0, "--query", "farmers 9 L", batches=feed)
    assert [r["option"] for r in match["results"]] == ["9L"] and not match["meta"]["description_match"]
    assert match["results"][0]["compare_at_price_nzd"] is None
    assert invoke(0, "--query", "‘9–L’", batches=feed)["results"] == match["results"]
    match = invoke(0, "--query", "automatic 3 litres", batches=feed)
    assert match["meta"]["description_match"] and [r["option"] for r in match["results"]] == ["3L"]
    assert "description" in match["meta"]["warning"]
    invoke(2, "--query", "auto 3L", batches=feed)
    invoke(2, "--query", "automatic 13L", batches=feed)
    assert invoke(0, "--query", sized["title"], batches=feed)["meta"]["returned"] == 2
    mesh = deepcopy(first)
    mesh.update(title="Mesh Drinker")
    mesh["variants"][0].update(title="400ml", sku="OL-MDF-400G")
    mesh["variants"][1].update(title="1400ml", sku="OL-MDF-1400G")
    small = dict(second, title="V Feeder/ Drinker 400mls")
    packs = [{"products": [mesh]}, {"products": [small]}]
    for query in ("MDF-400G", "mesh MDF–400G", "OL-MDF-400G", "OL MDF 400G"):
        assert [r["sku"] for r in invoke(0, "--query", query, batches=packs)["results"]] == ["OL-MDF-400G"]
    for query in ("400ml", "400 mls"):
        assert [r["option"] for r in invoke(0, "--query", query, batches=packs)["results"]] == ["400ml", None]
    assert invoke(0, "--query", "order", batches=feed)["meta"]["returned"] == 1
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
        assert partial["meta"]["returned"] == 2 and first["title"] in partial["meta"]["skipped"][0]
        assert "3L" in partial["meta"]["skipped"][0]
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
