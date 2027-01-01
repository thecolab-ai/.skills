#!/usr/bin/env python3
"""Check the charge and membership tables, including terms that affect prices."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGES = {mode: (ROOT / f"tests/fixtures/{mode}.html").read_text() for mode in cli.URL}


def sample(mode, page=None, final=None):
    page = PAGES[mode] if page is None else page
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final or cli.URL[mode])
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        return cli.lookup([mode])


def fixtures():
    charges = sample("charges")
    assert charges["meta"]["latest_data"] == "2024-07-01" and not charges["meta"]["partial"]
    assert "Wairarapa" in charges["meta"]["conditions"][0] and "PAY" not in charges["meta"]["conditions"][0]
    assert [r["amount_nzd"] for r in charges["results"]] == ["19", None, "19", None, "89.00"]
    assert "covered by ACC" in charges["results"][2]["context"]
    assert charges["results"][3]["charge"] == "No charge"
    assert charges["results"][4]["effective_from"] is None
    fees = sample("membership")
    assert fees["meta"]["latest_data"] == "2024-10-01" and fees["meta"]["paging_complete"]
    assert "GST" in fees["meta"]["conditions"][0]
    assert [r["amount_nzd"] for r in fees["results"]] == ["27", "37", "47"]
    assert "2 people" in fees["results"][1]["service"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture fee types, exclusions, dates and annual prices")
    for mode in cli.URL:
        data = cli.lookup([mode])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", mode, data["error"]["message"])
                continue
            print("[FAIL]", mode, data["error"]["message"])
            raise SystemExit(1)
        m = data["meta"]
        assert m["returned"] and m["latest_data"] and m["conditions"]
        print("[PASS] live", mode, m["latest_data"], m["returned"], "skipped", m["skipped"])
