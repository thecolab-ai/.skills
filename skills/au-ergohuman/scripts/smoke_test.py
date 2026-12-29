#!/usr/bin/env python3
"""Check reduced HTML before a single live chair lookup."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
SERIES = (FIXTURES / "ultra.html").read_text()
CHAIR = (FIXTURES / "mesh.html").read_text()
SLUG = "ergohuman-ultra-mesh"


def invoke(*args, pages=(SERIES, CHAIR), expected=0):
    with patch.object(cli, "fetch", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not doc["results"]
    return doc


def fixture_checks():
    listing = invoke("ultra")
    assert listing["meta"]["total"] == 2 and listing["meta"]["paging_complete"]
    assert listing["results"][0]["price_aud"] == "840.00"
    data = invoke("ultra", SLUG)
    assert not data["meta"]["partial"] and data["meta"]["latest_data"].startswith("2026-12-21")
    row, = data["results"]
    assert row["price_aud"] == "790.00" and row["sku"] == "ERG-UBM-HR"
    assert "XBlade wheels 43-52 cm" in row["dimensions"][0]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] reduced pages")
    doc = cli.lookup(["ultra", SLUG])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", doc["meta"]["total"], "chairs, Mesh", doc["results"][0]["sku"])
