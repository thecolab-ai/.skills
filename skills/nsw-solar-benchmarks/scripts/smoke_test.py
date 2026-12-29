#!/usr/bin/env python3
"""Check fixtures and the live IPART history."""
from test_contract import fixture_checks, cli

fixture_checks()
print("[PASS] fixture unit conflict, years and changed rows")
out = cli.run(["--json"])
if out.get("error", {}).get("code") in (4, 5):
    print("[SKIP]", out["error"]["message"])
else:
    assert "error" not in out, out.get("error")
    meta = out["meta"]
    assert meta["total"] == len(out["results"]) + meta["skipped_count"] and meta["paging_complete"]
    assert all(r["unit"] == "c/kWh" for r in out["results"])
    print("[PASS] live", meta["returned"], "benchmarks through", meta["latest_data"])
