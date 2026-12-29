#!/usr/bin/env python3
"""Check both the pizza price list and gallery."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture size key, prices, missing rows and errors")
    try:
        rows, modified = cli.fetch()
        assert len(rows) == 18 and sum(r["price_listed"] for r in rows) == 13
        assert any(r["name"] == "Pepperoni" and r["slice_nzd"] > 0 for r in rows)
        print("[PASS] live Sal's NZ menu modified", modified)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] pizza menu check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
