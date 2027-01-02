#!/usr/bin/env python3
"""Fixture checks, then a small live check of StudyLink's notices."""
import sys

import cli
from studylink import SourceError
from test_contract import check_fixtures


def live(label, argv, check):
    try:
        args = cli.build_parser().parse_args(argv)
        check(*args.action(args))
    except SourceError as exc:
        if exc.code in (4, 5):
            print(f"[SKIP] {label}: {exc}")
            return True
        print(f"[FAIL] {label}: {exc}")
        return False
    print(f"[PASS] {label}")
    return True


def news(results, meta):
    assert results and meta["archive_years"], meta
    assert all(item["title"] and item["published"] and item["url"].startswith("https://") for item in results)


def christmas(results, meta):
    notice = results[0]
    assert notice["payment_dates"] or notice["payment_notes"], notice
    assert notice["closed"] and notice["last_date"] > notice["published"], notice


def main() -> int:
    check_fixtures()
    print("[PASS] fixture holiday notices, apply date, partial answers and errors")
    done = [live("live news list", ["notices"], news),
            live("live Christmas notice", ["holidays", "christmas"], christmas)]
    return 0 if all(done) else 1


if __name__ == "__main__":
    sys.exit(main())
