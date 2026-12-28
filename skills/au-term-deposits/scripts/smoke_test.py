#!/usr/bin/env python3
"""Check exact terms offline and query a current Bankwest deposit."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ITEM = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
LISTED = {k: v for k, v in ITEM.items() if k not in ("features", "constraints", "eligibility", "depositRates")}
PAGE = dict(meta=dict(totalRecords=1, totalPages=1), data=dict(products=[LISTED]), links={})


def invoke(*args, page=PAGE, item=ITEM, code=0, catalogue_url=None, detail_url=None):
    detail = item if isinstance(item, Exception) else {"data": item}
    replies = iter([(page, catalogue_url), (detail, detail_url)])

    def reply(url, **kwargs):
        data, final = next(replies)
        if isinstance(data, Exception):
            raise data
        return json.dumps(data).encode(), "application/json", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        data = cli.lookup([*args, "--json"], datetime(2026, 12, 23, tzinfo=timezone.utc))
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    d = invoke("bankwest", "--months", "12")
    assert d["results"] == ITEM["depositRates"][:1]
    m = d["meta"]
    assert m["returned"] == 1 and m["total"] == 2 and m["paging_complete"] and not m["partial"]
    assert m["product"]["constraints"] == ITEM["constraints"] and "90 days" in str(m["warnings"])
    assert invoke("bankwest")["results"] == ITEM["depositRates"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture terms, balance tiers and dates")
    data = cli.lookup(["bankwest"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert not data["meta"]["partial"] and len(data["results"]) == data["meta"]["total"], data
        print("[PASS] live Bankwest", len(data["results"]))
