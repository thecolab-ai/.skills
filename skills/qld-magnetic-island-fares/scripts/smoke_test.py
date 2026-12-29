#!/usr/bin/env python3
"""Check offline cases and a live fare table."""
import argparse

import cli
from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        data = cli.search(argparse.Namespace(kind=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] live fare page: network error", exc)
        return 0
    except ValueError as exc:
        print("[FAIL] live fare page:", exc)
        return 1
    assert data["results"][0]["return_fare"] and data["meta"]["latest_data"]
    print("[PASS] live price rows", data["meta"]["source_rows"], "updated", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
