#!/usr/bin/env python3
"""One collection, one detail, no account or purchases."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture visibility, paging, price, dates and errors")
    try:
        rows, count, pages = cli.collection(cli.ROOT + "/collections/beef")
        assert 0 < len(rows) <= count and pages >= 1
        print(f"[PASS] live beef collection, {len(rows)} public listings")
        result = cli.pack(rows[0])
        assert result["price_nzd"] and "pack_label" in result
        print("[PASS] live product page and feed agree")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] storefront check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
