#!/usr/bin/env python3
"""Trimmed pages, then two live answers."""
from testkit import live
from test_contract import rules_and_totals, studios

studios()
rules_and_totals()
print("[PASS] fixture recipients, bands, rules, dates and totals")
if data := live("recipients"):
    years = data["meta"]["years"]
    assert years["2024"]["recipients"] >= 30 and years["2024"]["bands_published"] and years["2026"]["recipients"] >= 40
    print(f"[PASS] live recipients: {len(data['results'])} across {len(years)} years")
if data := live("scheme"):
    assert any("20%" in r.get("text", "") for r in data["results"])
    print("[PASS] live scheme rules")
