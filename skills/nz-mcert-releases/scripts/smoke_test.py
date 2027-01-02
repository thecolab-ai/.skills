#!/usr/bin/env python3
"""Saved pages first, then the live catalogue and its newest document."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: catalogue, filters, dates, lost pages, document pages and errors")
answer = live(["list", "--limit", "500"])
if answer:
    meta = answer["meta"]
    assert meta["matches"] >= 40 and meta["latest_data"] >= "2026-12-16" and len({item["url"] for item in answer["results"]}) == len(answer["results"])
    print("[PASS] live:", meta["documents_read"], "of", meta["catalogue_total"], "documents")
    newest = live(["document", answer["results"][0]["url"]])
    if newest:
        assert newest["results"][0]["title"] == answer["results"][0]["title"] and newest["results"][0]["download"]
        print("[PASS] live: newest document page")
