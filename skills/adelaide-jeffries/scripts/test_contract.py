#!/usr/bin/env python3
"""Exercise shop completeness and product identity offline."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import re
import sys
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAND_SLUG, SAND, SHOP, fixture_checks, invoke
from contract_test import audit_skill


def checks():
    fixture_checks()
    renamed = SHOP.replace("Forest Mulch", "Gardeners & Growers Mulch")
    row, = invoke("--search", "Gārdener’s—and Growers", pages=[renamed])["results"]
    assert row["name"] == "Jeffries Gardeners & Growers Mulch"
    invoke("--search", " ’ ", expected=2)
    invoke("--search", "missing", expected=2)
    invoke("--search", "soil", SAND_SLUG, expected=2)
    card = re.search(r'<li .*?</li>', SHOP, re.S)[0]
    duplicate = SHOP.replace(card, card * 2).replace("all 2", "all 3")
    data = invoke(pages=[duplicate])
    assert data["meta"]["skipped_positions"] == [1, 2] and data["results"][0]["slug"] == SAND_SLUG
    damaged = card.replace("72.00", "POA").replace("Forest Mulch", "Other").replace("/shop/mulch/", "/shop/soil/")
    ambiguous = duplicate.replace(card, damaged, 1)
    assert invoke(pages=[ambiguous])["meta"]["skipped_positions"] == [1, 2]
    invoke("jeffries-forest-mulch", pages=[ambiguous], expected=6)
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
        assert cli.main([]) == 0
        assert "Skipped 2" in err.getvalue() and "Jeffries Forest Mulch" in err.getvalue()
    for arg in ("", "no-such-product", "a/b", "--page"):
        invoke(arg, expected=2)
    for page in ("", SHOP.replace("all 2", "all 3"), SHOP[:-12], SHOP + '<link rel="next">',
                 SHOP.replace("2025-", "2099-"), SHOP.replace("jeffries-forest-mulch", SAND_SLUG)):
        invoke(pages=[page], expected=6)
    for broken in (SHOP.replace("72.00", ""), SHOP.replace("72.00", "72.00 - 82.00"),
                   SHOP.replace("https://jeffries.com.au/home-gardening/shop/mulch", "https://example.org")):
        data = invoke(pages=[broken])
        assert data["meta"]["partial"] and data["meta"]["skipped_positions"] == [1]
        assert data["meta"]["skipped"][0]["name"] == "Jeffries Forest Mulch"
        assert invoke("--search", "forest", pages=[broken], expected=6)["meta"]["skipped_count"] == 1
        assert data["results"][0]["slug"] == SAND_SLUG
        invoke("jeffries-forest-mulch", pages=[broken], expected=6)
    for change in (SAND.replace("36.00", "35.00"), SAND.replace(SAND_SLUG, "different"),
                   SAND.replace("Sandy Soil", "Special Soil"), SAND.replace("per unit", "bag"), SAND[:-12]):
        invoke(SAND_SLUG, pages=[SHOP, change], expected=6)
    other = SAND.replace("1/2 Tonne for this product", "depending on the product")
    for page in (other, SAND.replace("</html>", "1 UNIT = 0.76m³**</html>")):
        data = invoke(SAND_SLUG, pages=[SHOP, page])
        assert data["meta"]["partial"] and data["results"][0]["quantity_per_unit"] is None
    precise = other.replace("</html>", "1 UNIT = 1/2 TONNE**</html>")
    assert invoke(SAND_SLUG, pages=[SHOP, precise])["results"][0]["quantity_per_unit"] == "1/2 TONNE"
    for label in ("1/2", "1/2 TO\ufffdNE", "depending on product"):
        doc = invoke(SAND_SLUG, pages=[SHOP, precise.replace("1/2 TONNE", label)])
        assert doc["meta"]["partial"] and doc["results"][0]["quantity_per_unit"] is None
    changed = SHOP.replace("woocommerce-LoopProduct-link", "unknown", 1)
    doc = invoke(pages=[changed])
    assert doc["meta"]["skipped_positions"] == [1] and doc["meta"]["returned"] == 1
    paged = SHOP.replace("</html>", "<a rel='next' href='page/2'>Next page</a></html>")
    invoke(pages=[paged], expected=6)
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke(SAND_SLUG, pages=[SHOP, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="20")], expected=4)
    assert limited["error"]["retry_after"] == "20"


def check_label():
    second = "https://jeffries.com.au/wp-content/uploads/2021/10/Trailer-icon-6x4-1-300x144.png"
    alternate = re.sub(r"<em>.*?</em>", f'<img src="{second}">', SAND, flags=re.S)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"graphic", "image/png", second)), patch.object(
            cli.hashlib, "sha256") as sha:
        sha.return_value.hexdigest.return_value = "e9943855f4721b66a29ae86da829cabf3fb1ddc2618efe9597df43fe1badbac7"
        row, = invoke(SAND_SLUG, pages=[SHOP, alternate])["results"]
        assert row["quantity_per_unit"] == "0.76m³" and row["unit_image_url"] == second
        sha.return_value.hexdigest.return_value = cli.UNIT_DIGEST
        assert invoke(SAND_SLUG, pages=[SHOP, alternate])["meta"]["partial"]
    image = b"synthetic volume label"
    label = f'<img src="{cli.UNIT_LABEL}">'
    page = re.sub(r"<em>.*?</em>", label, SAND, flags=re.S)
    reply = (image, "image/jpeg", cli.UNIT_LABEL)
    with patch.object(cli, "UNIT_DIGEST", hashlib.sha256(image).hexdigest()), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=reply) as get:
        for description in ("", "1 unit on our online store is equivalent to one trailer OR 1/2 Tonne (depending on the product)"):
            doc = invoke(SAND_SLUG, pages=[SHOP, page.replace(label, label + description)])
            row, = doc["results"]
            assert row["quantity_per_unit"] == "0.76m³" and row["unit_image_url"] == cli.UNIT_LABEL
            assert not doc["meta"]["partial"]
        assert get.call_count == 2
        with patch.object(cli, "lookup", return_value=doc), redirect_stdout(io.StringIO()) as out:
            assert cli.main([SAND_SLUG]) == 0
            assert cli.UNIT_LABEL in out.getvalue()
        get.reset_mock()
        for changed in (page.replace("woo--product_short_description", "other"),
                        page.replace(label, label + "One unit is 500kg"),
                        page.replace(label, label + "500 kg per unit"),
                        page.replace(label, "<!--" + label + "-->"),
                        page.replace(label, label * 2)):
            assert invoke(SAND_SLUG, pages=[SHOP, changed])["meta"]["partial"]
        get.assert_not_called()
        get.side_effect = [(b"changed", "image/jpeg", cli.UNIT_LABEL), (image, "image/jpeg", cli.SHOP),
                           cli.nzfetch.FetchError("unavailable")]
        for _ in range(3):
            doc = invoke(SAND_SLUG, pages=[SHOP, page])
            assert doc["meta"]["partial"] and doc["results"][0]["quantity_per_unit"] is None
        assert get.call_count == 3


def check_empty():
    blank = re.sub(r"<li .*?</li>", "", SHOP, flags=re.S).replace("Showing all 2", "Showing all 0")
    invoke(pages=[blank], expected=6)
    invoke(pages=[(ROOT / "tests/fixtures/missing-page.html").read_text()], expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SHOP.encode(), "text/html", cli.SHOP + "page/2/")):
        assert cli.lookup([])["error"]["code"] == 6
    listed = cli.SHOP + "jeffries/jeffries-organic-compost/"
    canonical = cli.SHOP + "compost/jeffries-organic-compost/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"product", "text/html", canonical)):
        assert cli.fetch(listed) == "product"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"product", "text/html", canonical + "jeffries-organic-compost/")):
        try:
            cli.fetch(listed)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected product redirect accepted")
    invoke(pages=[SHOP.replace("Showing all 2", "Showing all 0")], expected=6)
    invoke(pages=[blank.replace("</html>", "Shop unavailable</html>")], expected=6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    check_label()
    check_empty()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
