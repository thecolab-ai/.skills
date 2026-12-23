#!/usr/bin/env python3
"""Offline contract, parser and matching tests. Pages in tests/fixtures/pages.json are trimmed real captures."""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
from pathlib import Path
from unittest import mock
from typing import Any

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))

from contract_test import run_contract_test  # noqa: E402

import cli  # noqa: E402
import matching as m  # noqa: E402
import shops  # noqa: E402

PAGES: dict[str, str] = json.loads((SKILL / "tests" / "fixtures" / "pages.json").read_text(encoding="utf-8"))["pages"]


def getter(changes: dict[str, Any] | None = None):
    """Serve captured pages. ``changes`` maps a URL fragment to replacement text or an exception."""
    def get(url: str, **_: Any) -> str:
        for fragment, value in (changes or {}).items():
            if fragment in url:
                if isinstance(value, Exception):
                    raise value
                return value(PAGES[url]) if callable(value) else value
        assert url in PAGES, f"unexpected request: {url}"
        return PAGES[url]
    return get


def pet(changes: dict[str, Any] | None = None, query: str = "royal canin mini adult 8kg") -> dict[str, Any]:
    return cli.compare(query, kind="pet", limit=2, get=getter(changes))


def baby(changes: dict[str, Any] | None = None) -> dict[str, Any]:
    return cli.compare("skip hop", kind="baby", limit=3, get=getter(changes))


def status(data: dict[str, Any], shop: str) -> dict[str, Any]:
    return next(r for r in data["shops"] if r["shop"] == shop)


