#!/usr/bin/env python3
"""Check offline cases and the statewide file."""
import argparse
from unittest.mock import patch

import cli
from fixture_checks import check_fixtures


def main():
    with patch.object(cli.time, "sleep"):
        check_fixtures()
    try:
        data = cli.search(argparse.Namespace(month="2026-11", lga=None, sa2=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] live gaming data: network error", exc)
        return 0
    except (ValueError, KeyError, TypeError, cli.csv.Error) as exc:
        print("[FAIL] live gaming data:", exc)
        return 1
    assert data["meta"]["returned"] == 1 and data["results"][0]["region"] == "Queensland"
    print("[PASS] live statewide months", data["meta"]["source_rows"], "latest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
