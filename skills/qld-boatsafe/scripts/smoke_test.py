#!/usr/bin/env python3
"""Read the current BoatSafe listings file."""
from unittest.mock import patch

import cli
from test_contract import check_fixtures


def main():
    with patch.object(cli.time, "sleep"):
        check_fixtures()
    print("[PASS] fixture flags, area filters, unknown fields and download errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    m = data["meta"]
    assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
    assert m["returned"] and not m["warnings"], m
    assert any(r["area_serviced"] and r["boat"] for r in data["results"])
    print("[PASS] live BoatSafe listings", m["returned"], "of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
