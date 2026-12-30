#!/usr/bin/env python3
"""Offline checks for the season guide layout, searches and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/guide.html").read_text(encoding="utf-8")


PRODUCT = (SKILL / "tests/fixtures/product.html").read_text(encoding="utf-8").replace("2027-", "2999-")

def invoke(reply, *args, product=PRODUCT):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[reply, product]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke(PAGE, "--name", "ambro")
    assert code == 0 and data["meta"]["total_varieties"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["season_label"] == "JULY - AUGUST"
    assert invoke(PAGE, "--available")[1]["results"][0]["slug"] == "avocados-hass"
    for query, slug in (("“Hāss–avocados”", "avocados-hass"), ("avocados", "avocados-hass"),
                        ("Ambrosia apple", "apples-ambrosia")):
        row, = invoke(PAGE, "--name", query)[1]["results"]
        assert row["slug"] == slug
    mixed = PAGE.replace("Apples - Ambrosia", "Avocados - Esther")
    assert len(invoke(mixed, "--name", "avocados")[1]["results"]) == 2
    for bad in (PAGE.replace("Remind me", "Order now"), PAGE.replace("JULY - AUGUST", ""),
                PAGE.replace("apples-ambrosia", "avocados-hass", 1),
                PAGE.replace('<div class="tags"><span class="full">', '<div><span class="full">')):
        code, partial = invoke(bad)
        assert code == 0 and partial["meta"]["partial"] and partial["meta"]["total_varieties"] == 2
        assert partial["meta"]["skipped_count"] == 1 and "Ambrosia" in partial["meta"]["skipped"][0]
        assert [r["slug"] for r in partial["results"]] == ["avocados-hass"]
        assert invoke(bad, "--name", "Ambrosia")[0] == 6
    out = io.StringIO()
    with patch.object(cli, "fetch", return_value=PAGE.replace("JULY - AUGUST", "")), redirect_stdout(out):
        assert cli.main([]) == 0
    assert "Partial. Skipped 1 card 2 Apples - Ambrosia" in out.getvalue()
    extra = '<div class="product-box">' + PAGE.split('<div class="product-box">')[-1].split("</section>")[0]
    # A changed wrapper on a later card used to merge it into its neighbour.
    changed = extra.replace("product-box", "product-card").replace("Ambrosia", "Fuji").replace("ambrosia", "fuji")
    assert invoke(PAGE.replace("</section>", changed + "</section>"))[0] == 6
    duplicate = invoke(PAGE.replace("</section>", extra + "</section>"))[1]
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"][0]["slug"] == "avocados-hass"
    unnamed = invoke(PAGE.replace("Avocado - Hass", ""))[1]
    assert "avocados-hass" in unnamed["meta"]["skipped"][0]
    lookup = ("--prices", "avocados-hass")
    code, data = invoke(PAGE, *lookup)
    assert code == 0 and data["meta"]["product_retrieved_at"].endswith("Z")
    row, = data["results"]
    assert row["packs"][1] == {"price_nzd": 55, "pack": "Box of 16", "selected": False}
    assert "pre-order" in row["pre_order_notice"] and "InStock" in row["offer_availability"]
    for damaged in (PRODUCT.replace("55.00", ""), PRODUCT.replace('data-price="55.00"', ""),
                    PRODUCT.replace('data-price="55.00"', 'disabled data-price="55.00"')):
        code, partial = invoke(PAGE, *lookup, product=damaged)
        assert code == 0 and partial["results"][0]["packs"] == row["packs"][:1]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "Box of 16" in partial["meta"]["skipped"][0]
    extra = '<button data-price="65.00" data-saleP="0.00" data-byo="0">Box of 16</button>'
    duplicate = PRODUCT.replace("Box of 16</button>", "Box of 16</button>" + extra)
    code, partial = invoke(PAGE, *lookup, product=duplicate)
    assert code == 0 and partial["results"][0]["packs"] == row["packs"][:1]
    assert partial["meta"]["skipped_count"] == 2 and "Box of 16" in partial["meta"]["skipped"][0]
    code, old = invoke(PAGE, *lookup, product=PRODUCT.replace("2999", "2001"))
    assert not code and "expired" in old["meta"]["warning"] and old["results"][0]["packs"] == row["packs"]
    assert invoke(PAGE, *lookup, product=PRODUCT.replace("2999", "xxxx"))[0] == 6
    # The source puts a trailing space in both the GreyStar h1 and JSON-LD name.
    padded = PRODUCT.replace("Avocados - Hass", "Avocados - Hass ")
    code, data = invoke(PAGE, *lookup, product=padded)
    assert code == 0 and data["results"][0]["product_name"] == "Avocados - Hass"
    assert invoke(PAGE, *lookup, product=padded.replace("Hass ", "GreyStar ", 1))[0] == 6
    for bad in ("", PAGE[:-10],
                PAGE.replace("avocados-hass", "apples-ambrosia"), PAGE.replace("tags", "pagination"),
                PAGE.replace("product-box", "box", 1)):
        assert invoke(bad)[0] == 6
    for bad in ("", PRODUCT[:-10], PRODUCT.replace("0.00", "1.00"),
                PRODUCT.replace("avocados-hass", "another"),
                PRODUCT.replace("NZD", "AUD"), PRODUCT.replace("$35", "$45"),
                PRODUCT.replace("pre-order-message", "notice"), PRODUCT.replace("box-selected", ""),
                PRODUCT.replace("Box of 16", "Box of 8"), PRODUCT.replace('data-price', 'data-was')):
        assert invoke(PAGE, *lookup, product=bad)[0] == 6
    for args in (("--name", " "), ("--name", "unknown"), ("--prices", "apples-ambrosia"),
                 ("--prices", "../another"), ("--prices", "unknown")):
        assert invoke(PAGE, *args)[0] == 2
    assert invoke(PAGE, *lookup, product=cli.nzfetch.Blocked("challenge"))[0] == 4
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


def check_pack_integrity():
    def lookup(product):
        return invoke(PAGE, "--prices", "avocados-hass", product=product)

    # A missing price must not hide a second option for the default size.
    duplicate = PRODUCT.replace("Box of 16", "Box of 8").replace("55.00", "")
    assert lookup(duplicate)[0] == 6
    extra = '<span data-price="10.00">Box of 3</span>'
    assert lookup(PRODUCT.replace("Choose your size", "Choose your size" + extra))[0] == 6
    code, data = lookup(PRODUCT.replace("55.00", "9" * 400 + ".00"))
    assert code == 0 and data["meta"]["skipped_count"] == 1
    assert [p["pack"] for p in data["results"][0]["packs"]] == ["Box of 8"]


def check_empty():
    empty = PAGE.split('<div class="product-box">')[0] + "</section>" + PAGE.split("</section>", 1)[1]
    for args in ([], ["--available"], ["--prices", "avocados-hass"]):
        assert invoke(empty, *args)[0] == 6
    url = "https://twistedcitrus.co.nz/product/avocados-hass"
    for final, code in ((url + "/", 0), (cli.SOURCE_URL, 6), (url + "-other", 6)):
        replies = [(PAGE.encode(), "text/html", cli.SOURCE_URL), (PRODUCT.encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()):
            assert cli.main(["--prices", "avocados-hass", "--json"]) == code
    assert invoke(empty.replace("</html>", "<a rel='next'></a></html>"))[0] == 6
    for rel in ('rel = "next"', 'REL="nofollow NEXT"', 'rel=next'):
        assert invoke(PAGE.replace("</html>", f'<a {rel} href="?page=2">More</a></html>'))[0] == 6
    assert invoke(PAGE.replace("product-box", "changed"))[0] == 6


if __name__ == "__main__":
    check_pack_integrity()
    check_empty()
    import nztime
    assert cli.NZ is nztime.NZ
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
