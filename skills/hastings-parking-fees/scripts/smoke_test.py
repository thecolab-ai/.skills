#!/usr/bin/env python3
"""Read the published Hastings parking schedule."""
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
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["label"] and r["amount_nzd"] for r in doc["results"])
    print("PASS", m["total"], "fees through", m["latest_data"])