def shared(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [g for g in data["results"] if g["matched_by"]]


def raises(kind: type[Exception], call: Any) -> str:
    try:
        call()
    except kind as exc:
        return str(exc)
    raise AssertionError(f"expected {kind.__name__}")


def offer(shop: str, title: str, price: float = 10.0, *, brand: str | None = "Acme", variant: str | None = None, gtin: str | None = None, categories: list[str] | None = None) -> dict[str, Any]:
    return {"shop": shop, "title": title, "variant": variant, "brand": brand, "pack_size": m.parse_size(title, variant), "price_nzd": price,
            "gtin": m.valid_gtin(gtin), "categories": categories or []}


def same(a: dict[str, Any], b: dict[str, Any]) -> str | None:
    assert m.match_basis(a, b) == m.match_basis(b, a)
    return m.match_basis(a, b)


def test_sizes() -> None:
    clear = {
        "Mini Adult Dry Dog Food - 8kg": (1, 8000, "g"),
        "4kg (2 x 2kg Bags)": (2, 2000, "g"),
        "Gravy Pouch 85g x 12": (12, 85, "g"),
        "Jelly Box 12 x 85g": (12, 85, "g"),
        "Fancy Feast Variety Pack | 2 x Pack (50g x 12)": (12, 50, "g"),
        "Puppy Pads 60 x 90cm 2 x 50 Pack": (2, 50, "each"),
        "Puppy training pads 60 x 90cm 25 pack": (1, 25, "each"),
        "Puppy Pads 60cm x 90cm x 2cm 25 Pack": (1, 25, "each"),
        "Puppy Pads 60x90 25 Pack": (1, 25, "each"),
        "Puppy Pads 60cmx90cm 25 Pack": (1, 25, "each"),
        "Pouch 12*85g": (12, 85, "g"),
        "Kibble 2kgx2": (2, 2000, "g"),
        "Fancy Feast 2xPack (50g x 12)": (12, 50, "g"),
        "Dog Coat 2XLarge 2 Pack": (1, 2, "each"),
        "Dog Coat 2XL 2 Pack": (1, 2, "each"),
        "Puppy Food 1 Bag 3kg": (1, 3000, "g"),
        "Shampoo 500mlx2": (2, 500, "ml"),
        "Shampoo 1.5 Litre": (1, 1500, "ml"),
        "Huggies Infant Nappies 4-8kg Size 2 24 Pack": (1, 24, "each"),
        "Huggies Ultra Dry Nappy Pants Size 6 15+kg 12 Pack": (1, 12, "each"),
        "Huggies Essential Nappies Size 6 16+kg 40 Pack": (1, 40, "each"),
        "Huggies Newborn Nappies up to 5kg Size 1 28 Pack": (1, 28, "each"),
        "Wipes 4 x 20 Pack": (4, 20, "each"),
        "Puppy Training Pads | 90 Pack (3 x 30 Packs)": (3, 30, "each"),
    }
    for text, key in clear.items():
        assert m.size_key(m.parse_size(text)) == key, (text, m.parse_size(text))
    for text in ("Mini Ageing 12+ 1.5kg Dry & 12x Wet Bundle", "Pouch 85g 12 Pack", "Mini 2kg Dry Bundle", "Food 2kg and 8kg",
                 # Regression: the first multiplier was dropped, so two cartons were priced as one.
                 "Fancy Feast 2 x 12 x 85g", "Pouch 85g x 12 x 2", "Pouch 2 x (12 x 85g)", "Pouch 12 x 85g x2",
                 "Fancy Feast 2*12*85g", "Fancy Feast 2 * (12 * 85g)", "Fancy Feast 2*(12*85g)", "Pouch (12*85g)*2", "Whiskas Pouch 2 x Pack (12 x 85g)", "Whiskas 2xPack (12x85g)", "Whiskas 2xBox 12x85g",
                 "Whiskas 2xPK (12x85g)", "Whiskas 2 xPack (12x85g)", "Whiskas 2 xPk 12x85g", "Whiskas 2 boxes 12x85g", "Whiskas 12x85g 2 Cartons",
                 "Whiskas Twin Pack 12x85g", "Whiskas (12x85g) xPack x 2", "Dry Food 3kg Two Bags",
                 "Whiskas 2 PK (2 x 85g)", "Whiskas (2 x 85g) 2 Pack", "Whiskas 2-pack (2 x 85g)", "Cat Litter Five Pack 85g", "Fancy Feast 2 * Pack (12 * 85g)", "Kibble 2kgx2x3", "Pouch 2 * box 12 x 85g", "Pouch 85g*12*2", "Pouch 85g x12x2", "Pouch 2 x 3 x 12 x 85g", "Pouch 24 x 24 x 85g", "Wipes 2 x 4 x 20 Pack"):
        size = m.parse_size(text)
        assert size and not size["clear"] and size["note"] and m.unit_price(10, size, text) is None, (text, size)
    for text in ("Car Seat Group 1/2/3", "Noopii Infant Unisex Nappies - Size 2", "Cot 71cm x 131cm", "Acme Dog Food 2 Packs", "Acme Dog Food Case of 12"):
        assert m.parse_size(text) is None, (text, m.parse_size(text))
    assert m.unit_price(111.19, m.parse_size("8kg"), "dog food") == {"nzd": 13.9, "per": "kg"}
    assert m.unit_price(33.12, m.parse_size("85g x 12"), "dog food") == {"nzd": 32.47, "per": "kg"}
    assert m.unit_price(13, m.parse_size("24 Pack"), "nappies") == {"nzd": 0.54, "per": "item"}
    assert m.unit_price(20, m.parse_size("500ml"), "Oatmeal Dog Shampoo") == {"nzd": 40.0, "per": "L"}
    assert m.unit_price(20, m.parse_size("260ml"), "Natural Response Bottle") is None  # capacity, not contents
    print("[PASS] fixture pack sizes: multipacks, nappy weights, bundles, capacities")


def test_barcodes() -> None:
    assert m.show_gtin(m.valid_gtin("816523025075")) == "816523025075"
    assert m.show_gtin(m.valid_gtin("3182550716888")) == "3182550716888"
    assert m.valid_gtin("816523025075") == m.valid_gtin("0816523025075")
    for bad in ("816523025076", "4023285", "2000000000008", "R2819000", "", None, "00000000"):
        assert m.valid_gtin(bad) is None, bad
    print("[PASS] fixture barcodes: check digit, shop-only codes")


def test_mismatches() -> None:
    a = offer("A", "Acme Lamb Adult Dry Dog Food 8kg")
    assert same(a, offer("B", "Lamb Adult Dry Dog Food", variant="8KG")) == "brand_size_name"
    assert same(offer("A", "Acme Persian Kitten Dry Food 2kg"), offer("B", "Acme Persian Kitten Dry Cat Food 2kg")) == "brand_size_name"
    # Regression: a bundle listed under the barcode of the single pack was shown as the same product.
    single = offer("A", "Acme Pouch 12 x 85g", gtin="3182550716888")
    assert same(single, offer("B", "Acme Pouch 12 x 85g", gtin="3182550716888")) == "barcode"
    assert same(single, offer("B", "Acme Pouch", gtin="3182550716888")) is None, "a size only one shop states"
    assert same(single, offer("B", "Acme Pouch 2 x Pack (12 x 85g)", gtin="3182550716888")) is None
    for text in ("Acme Pouch Twin Pack", "Acme Pouch 2 x Tub", "Acme Pouch 2 Boxes", "Acme Pouch 2 Packs", "Acme Pouch Pack of 2", "Acme Pouch Case of 12"):
        assert same(single, offer("B", text, gtin="3182550716888")) is None, text
        assert same(offer("A", "Acme Pouch", gtin="3182550716888"), offer("B", text, gtin="3182550716888")) is None, text
    assert same(offer("A", "Acme Pad 60x90", gtin="3182550716888"), offer("B", "Acme Pad", gtin="3182550716888")) == "barcode"
    # Regression: a barcode reused for another flavour, colour or stage joined the two.
    for one, two, basis in (("Lamb Dog 8kg", "Chicken Dog 8kg", None), ("Tub Grey", "Tub Blue", None), ("Tub Grey", "Tub Gray", "barcode"),
                            ("Nappies Size 2 24 Pack", "Nappies Size: 3 24 Pack", None), ("Nappies Size-2 24 Pack", "Nappies Size #2 24 Pack", "barcode"), ("Nappies Size - 2 24 Pack", "Nappies Size - 3 24 Pack", None), ("Nappies Size 2 24 Pack", "Nappies Size 3 24 Pack", None),
                            ("Puppy Lamb 8kg", "Senior Lamb 8kg", None), ("Lamb Dog 8kg", "Lamb and Beef Dog 8kg", "barcode"), ("Tub Grey", "Tub", "barcode")):
        assert same(offer("A", one, gtin="3182550716888"), offer("B", two, gtin="3182550716888")) == basis, (one, two)
    assert shops.option_text([{"name": "Size"}, {"name": "Colour"}], ["3", "Grey", None]) == "Size 3 / Grey" and shops.option_text(["Size"], ["8kg"]) == "8kg"
    # Regression: a search for "90 pack" left out a listing that says "90 Pack (3 x 30 Packs)".
    for text, query, found in (("90 Pack (3 x 30 Packs)", "90 pack", True), ("90 Pack (3 x 30 Packs)", "3 x 30 pack", True), ("3 x 30 Pack", "90 pack", False),
                               ("4kg (2 x 2kg Bags)", "4kg", True), ("2 x 2kg Bags", "4kg", False), ("90 Pack", "3 x 30 pack", False)):
        assert m.is_size(m.parse_size(text), m.parse_size(query)) is found, (text, query)
    # Regression: "Size - 3" was read as two words, so a search for it missed "Size 3".
    for text in ("Size - 3", "Size – 3", "Size -3", "Size- 3", "Size-3", "Size : 3"):
        assert m.words(f"Huggies Nappies {text} 90 Pack") == m.words("Huggies Nappies Size 3 90 Pack"), text
    dashes = "-\u2010\u2011\u2012\u2013\u2014\u2212"
    for one in ("Size 3", "Size: 3", "Size#3", *(f"Size{gap}{dash}{gap}3" for dash in dashes for gap in ("", " ", "\u00a0"))):  # and what follows the number does not change that
        for join in (" ", ", ", " | ", " / ", "/", " (", *(f"{gap}{dash}{gap}" for dash in dashes for gap in ("", " "))):
            for pack in ("60 Pack", "60-Pack", "60pk", "2 x 30 Pack", "2x30 Pack", "2 × 30 Pack", "Pack of 60", "60 Nappies", "900g", "120g x 6"):
                text, plain = f"Huggies Nappies {one}{join}{pack}", f"Huggies Nappies Size 3 {pack}"
                assert m.words(text) == m.words(plain) and "size3" in m.words(text) and m.parse_size(text) == m.parse_size(pack), (text, m.words(text), m.parse_size(text))
    for text, size in (("Newborn Size - 24-Pack", "24 pack"), ("Newborn Size - 24 Pack", "24 pack"), ("Travel Size - 85g", "85g"), ("Travel Size - 12 x 85g", "12 x 85g"), ("Newborn Size - 4-8kg", "")):
        assert not any(word[-1].isdigit() for word in m.words(text)) and m.parse_size(text) == m.parse_size(size), (text, m.words(text), m.parse_size(text))
    # Regression: "Stage - 1 - 1kg" lost its stage, "Size-4-8kg" became size 4, and "Size - 2 Boxes" was priced as one box.
    marks = [f"{a}{mark}{b}" for mark in ":#-\u2011\u2013" for a in ("", " ") for b in ("", " ")]
    for mark in (" ", *marks):
        for text, label, size in ((f"Formula Stage{mark}1 - 1kg", "stage1", "1kg"), (f"Formula Step{mark}3-1kg", "step3", "1kg"), (f"Formula Stage{mark}1 - 6 x 900g", "stage1", "6 x 900g"),
                                  (f"Nappies Size{mark}4 6-11kg 52 Pack", "size4", "52 pack"), (f"Size{mark}4 Nappies 60 Pack", "size4", "60 pack"), (f"Size{mark}5 Nappy Pants 30 Pack", "size5", "30 pack"),
                                  (f"Nappies Size{mark}4-8kg 24 Pack", None, "24 pack"), (f"Romper Size{mark}6-12 months", None, ""), (f"Newborn Size{mark}24 Pack", None, "24 pack"), (f"Treat Size{mark}85g", None, "85g")):
            found = {word for word in m.words(text) if re.match(r"(?:size|stage|step)\d", word)}
            assert found == ({label} if label else set()) and m.parse_size(text) == m.parse_size(size), (text, found, m.parse_size(text))
    for mark in marks:
        for outer in ("2 Boxes", "2 Packs", "2 Cartons"):
            size = m.parse_size(f"Newborn Nappies Size{mark}{outer} (24 Nappies)")
            assert size and not size["clear"] and m.unit_price(24, size, "nappies") is None, (mark, outer, size)
    # Regression: "90 pack" was sent to the shops' own search, which then put other products first.
    for query, text in (("puppy training pads 90 pack", "puppy training pads"), ("whiskas pouch 12 x 85g", "whiskas pouch"), ("acme dog food 8kg", "acme dog food"),
                        ("nappies size 3 24 pack", "nappies size 3"), ("puppy pads 60 x 90cm 3 x 30 pack", "puppy pads 60 x 90cm"), ("huggies 24 nappies", "huggies 24 nappies")):
        assert cli.shop_text(query) == text, (query, cli.shop_text(query))
    # Regression: a search for "60x90cm" said "no match" for the same pads listed as "60 x 90cm".
    pads = offer("A", "Acme Puppy Training Pads 60x90cm 25 Pack")
    for text in ("60 x 90cm", "60cm x 90cm", "60cmx90cm", "600mmx900mm", "60 x 90 cm", "600 x 900mm", "600mm x 900mm", "0.6m x 0.9m", "60x90", "60*90cm", "90 x 60cm"):
        assert same(pads, offer("B", f"Acme Puppy Training Pads {text} 25 Pack")) == "brand_size_name", text
    for text in ("60 x 60cm", "50cmx90cm", "56 x 90cm", "60 x 90mm", "", "60x60"):
        assert same(pads, offer("B", f"Acme Puppy Training Pads {text} 25 Pack")) is None, text
    different = {
        "size": offer("B", "Acme Lamb Adult Dry Dog Food 2kg"),
        "same total, other pack": offer("B", "Acme Lamb Adult Dry Dog Food 2 x 4kg"),
        "size not stated": offer("B", "Acme Lamb Adult Dry Dog Food"),
        "unclear size": offer("B", "Acme Lamb Adult Dry Dog Food 8kg Bundle"),
        "flavour": offer("B", "Acme Chicken Adult Dry Dog Food 8kg"),
        "life stage": offer("B", "Acme Lamb Adult 7+ Dry Dog Food 8kg"),
        "animal": offer("B", "Acme Lamb Adult Dry Cat Food 8kg"),
        "wet or dry": offer("B", "Acme Lamb Adult Wet Dog Food 8kg"),
        "wet or dry not stated": offer("B", "Acme Lamb Adult Dog Food 8kg"),
        "brand": offer("B", "Lamb Adult Dry Dog Food 8kg", brand="Other"),
        "no brand": offer("B", "Lamb Adult Dry Dog Food 8kg", brand=None),
    }
    for reason, b in different.items():
        assert same(a, b) is None, reason
    assert same(offer("A", "Acme Dry Dog Food 8kg"), offer("B", "Acme Dry Dog Food 8kg")) is None, "nothing names the product"
    assert same(offer("A", "Acme Nappies Size 2 24 Pack"), offer("B", "Acme Nappies Size 3 24 Pack")) is None, "nappy size"
    assert same(offer("A", "Acme Tub", variant="Grey 24 pack"), offer("B", "Acme Tub", variant="Blue 24 pack")) is None, "colour"
    code, other = "816523025075", "3182550716888"
    assert same(offer("A", "Tub", gtin=code), offer("B", "Moby Bath - Grey", brand=None, gtin=code)) == "barcode"
    assert same(offer("A", "Acme Lamb Dog 8kg", gtin=code), offer("B", "Acme Lamb Dog 2kg", gtin=code)) is None, "barcode never joins two sizes"
    assert same(offer("A", "Acme Lamb Dog 8kg", gtin=code), offer("B", "Acme Lamb Dog 8kg", gtin=other)) is None, "different barcodes"
    # An offer that matches one member of a group but not another must not chain them together.
    chain = m.group_offers([offer("A", "Acme Lamb Dog 8kg", gtin=code), offer("B", "Acme Lamb Dog 8kg"), offer("C", "Acme Lamb Dog 8kg", gtin=other)])
    assert [g["shop_count"] for g in chain] == [2, 1], chain
    reused = [offer("A", "Acme Tub Grey", gtin=code), offer("A", "Acme Tub Blue", gtin=code), offer("B", "Bath", gtin=code)]
    assert m.drop_shared_barcodes(reused) and [bool(o["gtin"]) for o in reused] == [False, False, True]
    # Regression: asking for one size hid that a shop had the same barcode on another, and two products became one.
    found = [offer("A", "Acme Lamb Dry Dog Food 2kg", gtin=code), offer("A", "Acme Lamb Dry Dog Food 8kg", gtin=code),
             offer("B", "Acme Lamb Senior Dry Dog Food 8kg", gtin=code)]
    record = {"status": "ok", "message": None, "more_results": False, "source_url": "", "retrieved_at": "2026-12-22T00:00:00Z"}
    for item in found:
        item["price_type"] = "standard"
    replies = {"petdirect": ({**record, "shop": "A", "offers": 2}, found[:2], []), "petstock": ({**record, "shop": "B", "offers": 1}, found[2:], [])}
    with mock.patch.object(cli, "read_shop", lambda shop, *_: replies[shop.key]), mock.patch.object(cli, "public_offer", dict):
        data = cli.compare("Acme Lamb Dry Dog Food 8kg", names="petdirect,petstock")
    assert [g["matched_by"] for g in data["results"]] == [None, None] and "more than one product or size" in data["warnings"][0], data
    # Regression: a variant that was unpriced, or not what was searched for, hid the same reuse in the shop readers.
    def suggest(*variants: dict[str, Any]) -> list[dict[str, Any]]:
        product = {"title": "Acme Baby Wash", "vendor": "Acme", "type": "Bath", "variants": [{"id": n, "available": True, "barcode": code, **v} for n, v in enumerate(variants)]}
        def get(url: str, **_: Any) -> str:
            return json.dumps(product if url.endswith(".js") else {"resources": {"results": {"products": [{"title": "Acme Baby Wash", "vendor": "Acme", "type": "Bath", "handle": "wash"}]}}})
        shop = next(s for s in shops.SHOPS if s.read is shops.shopify)
        return list(cli.read_shop(shop, "acme wash a2", {"acme", "wash", "a2"}, None, 4, get))
    for other in ({"title": "Unscented 250ml", "price": 900}, {"title": "A2 250ml", "price": None}):
        _, kept, left_out = suggest({"title": "A2 500ml", "price": 1500}, other)
        assert [o["variant"] for o in kept] == ["A2 500ml"] and len(left_out) == 1, (kept, left_out)
        assert "more than one product" in m.drop_shared_barcodes(kept, left_out)[0] and kept[0]["gtin"] is None
    _, kept, left_out = suggest({"title": "A2 500ml", "price": 1500}, {"title": "Unscented 250ml", "price": 900, "barcode": None})
    assert not m.drop_shared_barcodes(kept, left_out) and kept[0]["gtin"]
    unbranded = [offer("A", "Acme Tub"), offer("B", "Acme Tub 24 pack", brand=None), offer("C", "Acmeology Tub", brand=None)]
    m.fill_brands(unbranded)
    assert [o["brand"] for o in unbranded] == ["Acme", "Acme", None]
    print("[PASS] fixture mismatched sizes and variants are never one product")


def test_pet_comparison() -> None:
    data = pet()
    groups = shared(data)
    assert len(groups) == 1 and groups[0]["matched_by"] == "brand_size_name" and groups[0]["shop_count"] == 3
    rows = [(o["shop"], o["price_nzd"], o["pack_size"]["text"], o["unit_price"]["nzd"], o["price_type"], o["stock"]) for o in groups[0]["offers"]]
    assert rows == [("Petdirect", 111.19, "8 kg", 13.9, "member", "in_stock"), ("Petstock", 118.14, "8 kg", 14.77, "standard", "in_stock"),
                    ("Pet Central", 139.3, "8 kg", 17.41, "standard", "in_stock")], rows
    for g in data["results"]:
        for o in g["offers"]:
            assert o["title"] and o["source_url"].startswith("https://") and re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:]+Z", o["price_time"])
            assert o["pack_size"]["text"] == "8 kg"
    assert data["size_filter"]["other_sizes_left_out"] > 0
    assert any("member" in w for w in data["warnings"])
    # Without a size the 2 kg and 8 kg packs stay in separate groups.
    sizes = [{o["pack_size"]["text"] for o in g["offers"]} for g in shared(pet(query="royal canin mini adult"))]
    assert {"2 kg"} in sizes and {"8 kg"} in sizes and all(len(s) == 1 for s in sizes), sizes
    # The Warehouse filled this search with Christmas mugs; none may appear.
    assert status(data, "The Warehouse")["status"] == "no_match" and status(data, "The Warehouse")["other_results_ignored"] == 3
    assert not any(o["shop"] == "The Warehouse" for g in data["results"] for o in g["offers"])
    assert status(data, "babycity")["status"] == "not_checked" and not data["all_shops_checked"]
    assert any(n["shop"] == "Raw Essentials" for n in data["not_covered"])
    print("[PASS] fixture pet comparison: three shops, one size, unit prices, member price flagged")


