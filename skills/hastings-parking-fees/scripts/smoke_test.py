#!/usr/bin/env python3
"""Read the published Hastings parking schedule."""
import cli


if __name__ == "__main__":
    doc = cli.lookup([])
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["label"] and r["amount_nzd"] for r in doc["results"])
    print("PASS", m["total"], "fees through", m["latest_data"])
