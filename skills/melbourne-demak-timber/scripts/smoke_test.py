#!/usr/bin/env python3
"""Check reduced Demak listing then one live catalogue page."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text()


def invoke(page=PAGE, args=(), expected=0, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        if isinstance(page, Exception):
            fetch.side_effect = page
        else:
            fetch.side_effect = lambda url, **kw: (page.encode(), "text/html", final or url)
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    return doc


def fixtures():
    doc = invoke()
    pine, wedge = doc["results"]
    assert pine["low_aud"] == "23.04" and pine["high_aud"] == "57.60"
    assert pine["unit"] == "per length" and pine["gst_label"] is None
    assert wedge["low_aud"] == "0.76" and wedge["high_aud"] is None
    assert wedge["gst_label"] == "inc GST" and wedge["sku"] == "SuperWedge"
    assert doc["meta"]["next_page"] == 2 and not doc["meta"]["paging_complete"]
    assert not doc["meta"]["partial"] and doc["meta"]["latest_data"] is None


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced catalogue")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live Demak cards", doc["meta"]["returned"])
