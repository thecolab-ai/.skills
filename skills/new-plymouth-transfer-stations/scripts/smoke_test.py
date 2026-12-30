#!/usr/bin/env python3
"""Read all published station panels and fees once."""
import cli


if __name__ == "__main__":
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", doc["error"]["message"])
        raise SystemExit(0)
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    meta = doc["meta"]
    fees = meta["council_schedule"]["fees"]
    assert fees and meta["total"] == meta["returned"] == len(doc["results"])
    assert all(r["address"] and r["hours"] and r["closed"] for r in doc["results"])
    print("PASS", meta["total"], "stations", len(fees), "fees", meta["latest_data"])
