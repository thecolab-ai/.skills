#!/usr/bin/env python3
"""Run the offline checks and read one page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture listings, prices, filters and paging")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == min(m["page_size"], m["total"])
    assert data["results"] and all(r["gst"] and r["price_display"] for r in data["results"])
    print("[PASS] live first page", m["returned"], "of", m["total"])


if __name__ == "__main__":
    main()
