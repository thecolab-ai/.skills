#!/usr/bin/env python3
"""Verify a reduced E8 collection and read one live collection."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "e8.html").read_text()
DATA = (FIXTURES / "e8.json").read_text()


def run(*args, page=PAGE, data=None, expected=0, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli.nzfetch, "fetch_json", return_value=json.loads(DATA) if data is None else data):
        doc = cli.lookup(list(args))
    assert doc["meta"]["source_url"].startswith(cli.COLLECTION)
    assert doc["meta"]["retrieved_at"].endswith("Z")
    assert doc.get("error", {}).get("code", 0) == expected, doc
    if expected:
        assert not doc["results"]
    return doc


def fixture_checks():
    data = json.loads(DATA)
    data["products"].reverse()
    doc = run("E8", data=data)
    assert doc["meta"]["total"] == 2 and not doc["meta"]["partial"]
    first, second = doc["results"]
    assert first["sku"] == "HEPA_E7_E8" and first["price_aud"] == "195.00" and first["online_available"]
    assert second["sku"] == "E8_FILTER_BUNDLE" and second["price_aud"] == "325.00"
    assert first["updated_at"] == doc["meta"]["latest_data"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture reduced collection and reversed product feed")
    doc = cli.lookup(["e7"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live E7", len(doc["results"]), "products")
