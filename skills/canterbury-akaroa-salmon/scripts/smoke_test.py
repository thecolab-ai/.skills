#!/usr/bin/env python3
"""Check product option parsing offline, then inspect the live catalogue."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    a, b = cli.product(SAMPLE["products"][0])["variants"]
    assert a["price_nzd"] == "25.50" and a["available_online"] is False
    assert b["options"] == {"Weight (approximate)": "0.5kg"} and b["available_online"] is True


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: price, options and availability")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) and data["meta"]["paging_complete"]
        assert all(r["variants"] for r in data["results"])
        print("[PASS] live", len(data["results"]), "products,", sum(len(r["variants"]) for r in data["results"]), "variants")
