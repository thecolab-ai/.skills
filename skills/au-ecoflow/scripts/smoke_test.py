#!/usr/bin/env python3
"""Read the full EcoFlow Australia collection."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    rows, m = result["results"], result["meta"]
    assert rows and m["paging_complete"] and len(rows) == m["returned"], result.get("error")
    assert len({r["variant_id"] for r in rows}) == len(rows)
    assert all(r["price_aud"] and r["updated_at"] for r in rows)
    print("[PASS] live", m["products"], "products", len(rows), "variants, partial", m["partial"])


if __name__ == "__main__":
    main()
