#!/usr/bin/env python3
"""Read all current station groups from the council."""
import cli


if __name__ == "__main__":
    doc = cli.lookup([])
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    meta = doc["meta"]
    assert meta["total"] == meta["returned"] == len(doc["results"]) and not meta["partial"]
    assert meta["cutoff"] and meta["holiday_closures"] and meta["summer"]
    for row in doc["results"]:
        print(row["address"], "weighbridge", row["weighbridge"], "after hours listed", row["after_hours_listed"])
    print("[PASS] live", meta["total"], "stations, regular schedule from", meta["latest_data"])
