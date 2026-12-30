#!/usr/bin/env python3
"""Offline shop listing and error contracts."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixture
from contract_test import run_contract_test


def invoke(status, page=SAMPLE, *args):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == status, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if status:
        assert data["error"]["code"] == status and data["results"] == []
    return data


def check():
    fixture()
    reordered = SAMPLE.replace("<h3 class=", '<h3 lang="en" class=')
    assert invoke(0, reordered)["results"] == invoke(0)["results"]
    data = invoke(0, SAMPLE, "--query", "SECONDS Hass")
    assert data["meta"]["returned"] == 1 and data["meta"]["total_boxes"] == 2
    assert data["meta"]["price_date"] is None and data["meta"]["gst_included"]
    out = SAMPLE.replace('stock="0 ', 'stock="1 ').replace("Shop now", "OUT OF STOCK")
    assert invoke(0, out)["results"][0]["listing_state"] == "OUT OF STOCK"
    invoke(2, SAMPLE, "--query", "not a box")
    invoke(2, SAMPLE, "--query", "")
    invoke(2, SAMPLE, "--page", "2")
    for bad in ("", SAMPLE[:-12], SAMPLE.replace("avotree-avocado-card-title", "unknown"),
                SAMPLE.replace("</main>", 'Load more</main>'), SAMPLE.replace("shop-avocados", "wrong"),
                SAMPLE.replace("avotree-price-sale", "other"), SAMPLE.replace("Top Notification Link", "other")):
        invoke(6, bad)
    for old, new in (("avotree-avocado-card-title", "unknown"), ("data-item-title", "unknown"),
                     ("around", "ar\ufffdund"), ("Shop now", "OUT OF STOCK"), ("32.00", "24.00"), ("$25.60", "$25.61"), ("$25.60", "$0.00"),
                     ("avotree-price-sale", "unknown"), ("hass-32-seconds-box", "../other")):
        page = SAMPLE.replace(old, new, 1)
        result = invoke(0, page)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert "$32 Hass Seconds Box" in result["meta"]["skipped"][0]
        assert result["results"][0]["variety"] == "Reed"
        invoke(6, page, "--query", "Hass")
    broken = invoke(0, SAMPLE.replace("/product/vouchers/", "/product/other/"))
    assert len(broken["results"]) == 2 and "Gift Voucher" in broken["meta"]["skipped"][0]
    assert broken["meta"]["total_boxes"] == 2
    start = SAMPLE.index('<div class="avotree-item-product')
    end = SAMPLE.index('<div class="avotree-item-product', start + 1)
    duplicate = invoke(0, SAMPLE[:end] + SAMPLE[start:])
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == invoke(0, SAMPLE, "--query", "Reed")["results"]
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("down"))
    assert invoke(4, cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


def check_empty_results():
    start = SAMPLE.index('<div class="avotree-item-product')
    end = SAMPLE.index("</div></main>")
    empty = SAMPLE[:start] + SAMPLE[end:]
    assert invoke(0, empty)["results"] == []
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No avocado boxes listed" in out.getvalue()
    invoke(6, empty.replace("<main>", '<main><a href="/product/hass/">Hass</a>'))
    invoke(6, empty.replace("<main>", "<main>Unable to load"))
    invoke(6, SAMPLE.replace("</html>", '<link REL = next href="?offset=12"></html>'))
    vouchers = (Path(__file__).resolve().parents[1] / "tests/fixtures/voucher.html").read_text()
    assert invoke(0, vouchers)["results"] == []
    # An image link can be correct even when the heading points to a different product.
    wrong = vouchers.replace("/product/vouchers/", "/product/hass/")
    invoke(6, wrong.replace("<h3", '<a href="https://theavotree.co.nz/product/vouchers/">Image</a><h3'))
    invoke(6, vouchers.replace("Gift Voucher", "Hass Box"))
    invoke(6, vouchers.replace("/product/vouchers/", "/product/unknown/"))
    for bad in (SAMPLE.replace("avotree-item-product", "other"), empty.replace("</div>", "Unavailable</div>"),
                empty.replace("</main>", "<a rel='next'></a></main>")):
        invoke(6, bad)


def check_sizes():
    sizes = SAMPLE.replace("$32 Hass", "60 Hass").replace("$26 Reed", "6 Reed")
    assert [r["box"] for r in invoke(0, sizes, "--query", "6")["results"]] == ["6 Reed Avocado Box"]
    invoke(2, SAMPLE, "--query", "$3")
    for query in ("5kg seconds", "‘Hāss’–5 kg"):
        assert invoke(0, SAMPLE, "--query", query)["results"][0]["box"] == "$32 Hass Seconds Box"
    invoke(2, SAMPLE.replace("5kg", "4.5kg"), "--query", "5kg")
    assert invoke(0, SAMPLE.replace("5kg", "5 kg"), "--query", "5kg")["meta"]["returned"] == 1
    assert invoke(0, SAMPLE.replace("5kg", "4.5kg"), "--query", "4.5kg")["meta"]["returned"] == 1
    labelled = SAMPLE.replace("$32 Hass", "5kg Hass").replace("around 5kg", "Seconds")
    assert invoke(0, labelled, "--query", "5kg Hass")["meta"]["returned"] == 1
    invoke(2, labelled.replace("5kg Hass", "15kg Hass"), "--query", "5kg")


def check_redirects():
    url = cli.URL
    reply = (b"page", "text/html")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_text(url)


if __name__ == "__main__":
    check_sizes()
    check_redirects()
    check_empty_results()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
