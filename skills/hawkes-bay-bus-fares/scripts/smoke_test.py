#!/usr/bin/env python3
"""Read both active fare tables."""
import cli


if __name__ == "__main__":
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", doc["error"]["message"])
        raise SystemExit(0)
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"], m
    assert {r["zones"] for r in doc["results"]} == {1, 2} and m["conditions"]
    print("PASS", m["total"], "fares", m["latest_data"])
