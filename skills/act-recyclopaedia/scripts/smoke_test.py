#!/usr/bin/env python3
"""Check split paragraphs and a live index letter."""
import json
from pathlib import Path

import cli

CARD = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["card"]
PAGE = ('<html><h1>A-Z listing</h1>' + CARD + '<!--' + CARD + '-->'
        + f'<div class="az-list"><a href="{cli.PREFIX}C">C</a></div></html>')


def fixture():
    rows, skipped = cli.parse(PAGE, "C")
    assert len(rows) == 1 and not skipped
    assert rows[0]["summary"] == "First line. Second line."
    assert rows[0]["item"] == "Card" and rows[0]["url"].endswith("/c/card")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture paragraph continuation and commented duplicates")
    doc = cli.lookup(["--letter", "B"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    else:
        assert doc["results"], doc.get("error")
        m = doc["meta"]
        assert m["returned"] + m["skipped_count"] == m["total"]
        assert all(r["item"].upper().startswith("B") for r in doc["results"])
        print("[PASS] live B", m["returned"], "of", m["total"], m["skipped"])
