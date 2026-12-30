#!/usr/bin/env python3
"""Read rural hours and load charges."""
import cli


if __name__ == "__main__":
    from test_contract import check_outlets_and_rows, fixtures

    fixtures()
    check_outlets_and_rows()
    print("[PASS] fixture station hours, retailer filters, skipped rows and fees")
    doc = cli.lookup([])
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["station"] and r["hours_and_limits"] for r in doc["results"])
    print("[PASS] live", m["total"], "stations", m["latest_data"])
