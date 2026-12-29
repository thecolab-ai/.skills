#!/usr/bin/env python3
"""Check example prices offline, then both live LPG4U sources."""
from test_contract import check
import cli


if __name__ == "__main__":
    check()
    print("[PASS] fixture prices, rental restrictions and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data
    m = data["meta"]
    assert m["returned"] == m["total"] and not m["partial"] and m["surcharge_nzd"] is None
    assert {r["service"] for r in data["results"]} == {"delivery", "swap", "annual rental", "monthly rental"}
    print("[PASS] live delivery, swap and rental terms", m["latest_data"])
