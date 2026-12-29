#!/usr/bin/env python3
"""One public calendar request."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture calendar fields, filters and failures")
    data = cli.lookup(["--json"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    m = data["meta"]
    assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
    assert data["results"] and all(r["first_date"] <= r["last_date"] for r in data["results"])
    print("[PASS] live upcoming calendar", m["returned"], "dated sales")


if __name__ == "__main__":
    main()
