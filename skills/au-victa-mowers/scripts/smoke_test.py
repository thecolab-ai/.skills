#!/usr/bin/env python3
"""Verify trimmed Victa pages and check one live listing."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
LIST = (ROOT / "tests/fixtures/list.html").read_text()
MOWER = (ROOT / "tests/fixtures/mower.html").read_text()
SLUG = "victa-18-vantage-steel-base-push-mower-1120044"
ARGS = ("--mower", SLUG)


def invoke(page=LIST, args=(), expected=0, final=None):
    def fetch(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", fetch):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    return doc


def fixtures():
    d = invoke()
    assert d["meta"]["total"] == 5 and d["meta"]["next_page"] == 2 and not d["meta"]["paging_complete"]
    first, second = d["results"]
    assert first["slug"] == SLUG and first["price_aud"] == "399.00" and second["price_aud"] == "469.00"
    d = invoke(MOWER, ARGS)
    product = d["meta"]["product"]
    assert product["model"] == "1120044" and product["price_aud"] == first["price_aud"]
    assert d["meta"]["paging_complete"] and d["meta"]["total"] == 4 and d["meta"]["latest_data"] is None
    assert d["results"][2] == dict(section="Engine and Fuel Specs", label="Engine (cc)", value="139 cc")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture cards and mower")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live Victa", doc["meta"]["returned"], "of", doc["meta"]["total"])
