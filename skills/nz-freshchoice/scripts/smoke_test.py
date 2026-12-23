#!/usr/bin/env python3
"""One public FreshChoice chooser request after offline checks."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture store cards and missing fields")
    try:
        rows = cli.fetch()
        assert len(rows) > 40 and all(r["address"] for r in rows)
        assert any(r["hours_label"] and r["phone"] and r["service_note"] for r in rows)
        print(f"[PASS] live directory with {len(rows)} branch cards")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] FreshChoice directory: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