def test_baby_comparison() -> None:
    data = baby()
    groups = shared(data)
    assert len(groups) == 1 and groups[0]["matched_by"] == "barcode"
    assert [(o["shop"], o["barcode"], o["stock"]) for o in groups[0]["offers"]] == [("Baby On The Move", "816523025075", "in_stock"), ("babycity", "816523025075", "unknown")]
    singles = [o for g in data["results"] if not g["matched_by"] for o in g["offers"]]
    assert any(o["shop"] == "Baby Factory" and o["barcode"] is None for o in singles)  # its "barcode" is an item code
    assert all(o["unit_price"] is None and o["pack_size_note"] == "not stated by the shop" for o in singles if o["pack_size"] is None)
    print("[PASS] fixture baby comparison: barcode match, unknown stock stays unknown")


def test_words_that_only_the_product_page_has() -> None:
    """Regression: a colour named only on a variant, or a search for "dry dog food", gave "no match" without opening a product."""
    for query in ("skip hop forma backpack grey", "skip hop forma grey"):
        for name in ("babyonthemove", "naturebaby", "petcentral"):
            shop = next(s for s in shops.SHOPS if s.key == name)
            hits = [{"title": f"Skip Hop {t}", "vendor": "Skip Hop", "type": "Bags", "handle": t.lower().replace(" ", "-")} for t in ("Duo", "Tub", "Forma Backpack")]
            def get(url: str, **_: Any) -> str:
                if "suggest.json" in url:
                    return json.dumps({"resources": {"results": {"products": hits}}})
                assert url.endswith("/forma-backpack.js"), url  # the nearest title is opened first
                return json.dumps({"title": "Skip Hop Forma Backpack", "vendor": "Skip Hop", "type": "Bags", "variants": [
                    {"id": 1, "title": "Black", "price": 17900, "available": True}, {"id": 2, "title": "Grey", "price": 16110, "available": True}]})
            data = cli.compare(query, names=name, limit=1, get=get)
            assert [(o["variant"], o["price_nzd"]) for g in data["results"] for o in g["offers"]] == [("Grey", 161.1)], data
            assert status(data, shop.name)["more_results"] is True  # two hits were not opened

    def stock(query: str, *handles: str, limit: int = 4) -> tuple[dict[str, Any], list[str], list[str]]:
        opened = []
        def get(url: str, **_: Any) -> str:
            if url.endswith("/sitemap.xml"):
                return "<loc>https://www.petstock.co.nz/sitemap-0.xml</loc>"
            if url.endswith("sitemap-0.xml"):
                return "".join(f"<loc>https://www.petstock.co.nz/products/{h}</loc>" for h in handles)
            opened.append(url.rsplit("/", 1)[-1])
            product = {"title": opened[-1].replace("-", " "), "vendor": "Acme", "collectionsInfo": [{"title": "Dry Dog Food"}], "variants": [
                {"sku": n, "price": 50 + n, "inStockInNetwork": True, "selectedOptions": [{"value": v}]} for n, v in enumerate(("Red 2kg", "Blue 8kg"))]}
            return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": {"product": product}}})}</script>'
        data = cli.compare(query, names="petstock", limit=limit, get=get)
        return status(data, "Petstock"), opened, [o["variant"] for g in data["results"] for o in g["offers"]]

    shop, opened, sizes = stock("dry dog food 8kg", "lamb-dry-dog-food", "beef-dry-dog-food", "dry-cat-food", "rope", limit=1)
    assert (shop["status"], shop["more_results"], opened, sizes) == ("ok", True, ["beef-dry-dog-food"], ["Blue 8kg"]), (shop, opened)
    shop, opened, sizes = stock("acme lamb dog food blue", "lamb-dry-dog-food", "beef-dry-dog-food", "rope")
    assert (shop["status"], shop["more_results"], opened, sizes) == ("no_match", True, [], []), "two of three words missing is not a near address"
    shop, opened, sizes = stock("lamb dog food blue", "lamb-dry-dog-food", "lamb-dry-cat-food", "beef-dry-dog-food")
    assert (shop["status"], opened, sizes) == ("ok", ["lamb-dry-dog-food", "lamb-dry-cat-food"], ["Blue 8kg"]), (shop, opened, sizes)
    # Regression: one address with every word hid another product whose matching colour is only a variant.
    shop, opened, sizes = stock("beef rope blue", "beef-rope-blue", "beef-rope")
    assert (shop["status"], shop["more_results"], opened, len(sizes)) == ("ok", False, ["beef-rope-blue", "beef-rope"], 3), (shop, opened, sizes)
    shop, opened, sizes = stock("beef rope blue", "beef-rope-blue", "beef-rope", limit=1)
    assert (shop["more_results"], opened) == (True, ["beef-rope-blue"]), (shop, opened)
    # Regression: "food" was ignored, so the cheapest "dog food" was a toy.
    shop, opened, sizes = stock("dog food", "dog-toy", "dry-dog-food", limit=1)
    assert (opened, sizes) == (["dry-dog-food"], ["Red 2kg", "Blue 8kg"]), (opened, sizes)
    shop, opened, sizes = stock("dog food", "dog-toy")
    assert (shop["status"], opened, sizes) == ("no_match", ["dog-toy"], []), (shop, opened, sizes)
    food = lambda title, *categories: m.is_food(title, None, categories)
    assert all(map(food, ("Dry Dog Food", "Royal Canin Mini Adult 8kg", "Royal Canin Toy Breed Dry Dog Food", "Supplementary Cat Food 85g")))
    assert not any(map(food, ("Dog Toy", "Dog Treats 200g", "Cat Litter 10kg", "Dog Food Bowl", "Cat Food Storage Bin 10kg", "Probiotics Dog Supplement Powder 1kg", "Dog Coat")))
    assert food("Chicken Pouch", "Wet Dog Food") and not food("Squeaky Toy", "Dog Food & Toys")
    assert not m.is_food("KONG Food Dispensing Dog Toy", "Large", []) and not m.is_food("Dog Food Toy", "Large", []) and not food("Dog Food Supplement Powder 200g")
    assert all(map(food, ("Toy & Mini Adult Dog Food", "Toy/X-Small Puppy 1.5kg", "Beef & Bone Broth Dog Food")))
    # Regression: a product whose address shares only "dog" was never opened, and Petstock still looked fully checked.
    data = cli.compare("royal canin dog food", names="petstock", get=lambda url, **_: "<loc>https://www.petstock.co.nz/sitemap-0.xml</loc>" if url.endswith("/sitemap.xml")
                       else "<loc>https://www.petstock.co.nz/products/dog-food-medium-adult</loc>")
    assert (status(data, "Petstock")["status"], status(data, "Petstock")["more_results"]) == ("no_match", True) and any("addresses only" in w for w in data["warnings"]), data
    assert m.asks_for_food("royal canin dog food 8kg") and not any(map(m.asks_for_food, ("dog food bowl", "kong classic", "dog food treats")))
    shop, opened, _ = stock("zebra unicorn", "lamb-dry-dog-food")
    assert (shop["status"], shop["more_results"], opened) == ("no_match", True, [])
    print("[PASS] fixture words found only on the product page: variants, and searches with only category words")


