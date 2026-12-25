#!/usr/bin/env python3
"""Check conditions and verify list coverage against the live status filters."""
from test_contract import cli, fixture_checks


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture dates, restrictions and skipped records")
    data = cli.lookup(["--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        meta = data["meta"]
        assert meta["total"] == meta["returned"] + meta["skipped_count"] and meta["paging_complete"]
        assert meta["returned"] and all(r["reasons"] and r["classification"] for r in data["results"])
        print("[PASS] live", meta["returned"], "of", meta["total"], "areas", meta["latest_data"])
