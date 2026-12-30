#!/usr/bin/env python3
"""Compare the readable lift rows with Perisher's own legend."""
import cli
from test_contract import fixture

if __name__ == "__main__":
    fixture()
    print("[PASS] synthetic report")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        meta = data["meta"]
        assert meta["returned"] == meta["total"] and not meta["partial"], meta
        print("[PASS]", meta["total"], "lifts", meta["published_totals"])
