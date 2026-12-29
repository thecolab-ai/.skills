#!/usr/bin/env python3
"""Check reduced Epson cards and one live home projector catalogue."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None):
    with patch.object(cli, "fetch", return_value=page, side_effect=failure):
        doc = cli.lookup(list(args))
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    assert doc.get("error", {}).get("code", 0) == expected, doc
    if expected:
        assert not doc["results"]
    return doc


def fixture_checks():
    data = run()
    assert data["meta"]["total_cards"] == 2 and not data["meta"]["partial"]
    priced, other = data["results"]
    assert priced["price_aud"] == "1149.00" and priced["stock"] == "Out of stock"
    assert priced["features"][0] == "3,000 lumen brightness"
    assert other["price_aud"] is other["stock"] is None and "Officeworks" in other["message"]
    assert run("v11ha86053")["results"] == [other]
    assert run("co-fh02")["results"] == [priced]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] reduced catalogue")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"] or (doc["results"] and not any(r["price_aud"] for r in doc["results"])):
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", doc["meta"]["total_cards"], "cards", len(doc["results"]), "models")
