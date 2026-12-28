#!/usr/bin/env python3
"""Check conditional LVR tiers offline and one live loan product."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ITEM = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
LISTED = {k: ITEM[k] for k in ("name", "brand", "lastUpdated", "productId", "productCategory", "isTailored")}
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
    d = invoke("fixed", "--months", "12", "--purpose", "owner", "--repayment", "principal")
    assert d["results"] == ITEM["lendingRates"]
    assert d["meta"]["returned"] == d["meta"]["total"] == 2 and not d["meta"]["partial"]
    assert d["meta"]["product"]["fees"] == ITEM["fees"] and d["meta"]["warnings"]
    print("[PASS] fixture: standard and scheme tiers, fees and age")


if __name__ == "__main__":
    fixtures()
    live = cli.lookup(["simple", "--purpose", "investor"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", live["error"])
    else:
        assert live["results"] and not live["meta"]["partial"], live.get("error", live["meta"])
        assert all(r["loanPurpose"] == "INVESTMENT" for r in live["results"])
        print("[PASS] live", live["meta"]["returned"], "of", live["meta"]["total"])
