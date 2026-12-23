#!/usr/bin/env python3
"""Read one public contents page per island."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture dates, items and box types")
    try:
        for island in ("north", "south"):
            label, rows = cli.fetch(island)
            assert len(rows) == 9 and all(r["items"] for r in rows)
            print(f"[PASS] live {island}, {label}, {len(rows)} boxes")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError, cli.ZoneInfoNotFoundError) as exc:
        print(f"[FAIL] contents: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
