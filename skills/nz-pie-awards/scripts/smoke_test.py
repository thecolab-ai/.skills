#!/usr/bin/env python3
"""Check the 2026 Supreme winner against the full category page."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture pie awards, filters and failures")
    try:
        rows = cli.fetch("2026")
        assert len(rows) == 104
        assert [r["bakery"] for r in rows if r["supreme"]] == ["Levain Artisan Bakery"]
        print("[PASS] live 2026 placements and Supreme winner")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] awards check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
