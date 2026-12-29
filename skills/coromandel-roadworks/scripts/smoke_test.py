#!/usr/bin/env python3
"""Read the complete roadworks notice list."""
import cli
from test_contract import fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture notice panels, searches and schedule")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", doc["error"]["message"])
        raise SystemExit(0)
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["title"] and r["paragraphs"] for r in doc["results"])
    print("[PASS] live", m["total"], "notices", m["schedule"]["caption"])
