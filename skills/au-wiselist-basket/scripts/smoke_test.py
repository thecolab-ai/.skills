#!/usr/bin/env python3
"""Check a trimmed city basket and a live two-chain region."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

CSV_URL = cli.ROOT + "/wp-json/wiselist/v1/basket-test/2026-12-nsw.csv"
ARGS = ["Sydney", "banana", "--json"]


def check_fixture():
    file = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    doc = json.loads(file.read_text())
    with patch.object(cli, "local_day", return_value=date(2026, 12, 23)), \
            patch.object(cli, "listing", return_value=doc["page"]), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(doc["csv"].encode(), "text/csv", CSV_URL)):
        data = cli.request(ARGS)
    assert data["meta"]["latest_data"] == "2026-12-02" and data["meta"]["total"] == 3
    assert data["meta"]["full_basket_totals"]["Coles"] == "3.60"
    woolies, coles, aldi = data["results"]
    assert woolies["shelf_price"] == "0.72" and woolies["line_price"] == "4.32"
    assert coles["pack"] == "approx. 170g" and aldi["converted"] == "yes"
    assert aldi["line_price"] == "3.78" and "$3.49/kg" in aldi["note"]
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: one specified quantity, three chains")
    data = cli.request(["Hobart", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"]["message"])
        return 1
    m = data["meta"]
    assert set(m["full_basket_totals"]) == {"Coles", "Woolworths"}
    assert len(data["results"]) == 2 * m["basket_items"]
    print("[PASS] live", m["latest_data"], m["region"], m["full_basket_totals"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
