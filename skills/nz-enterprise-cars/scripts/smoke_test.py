#!/usr/bin/env python3
"""Check fixtures then the public listing sitemap."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture vehicle prices, units and sitemap checks")
    data = cli.lookup(["--limit", "1"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert "error" not in data, data
    m = data["meta"]
    assert m["matched"] + m["skipped_count"] == m["total"] and (not m["total"] or data["results"][0]["stock"])
    print("[PASS] live index", m["matched"], "verified paths")


if __name__ == "__main__":
    main()
