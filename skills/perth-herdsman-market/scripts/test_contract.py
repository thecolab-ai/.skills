#!/usr/bin/env python3
"""Exercise synthetic store responses without collecting catalogue content."""
import html
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ITEM = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
OFFER = dict(url=ITEM["permalink"], priceCurrency="AUD", availability="http://schema.org/InStock",
             lowPrice="12.00", highPrice="22.25", offerCount="2", **{"@type": "AggregateOffer"})
OPTIONS = [dict(variation_id=n, attributes={"attribute_pack": label}, display_price=value, price_html="",
                is_in_stock=stock, variation_is_active=True, variation_is_visible=True)
           for n, label, value, stock in ((112, "Large", 22.25, True), (111, "Small", 12, False))]


def page(offer=OFFER, variants=OPTIONS, changed="2026-01-05T12:15:00+08:00", extra=""):
    graph = {"@graph": [{"@type": "ItemPage", "dateModified": changed, "url": ITEM["permalink"]},
                        {"@type": "Product", "offers": offer}]}
    form = html.escape(json.dumps(variants))
    return ('<h1>Sample Box</h1><script type="application/ld+json" class="rank-math-schema">'
            + json.dumps(graph) + '</script><select name="attribute_pack">'
            + '<option value="Small">Small</option><option value="Large">Large</option>' + extra
            + f'</select><form data-product_variations="{form}"></form>')


def check_store():
    def run(*args, pages=None, body=page(), fault=None):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=fault or pages or [[ITEM]]), \
                patch.object(cli.nzfetch, "fetch_text", return_value=body):
            return cli.run(list(args) or ["--item", "sample-box"])

    child = dict(id=111, type="variation", parent=110, slug="sample-box", is_password_protected=False)
    assert run(pages=[[child, ITEM]]).get("results") == run()["results"], "extra child variation"
    for other in (dict(child, id=999), dict(child, parent=100), dict(child, slug="other-box"),
                  dict(child, is_password_protected=True), child | {"type": "simple"}):
        assert run(pages=[[ITEM, other]])["error"]["code"] == 6
    assert run(pages=[[ITEM, child, child]])["error"]["code"] == 6
    assert run(pages=[[child]])["error"]["code"] == 6
    api_options = [dict(v, attributes=[{"name": "Box Type", "value": None}]) for v in ITEM["variations"]]
    wildcards = [dict(v, attributes={**v["attributes"], "attribute_box-type": ""}) for v in OPTIONS]
    selector = '<select name="attribute_box-type"><option value="A">A</option></select>'
    body = page(variants=wildcards) + selector
    result = run(pages=[[dict(ITEM, variations=api_options)]], body=body)
    assert result["results"], "unspecified attribute"
    assert result["meta"]["partial"] and "unspecified" in result["meta"]["warning"]
    large = result["results"][0]["variants"][0]
    assert large["options"] == {"pack": "Large", "box-type": None} and large["price_aud"] == "22.25"
    assert run(body=body)["error"]["code"] == 6
    api_options[0]["attributes"][0]["value"] = "A"
    assert run(pages=[[dict(ITEM, variations=api_options)]], body=body)["error"]["code"] == 6
    result = run()
    assert result["meta"]["latest_data"] == "2026-01-05T12:15:00+08:00"
    row, = result["results"]
    assert row["price_min_aud"] == "12.00" and row["price_max_aud"] == "22.25"
    large, small = row["variants"]
    assert large["options"]["pack"] == "Large" and large["price_aud"] == "22.25"
    assert not small["online_in_stock"] and small["price_aud"] == "12.00"
    options = [OPTIONS[0], dict(OPTIONS[1], attributes={"attribute_pack": "1-5kg"},
                                display_price=11.995, price_html="<span>&#36;12.00</span>")]
    extras = '<option value="1-5kg">1.5kg WHOLE</option>'
    partial = run(body=page(dict(OFFER, offerCount="3"), options, extra=extras))
    assert partial["meta"]["partial"] and "3 offers" in partial["meta"]["warning"]
    pack = partial["results"][0]["variants"][1]
    assert pack["price_aud"] == "12.00" and pack["options"]["pack"] == "1.5kg WHOLE"
    assert run(body=page(variants=options))["error"]["code"] == 6
    wrong = [options[0], dict(options[1], price_html="<span>$12.01</span>")]
    assert run(body=page(variants=wrong, extra=extras))["error"]["code"] == 6
    assert run(body=page(variants=options, extra=extras * 2))["error"]["code"] == 6
    old = run(body=page(offer=dict(OFFER, priceValidUntil="2000-01-02")))
    assert old["meta"]["partial"] and "expired on 2000-01-02" in old["meta"]["warning"]
    assert len(old["results"][0]["variants"]) == 2
    for change in (dict(highPrice="22.24"), dict(offerCount="x"), dict(priceCurrency="USD"),
                   dict(availability="http://schema.org/OutOfStock")):
        assert run(body=page(offer=dict(OFFER, **change)))["error"]["code"] == 6
    for options in (OPTIONS[:1], OPTIONS * 2, [OPTIONS[0], dict(OPTIONS[1], display_price=None)],
                    [OPTIONS[0], dict(OPTIONS[1], attributes={})]):
        assert run(body=page(variants=options))["error"]["code"] == 6
    for body in ("", "Access denied", page(changed="2999-01-01T10:00:00+08:00")):
        assert run(body=body)["error"]["code"] == 6
    for change in (dict(prices={}), dict(is_in_stock="no"), dict(variations=[])):
        assert run(pages=[[dict(ITEM, **change)]])["error"]["code"] == 6
    search = ["--search", "box"]
    full = [dict(ITEM, id=n) for n in range(1, 26)]
    many = run(*search, pages=[full, [ITEM]])
    assert many["meta"]["total"] == 26 and many["meta"]["price_updated_at"] is None
    assert run(*search, pages=[full, full])["error"]["code"] == 6
    def total(count, **changes):
        return dict({"status": 200, "headers": {"X-WP-Total": count}, "body": []}, **changes)
    for args in (search, ()):
        empty = run(*args, pages=[[], total(0)])
        assert empty["results"] == [] and empty["meta"]["total"] == 0 and not empty["meta"]["partial"]
        for unproven in ([], {}, total(3), total(None), total(False), total(0, status=500), total(0, body=[ITEM]),
                         total(0, headers={}), total(0, error="Service unavailable")):
            assert run(*args, pages=[[], unproven])["error"]["code"] == 6
    assert run(*search, pages=[full, [], total(25)])["meta"]["total"] == 25
    assert run(*search, pages=[full, [], total(40)])["error"]["code"] == 6
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=empty):
        assert_empty_text(cli.main, [], "In-store range unknown")
    for bad in ({}, {"code": "error", "message": "Service unavailable"}, None):
        assert run(*search, pages=[bad])["error"]["code"] == 6
    assert run("--search", "  ")["error"]["code"] == 2
    assert run("--item", "../cart")["error"]["code"] == 2
    assert run(fault=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run(fault=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(fault=limited)["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from contract_test import run_contract_test
    check_store()
    raise SystemExit(run_contract_test(ROOT))
