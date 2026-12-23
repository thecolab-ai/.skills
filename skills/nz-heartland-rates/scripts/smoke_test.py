#!/usr/bin/env python3
"""Check fixtures, then verify both formats with one request."""
from unittest.mock import patch

import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture accounts, deposits, dates and errors")
    try:
        page = cli.nzfetch.fetch_text(cli.SOURCE_URL, timeout=10, allowed_hosts={"www.heartland.co.nz"},
                                      max_bytes=1_000_000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
        return 0
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        for command, count in (("savings", 6), ("terms", 14)):
            data = cli.lookup([command])
            assert "error" not in data, data
            assert len(data["results"]) == data["meta"]["total"] == count
            print("[PASS] live", command, count, data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
