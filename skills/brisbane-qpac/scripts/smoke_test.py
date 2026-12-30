#!/usr/bin/env python3
"""Check QPAC fixtures and one live results page."""
import argparse

import cli
from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        data = cli.search(argparse.Namespace(query=None, page=1))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
        return 0
    except ValueError as exc:
        print("[FAIL] live listing", exc)
        return 1
    assert len(data["results"]) + data["meta"].get("skipped_count", 0) == min(10, data["meta"]["total"])
    print("[PASS] QPAC first page", len(data["results"]), "of", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