def test_blocked_shop() -> None:
    block = shops.nzfetch.Blocked("https://www.petstock.co.nz/ blocked after 1 attempt(s) (HTTP 403)")
    data = pet({"petstock": block, "animates": shops.nzfetch.FetchError("HTTP 405 from https://www.animates.co.nz/rest")})
    assert status(data, "Petstock")["status"] == "blocked" and status(data, "Animates")["status"] == "blocked"
    assert not data["all_shops_checked"]
    assert any(w.startswith("Blocked or not fully read: Petstock, Animates.") for w in data["warnings"]), data["warnings"]
    assert shared(data)[0]["shop_count"] == 2
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.print_comparison(data)
    assert "Petstock: blocked" in out.getvalue() and "Animates: blocked" in out.getvalue()
    # Blocked half way through: keep what was read and say it is partial.
    data = pet({"royal-canin-mini-adult-wet-dog-food": block})
    assert status(data, "Petstock")["status"] == "partial" and status(data, "Petstock")["offers"] == 1
    # Baby Factory answered HTTP 200 with this page on 2026-12-22; it is a block, not a changed page.
    original = shops.nzfetch.fetch_text
    shops.nzfetch.fetch_text = lambda *a, **k: "<!doctype html><html><head><title>Client Challenge</title></head></html>"
    try:
        data = cli.compare("cot", names="babyfactory,babycity")
    finally:
        shops.nzfetch.fetch_text = original
    assert [r["status"] for r in data["shops"][:2]] == ["blocked", "blocked"] and cli.failure(data)[0] == 4
    print("[PASS] fixture blocked shops are named and never read as no product")


