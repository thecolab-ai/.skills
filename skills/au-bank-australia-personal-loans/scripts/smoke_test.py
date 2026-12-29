#!/usr/bin/env python3
"""Check vehicle conditions offline and one live loan product."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ITEM = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
LISTED = {k: ITEM[k] for k in ("name", "effectiveFrom", "brand", "lastUpdated", "productId", "productCategory", "isTailored")}
PAGE = dict(data={"products": [LISTED]}, meta=dict(totalPages=1, totalRecords=1), links={"self": cli.URL})


def invoke(*args, page=PAGE, item=ITEM, code=0):
    detail = item if isinstance(item, Exception) else {"data": item}
    with patch.object(cli, "fetch", side_effect=[page, detail]):
        d = cli.lookup([*args, "--json"])
    assert d.get("error", {}).get("code", 0) == code, d
    assert d["meta"]["source_url"].startswith(cli.BASE) and d["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not d["results"]
    return d


def fixtures():
    d = invoke("car")
    assert d["results"] == ITEM["lendingRates"]
    assert d["meta"]["returned"] == d["meta"]["total"] == 2 and not d["meta"]["partial"]
    assert d["meta"]["product"]["fees"] == ITEM["fees"] and d["meta"]["warnings"]
    assert "unresolved" in d["meta"]["warnings"][0] and len(d["meta"]["warnings"]) == 2
    print("[PASS] fixture: vehicle restrictions, fees and age")


if __name__ == "__main__":
    fixtures()
    live = cli.lookup(["car"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", live["error"])
    else:
        assert live["results"] and not live["meta"]["partial"], live.get("error", live["meta"])
        assert all(r["additionalInfo"] for r in live["results"])
        print("[PASS] live", live["meta"]["returned"], "of", live["meta"]["total"])
