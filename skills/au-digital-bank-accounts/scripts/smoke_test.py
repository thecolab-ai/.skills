#!/usr/bin/env python3
"""Check account conditions offline and one bank's current public catalogue."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = json.loads((FIX / "products.json").read_text())
DETAIL = json.loads((FIX / "detail.json").read_text())
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def invoke(*args, page=PAGE, detail=DETAIL, code=0):
    with patch.object(cli, "fetch", side_effect=[page, detail]):
        data = cli.lookup([*args, "--json"], NOW)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    m = invoke("up")["meta"]
    assert m["total"] == 2 and m["paging_complete"] and "90 day" in str(m["warnings"])
    data = invoke("up", "EXAMPLE")
    assert "Start times differ" in str(data["meta"]["warnings"])
    item, = data["results"]
    assert item == DETAIL["data"]
    assert item["depositRates"][1]["applicabilityConditions"][0]["additionalValue"] == "3"
    assert item["fees"][0]["fixedAmount"]["amount"] == "1.00"


if __name__ == "__main__":
    fixtures()
    print("[PASS] name resolution, timestamps, tiers, conditions and fees")
    data = cli.lookup(["ing"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["returned"] == len(data["results"]), data
        print("[PASS] live ING", data["meta"]["returned"], "of", data["meta"]["total"])
