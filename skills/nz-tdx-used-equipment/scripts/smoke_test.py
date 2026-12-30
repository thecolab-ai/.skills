#!/usr/bin/env python3
"""Run the offline checks and read one page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture prices, categories and conflicts")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"]
    assert data["results"] and all(r["reference"] and r["listing_url"] for r in data["results"])
    print("[PASS] live verified", m["returned"], "of", m["total"])


if __name__ == "__main__":
    main()
