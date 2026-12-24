#!/usr/bin/env python3
"""Check reduced catalogue cards and a live wall mount page."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/desk.html").read_text()


def invoke(*args, page=PAGE, expected=0):
    with patch.object(cli, "fetch", side_effect=[page]), patch.object(cli, "PAGE_SIZE", 2):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not doc["results"]
    return doc


def fixtures():
    data = invoke("desk")
    assert data["meta"]["pages"] == 54 and data["meta"]["next_page"] == 2
    assert not data["meta"]["partial"] and data["meta"].get("latest_data") is None
    a, b = data["results"]
    assert a["price_aud"] == "819.50" and b["price_aud"] == "1078.00"
    assert b["url"].endswith("/Example-B")


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced cards")
    doc = cli.lookup(["wall"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", doc["meta"]["returned"], "of", doc["meta"]["total"], doc["results"][0])
