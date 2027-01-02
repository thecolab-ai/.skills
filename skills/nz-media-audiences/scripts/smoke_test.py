#!/usr/bin/env python3
"""Trimmed pages, then one live answer."""
from testkit import live
from test_contract import found, listed

listed()
found()
print("[PASS] fixture editions, findings, method and reports")
if data := live("findings"):
    assert data["meta"]["group"] == "general" and data["meta"]["year"] >= 2026
    assert sum("%" in r["text"] for r in data["results"]) >= 3 and data["meta"]["documents"]
    print(f"[PASS] live {data['meta']['edition']}: {len(data['results'])} passages")