def run_main(argv: list[str], changes: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    out, original = io.StringIO(), cli.compare
    cli.compare = lambda *a, **k: original(*a, **{**k, "get": getter(changes)})
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        cli.compare = original
    return code, json.loads(out.getvalue())


def test_status_is_for_the_size_asked_for() -> None:
    """Regression: an unpriced 48 pack gave "no price" for a 24 pack, and a priced 48 pack gave "ok, 1 offer"."""
    def ask(*tiles: tuple[int, Any]) -> tuple[dict[str, Any], str]:
        page = f"<p>1 - {len(tiles)} of {len(tiles)} products</p>"
        for size, price in tiles:
            item = json.dumps({"name": f"Huggies Nappies {size} Pack", "brand": "Huggies", "price": price}).replace('"', "&quot;")
            page += f'<div data-gtm-product="{item}"><a href="/p/huggies-{size}/R1.html">x</a></div>'
        data = cli.compare("Huggies nappies 24 pack", names="warehouse", get=lambda url, **_: page)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.print_comparison(data)
        return status(data, "The Warehouse"), out.getvalue()

    shop, text = ask((48, None))
    assert shop["status"] == "no_match" and shop["results_without_price"] == 0 and "1 of another size" in text, (shop, text)
    shop, text = ask((24, None), (48, "30.00"))
    assert (shop["status"], shop["offers"], shop["results_without_price"]) == ("no_price", 0, 1) and "The Warehouse: no price" in text, (shop, text)
    shop, text = ask((48, "30.00"))
    assert (shop["status"], shop["offers"]) == ("no_match", 0) and "offer(s) -" not in text, (shop, text)
    shop, text = ask((24, "18.00"), (24, None), (48, "30.00"))
    assert (shop["status"], shop["offers"]) == ("ok", 1) and "1 more in this size without a price" in text, (shop, text)
    # Regression: when a later page failed, a 2 kg result without a price was counted under 8 kg, and a readable 8 kg one was lost.
    def half_read(size: str) -> dict[str, Any]:
        def read(s: Any) -> None:
            s.add(title=f"Royal Canin Mini Adult {size}", price=None, url="https://x/1")
            raise shops.nzfetch.FetchError("HTTP 503 from x")

        original = cli.choose_shops
        cli.choose_shops = lambda *_: [shops.Shop("petdirect", "Petdirect", {"pet"}, "https://petdirect.co.nz", read)]
        try:
            data = cli.compare("royal canin mini adult 8kg")
        finally:
            cli.choose_shops = original
        assert cli.failure(data) is None and not data["all_shops_checked"], data
        return data["shops"][0]

    for size, count in (("2kg", 0), ("8kg", 1)):
        shop = half_read(size)
        assert (shop["status"], shop["offers"], shop["results_without_price"]) == ("partial", 0, count), shop
        assert "could not be reached" in shop["message"] and "no priced 8 kg pack" in shop["message"], shop
    print("[PASS] fixture shop status is about the pack size asked for")


def test_exit_codes() -> None:
    blocked, down = shops.nzfetch.Blocked("blocked (HTTP 403)"), shops.nzfetch.FetchError("HTTP 503 from x")
    ask = ["compare", "skip hop", "--shops", "babycity,naturebaby"]
    for changes, want, kind in (({"https": blocked}, 4, "blocked"), ({"https": down}, 5, "upstream_unavailable"), ({"https": "<html>new site</html>"}, 6, "schema_failure"),
                                ({"babycity": blocked, "naturebaby": down}, 4, "blocked")):
        code, data = run_main(ask, changes)
        assert code == want and data["error"]["code"] == want and data["error"]["type"] == kind and data["results"] == [], (want, code, data)
        assert "babycity" in data["error"]["message"] and len(data["shops"]) == len(shops.SHOPS)
    code, data = run_main(ask, {"babycity": blocked})
    assert code == 0 and data["results"] == [] and not data["all_shops_checked"] and status(data, "babycity")["status"] == "blocked"
    for argv in (["compare", "8kg"], ["compare", "9310088012300"], ["compare", "dog food 2kg 8kg"], ["compare", "cot", "--shops", "nope"], ["compare", "cot", "--limit", "0"], ["nope"],
                 ["compare", "816523025075", "--shops", "petdirect"]):
        code, data = run_main(argv, {})
        assert code == 2 and data["error"]["type"] == "invalid_input" and data["results"] == [], (argv, code, data)
    print("[PASS] fixture exit codes: blocked 4, unreachable 5, changed 6, bad input 2")


def test_changed_pages() -> None:
    def rename(old: str, new: str):
        return lambda body: body.replace(old, new)

    cases = {
        "Petdirect": {"petdirect.co.nz/search": rename("__SERVER_STATE__", "__STATE__")},
        "Petstock": {"petstock.co.nz/products": rename("variants", "skus")},
        "Animates": {"animates.co.nz/catalog": rename("ld+json", "json")},
        "Pet Central": {"petcentral.co.nz/search": rename('"products"', '"items"')},
        "The Warehouse": {"thewarehouse": rename("data-gtm-product", "data-product")},
    }
    for shop, change in cases.items():
        assert status(pet(change), shop)["status"] == "changed", (shop, status(pet(change), shop))
    assert status(baby({"babyfactory": rename("window.category", "window.items")}), "Baby Factory")["status"] == "changed"
    assert status(baby({"babycity": rename("oe_currency_value", "money")}), "babycity")["status"] == "changed"
    # Regression: cards that kept the price's place but not the price were read as "no match".
    for left in ("", "TBC", "0.00"):
        page = baby({"babycity": lambda body: re.sub(r'(oe_currency_value">)[^<]*', rf"\g<1>{left}", body)})
        assert status(page, "babycity")["status"] == "changed", (left, status(page, "babycity"))
    # Regression: one product without a price stopped the shop being read, so the barcode it shares was not seen.
    def add_unpriced(page: str) -> str:
        first = '<div class="col tp-product-item' + page.split('<div class="col tp-product-item')[1]
        return page + re.sub(r'<span class="oe_currency_value">[^<]*</span>', "", first).replace("Tub - Grey", "Tub - Pink")
    data = baby({"babycity": add_unpriced})
    shop = status(data, "babycity")
    assert shop["status"] != "changed" and shop["offers"] > 0 and shop["results_without_price"] == 1, shop
    assert not any(g["matched_by"] == "barcode" for g in data["results"]) and any("more than one product" in w for w in data["warnings"]), data["warnings"]
    # A genuine empty result is not a changed page.
    assert status(baby({"babycity": "<span>(0 found)</span>"}), "babycity")["status"] == "no_match"
    empty = "<h1>Search</h1>Sorry, we couldn&apos;t find any products to match your search."
    assert status(baby({"babyfactory": empty}), "Baby Factory")["status"] == "no_match"
    # Regression: a spell when Animates' search found nothing for anything was reported as "no match".
    nothing = json.dumps({"items": [], "total_count": 0})
    for control, want in ((nothing, "changed"), (json.dumps({"items": [{"id": 1}], "total_count": 2068}), "no_match")):
        get = lambda url, **_: control if "value%5D=dog&" in url else nothing  # noqa: E731
        shop = status(cli.compare("zebra food", names="animates", get=get), "Animates")
        assert shop["status"] == want, shop
    # A price that is missing, zero or not a number is counted, never shown as $0.
    data = pet({"petdirect.co.nz/search": lambda b: re.sub(r'"discountedUnitPrice": \d+', '"discountedUnitPrice": 0', b)})
    assert status(data, "Petdirect")["offers"] == 0 and status(data, "Petdirect")["results_without_price"] > 0
    assert status(data, "Petdirect")["status"] == "no_price", status(data, "Petdirect")
    print("[PASS] fixture changed pages, empty results and missing prices are told apart")


if __name__ == "__main__":
    test_sizes()
    test_barcodes()
    test_mismatches()
    test_pet_comparison()
    test_baby_comparison()
    test_words_that_only_the_product_page_has()
    test_blocked_shop()
    test_status_is_for_the_size_asked_for()
    test_exit_codes()
    test_changed_pages()
    raise SystemExit(run_contract_test(SKILL))
