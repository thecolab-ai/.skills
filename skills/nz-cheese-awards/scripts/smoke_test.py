#!/usr/bin/env python3
"""Probe the fixed 2026 edition after fixture checks."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture award sections, filters and failures")
    try:
        rows, published = cli.fetch()
        assert published == "2026-03-19" and len(rows) == 198
        assert any("Monte Cristo" in r["winner"] and r["award"] == "champion" for r in rows)
        print("[PASS] live 2026 award listings and commercial champion")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] awards check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
