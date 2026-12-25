#!/usr/bin/env python3
"""Read the current concession listings file."""
from unittest.mock import patch

import cli
from test_contract import check_fixtures


def main():
    with patch.object(cli.time, "sleep"):
        check_fixtures()
    print("[PASS] fixture old rates, empty IDs, missing eligibility and download errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    m = data["meta"]
    assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
    assert m["returned"] and not m["skipped_rows"], m
    assert any(r["program"] and r["more_information"] for r in data["results"])
    print("[PASS] live concession listings", m["returned"], "of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
