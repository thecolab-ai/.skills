#!/usr/bin/env python3
"""Check Poolwerx specifications offline and live."""
import contextlib
import html
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SKU = "99996211-AWI"
CATEGORY = "robotic-pool-cleaners"
PATH = f"/shop/{CATEGORY}/poolwerx-aquawize-aw4/{SKU}"
PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/aw4.html").read_text()


def index(total=1, pages=1, extra=None):
    item = dict(defaultConcreteSku=SKU, abstractName="Aquawize AW4", brandName="Poolwerx", url=PATH)
    data = dict(currentCategory=CATEGORY, currentPage=1, totalProducts=total, totalPages=pages, products_list=[item, *([] if extra is None else [extra])])
    return (f'<html><link rel="canonical" href="{cli.BASE}/shop/{CATEGORY}/">'
            '<div x-data="filter({configData: ' + html.escape(json.dumps(data)) + ' })">'
            f'<a href="{PATH}/">Aquawize AW4</a></div></html>')


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.BASE)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return code, doc


def fixture_checks():
    with patch.object(cli, "fetch_text", side_effect=[index(), PAGE]):
        code, doc = run("robotic", SKU.lower())
    assert not code and doc["meta"]["complete"]
    item, = doc["results"]
    assert item["sku"] == SKU and item["brand"] == "Poolwerx"
    assert item["specifications"]["Ideal pool length"] == "Up to 15m"
    assert item["specifications"]["Cable"] == "18m with swivel"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture SKU, cable and pool length")
    code, doc = run("robotic", SKU)
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif not code and not doc["results"] and doc["meta"]["total"] == 0:
        print("[PASS] live", doc["meta"]["note"])
    elif code or not doc["results"] or not doc["results"][0]["specifications"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", len(doc["results"][0]["specifications"]), "specifications")
