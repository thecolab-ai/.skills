#!/usr/bin/env python3
"""Check an example pricing disclosure and a live card lookup."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ITEM = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
LISTED = {k: ITEM[k] for k in ("name", "brand", "lastUpdated", "productId", "productCategory", "isTailored")}


def catalogue(*products):
    return dict(data=dict(products=list(products)), links={"self": cli.URL}, meta=dict(totalPages=1, totalRecords=len(products)))


def invoke(*args, replies, code=0):
    with patch.object(cli, "fetch_json", side_effect=replies) as request:
        doc = cli.lookup([*args, "--json"])
    assert doc.get("error", {}).get("code", 0) == code, doc
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not doc["results"]
    for i, call in enumerate(request.call_args_list):
        assert call.kwargs["headers"]["x-v"] == ("7" if i else "5")
    return doc


def fixtures():
    d = invoke("--name", " EXample ", replies=[catalogue(LISTED), {"data": ITEM}])
    row, = d["results"]
    assert row["fees"] == ITEM["fees"] and row["lendingRates"] == ITEM["lendingRates"]
    assert row["source_url"] == cli.BASE + "/example" and row["constraints"] == ITEM["constraints"]
    assert d["meta"]["latest_data"] == ITEM["lastUpdated"] and d["meta"]["warnings"]
    assert not d["meta"]["partial"]
    print("[PASS] fixture: introductory rates, discounts and minimum fees")


if __name__ == "__main__":
    fixtures()
    result = cli.lookup(["--name", "Zero"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"])
    else:
        assert result["results"] and not result["meta"]["partial"], result.get("error", result["meta"])
        assert all("zero" in row["name"].casefold() for row in result["results"])
        print("[PASS] live", result["meta"]["returned"], "of", result["meta"]["total"])
