#!/usr/bin/env python3
"""Read the current on-street and off-street tables once."""
import cli


if __name__ == "__main__":
    doc = cli.lookup(["charges"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", doc["error"]["message"])
        raise SystemExit(0)
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    meta = doc["meta"]
    assert meta["total"] == meta["returned"] == len(doc["results"]) and meta["conditions"]
    assert {row["kind"] for row in doc["results"]} == {"On street parking", "Off street parking"}
    print("PASS", meta["total"], "areas", meta["latest_data"])
