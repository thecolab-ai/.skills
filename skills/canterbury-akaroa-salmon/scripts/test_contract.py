#!/usr/bin/env python3
"""Offline catalogue checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill

SHOP = (Path(__file__).resolve().parents[1] / "tests/fixtures/shop.html").read_text()


def invoke(*args, expected=0, pages=(SAMPLE,), shop=SHOP, redirect=None):
    output = io.StringIO()
    replies = iter([*pages, shop])

    def respond(url, **kwargs):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        body = reply if isinstance(reply, str) else json.dumps(reply)
        return body.encode(), kwargs["accept"], redirect(url) if redirect else url

    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", side_effect=respond):
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    meta = invoke("BOX")["meta"]
    assert meta["oldest_update_over_year_old"] is None and meta["latest_data"] is None
    assert invoke()["results"][0]["variants"][0]["updated_at"] is None
    invoke("missing", expected=2)
    invoke("", expected=2)
    assert invoke("manuka")["meta"]["notices"] == ["Order window closed & dispatch paused"]
    for change in (("NZD", "AUD"), ("1 product", "2 products"), ("sample-box", "old-box"),
                   ("announcement-bar__message", "another"), ("</html>", ""), ("<a ", '<a rel="next" ')):
        invoke(shop=SHOP.replace(*change), expected=6)
    invoke(shop=cli.nzfetch.FetchError("timeout"), expected=5)
    shop = SHOP.replace("1 product", "0 products").replace('<a href="/products/sample-box">Sample</a>', "")
    zero = invoke("box", pages=[{"products": []}], shop=shop)
    assert zero["results"] == [] and zero["meta"]["pages_with_products"] == 0
    with patch.object(cli, "lookup", return_value=zero), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No products listed" in out.getvalue()
    for extra in ("Unable to load products", "<a href='?page=2'>2</a>", "<a href='/products/sample-box'>Box</a>"):
        invoke(pages=[{"products": []}], shop=shop.replace("</html>", extra + "</html>"), expected=6)
    invoke(pages=[{"products": [], "next": 2}], shop=shop, expected=6)
    invoke(pages=[{"products": []}], shop=shop.replace("<span", "<!--<span").replace("</span>", "</span>-->"), expected=6)
    invoke(pages=[{"products": []}], expected=6)
    invoke(pages=["<html>Maintenance</html>"], expected=6)
    invoke(redirect=lambda url: url.split("?")[0], expected=6)
    invoke(redirect=lambda url: url.replace("/collections/all", "/"), expected=6)
    invoke(redirect=lambda url: url.replace("limit=250&page=1", "page=1&limit=250"))
    invoke(pages=[{"products": SAMPLE["products"] * 2}], expected=6)
    invoke(pages=[{}], expected=6)
    for change in ({"available": "false"}, {"price": "25"}, {"option1": None},
                   {"id": -1}, {"position": True}):
        bad = deepcopy(SAMPLE)
        bad["products"][0]["variants"][0].update(change)
        partial = invoke(pages=[bad])
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "0.4kg" in partial["meta"]["skipped"][0]
        assert [v["id"] for v in partial["results"][0]["variants"]] == [102]
        invoke("400g", pages=[bad], expected=6)
    repeated = deepcopy(SAMPLE)
    repeated["products"][0]["variants"][0]["id"] = 102
    invoke(pages=[repeated], expected=6)
    for term in ("box sample", "Mānuka ‘Sample’"):
        assert len(invoke(term)["results"][0]["variants"]) == 2
    skin = deepcopy(SAMPLE)
    skin["products"][0]["title"] = "Salmon Skin Off Fillet"
    invoke("skin on", pages=[skin], expected=2)
    invoke("skin-on fillet", pages=[skin], expected=2)
    assert invoke("mon skin", pages=[skin])["meta"]["returned"] == 1
    skin["products"][0]["title"] = "Salmon Portion (Skin On)"
    assert invoke("on skin 500g", pages=[skin])["results"][0]["variants"][0]["id"] == 102
    for term in ("500g", "500 g box", "manuka 0.500kg"):
        variant, = invoke(term)["results"][0]["variants"]
        assert variant["options"] == {"Weight (approximate)": "0.5kg"}
    invoke("50g", expected=2)
    invoke("0.000kg", expected=2)
    pack = deepcopy(SAMPLE)
    pack["products"][0]["title"] = "Example 2x130g"
    assert invoke("130 g", pages=[pack])["results"][0]["title"] == "Example 2x130g"
    for query in ("2 x 130 g", "2×130g"):
        assert invoke(query, pages=[pack])["results"][0]["title"] == "Example 2x130g"
    invoke("30g", pages=[pack], expected=2)
    ranged = json.loads(json.dumps(SAMPLE).replace("0.4kg", "0.3-0.4kg"))
    assert invoke("0.3–0.4kg", pages=[ranged])["results"][0]["variants"][0]["id"] == 101
    invoke("400g", pages=[ranged], expected=2)
    for query in ("300-400g", "300 g – 400 g", "0.300–0.400 kg"):
        variant, = invoke(query, pages=[ranged])["results"][0]["variants"]
        assert variant["id"] == 101
    grams = json.loads(json.dumps(SAMPLE).replace("0.4kg", "700-900g"))
    assert invoke("0.7–0.9kg", pages=[grams])["results"][0]["variants"][0]["id"] == 101
    invoke("900g", pages=[grams], expected=2)
    mixed = deepcopy(SAMPLE)
    mixed["products"].append({"title": "Damaged", "handle": "damaged"})
    shop = SHOP.replace("1 product", "2 products").replace("</html>", '<a href="/products/damaged">Damaged</a></html>')
    partial = invoke(pages=[mixed], shop=shop)
    assert partial["meta"]["total"] == 2 and partial["meta"]["returned"] == 1
    assert partial["meta"]["skipped_count"] == 1 and "Damaged" in partial["meta"]["skipped"][0]
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped | 1" in out.getvalue() and "Damaged" in out.getvalue()
    invoke("Damaged", pages=[mixed], shop=shop, expected=6)
    invoke(pages=[mixed], shop=shop.replace("damaged", "wrong"), expected=6)
    other = deepcopy(SAMPLE)
    other["products"][0]["variants"].pop()
    invoke(pages=[other], expected=6)
    invoke(expected=4, pages=[cli.nzfetch.Blocked("403")])
    data = invoke(expected=4, pages=[cli.nzfetch.RateLimited("429", retry_after="60")])
    assert data["error"]["retry_after"] == "60"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("options, catalogue paging, prices, timestamps and network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
