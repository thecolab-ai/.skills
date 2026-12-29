#!/usr/bin/env python3
"""Check Lotterywest filters, publication and pagination offline."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGES, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    sample = deepcopy(PAGES)
    sample[0]["data"][0]["purpose"] = "Women’s long‑term café"
    assert invoke("--search", "Women's long-term cafe", pages=sample)["meta"]["returned"] == 1
    assert invoke("--search", "hall")["meta"]["returned"] == 2
    assert invoke("--region", "pilbara", "--search", "art project")["meta"]["returned"] == 1
    invoke("--search", "unknown example xyz", expected=2)
    invoke("--region", "Pilbara", "--search", "unknown example xyz", expected=2)
    for invalid in (["--region", "pil"], ["--search", " "], ["--page", "0"]):
        invoke(*invalid, expected=2)
    a, b = PAGES
    for changes in ({"hasPreviousPage": False}, {"totalCount": 4}, {"page": 1},
                    {"data": []}, {"data": [a["data"][0]]}):
        invoke(pages=[a, {**b, **changes}], expected=6)
    page = dict(a, data=[], totalCount=0, totalPages=0, hasNextPage=False)
    invoke(pages=[dict(page, totalPages=False)], expected=6)
    empty = invoke(pages=[page])
    assert empty["results"] == [] and "No grants listed" in empty["meta"]["notice"]
    assert invoke("--search", "hall", "--region", "Pilbara", pages=[page])["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "SIZE", 2), patch.object(cli.nzfetch, "fetch_json", return_value=page):
        assert_empty_text(cli.main, [], "No grants listed")
    for changes in ({"date": "2-Sep-2050"}, {"amount": "$-1"}, {"publication choice": "Withheld"},
                    {"organisation": ""}, {"state": "Unknown"}):
        broken = deepcopy(PAGES)
        broken[0]["data"][0].update(changes)
        result = invoke(pages=broken)
        assert result["meta"]["partial"] and result["meta"]["skipped_rows"] == [1]
        assert len(result["results"]) == 2 and "Example Arts Club" not in json.dumps(result)
        invoke("--search", "unknown example xyz", pages=broken, expected=6)
        invoke("--region", "Nowhere", pages=broken, expected=6)
    for page in broken:
        for record in page["data"]:
            del record["purpose"]
    invoke(pages=broken, expected=6)
    invoke(pages=[a, cli.nzfetch.FetchError("timeout")], expected=5)
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="7")], expected=4)
    assert limited["error"]["retry_after"] == "7"
    print(json.dumps(report))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    main()
