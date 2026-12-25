#!/usr/bin/env python3
"""Read summer camping labels and conditions."""
import cli


if __name__ == "__main__":
    doc = cli.lookup([])
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["site"] and r["camping_label"] for r in doc["results"])
    print("[PASS] live", m["total"], "sites", m["latest_data"])
