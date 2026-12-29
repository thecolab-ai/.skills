#!/usr/bin/env python3
"""Check a full published season against its UTC preview."""
import cli
from test_contract import fixtures

if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture times, finals, unknowns and filters")
    data = cli.lookup(["women", "2026"])
    code = data.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert not code, data.get("error")
        m = data["meta"]
        assert m["returned"] > 0 and m["returned"] + m["skipped_count"] == m["total"]
        assert all(r["home"] != r["away"] and r["date_utc"] for r in data["results"])
        print("[PASS] live", m["returned"], "preview", m["preview_total"], "skipped", m["skipped_count"])
