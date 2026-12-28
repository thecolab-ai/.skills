#!/usr/bin/env python3
"""Read one suggestion list and product page."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    for mode, value in [("search", "coffee machine"), ("product", "kinu-m47-phoenix-grinder")]:
        result = cli.lookup([mode, value])
        if result.get("error", {}).get("code") in (4, 5):
            print("[SKIP] live", result["error"]["message"])
            return
        rows, meta = result["results"], result["meta"]
        assert rows and len(rows) + meta["skipped_count"] == meta["listed"], result.get("error")
        assert all(r["url"].startswith(cli.PRODUCT) for r in rows)
        if mode == "product":
            assert all(r["price_aud"] and r["sku"] for r in rows)
        print("[PASS] live", mode, len(rows), "partial", meta["partial"])


if __name__ == "__main__":
    main()
