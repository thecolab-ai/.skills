#!/usr/bin/env python3
"""Check all exhibition listings on the current diary page."""
import cli
from test_contract import fixtures

if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    data = cli.lookup([])
    code = data.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert not code, data.get("error")
        m = data["meta"]
        assert m["returned"] > 0 and m["returned"] + m["skipped_count"] == m["total"]
        assert all(r["start"] <= r["end"] and r["town"] for r in data["results"])
        print("[PASS] live", m["latest_data"], m["returned"], "unknown hours", m["unknown_hours"])
