#!/usr/bin/env python3
"""Check regular cards and the separate NZ value offer."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture offers, regular sizes and failures")
    try:
        rows = cli.menu(cli.page(cli.MENU))
        assert any(not r["weekday"] and r["size"] for r in rows)
        print(f"[PASS] live menu with {len(rows)} entries")
        cli.add_offers(rows, cli.page(cli.HOME))
        assert sum(r["price_nzd"] is not None for r in rows) == 7
        print("[PASS] live seven-day value schedule and price")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] sushi menu check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
