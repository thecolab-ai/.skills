#!/usr/bin/env python3
"""Trimmed pages, then two live answers."""
from testkit import live
from test_contract import category_pages, front_page

front_page()
category_pages()
print("[PASS] fixture titles, dates, services and paging")
if data := live("latest"):
    assert len(data["results"]) >= 10 and all(r["url"].startswith("http") for r in data["results"])
    print(f"[PASS] live front page: {len(data['results'])} titles, newest {data['meta']['latest_data']}")
if data := live("category", "Documentary", "--page", "2"):
    assert data["meta"]["pages"] >= 2 and data["results"]
    print(f"[PASS] live documentary page 2 of {data['meta']['pages']}")
