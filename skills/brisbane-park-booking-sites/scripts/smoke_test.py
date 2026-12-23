#!/usr/bin/env python3
"""Check the council site export and its independently supplied count."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture site details, partials, map and failures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data.get("error")
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"] and m["paging_complete"]
    assert any(not r["unknown"] for r in data["results"])
    print("[PASS] live park sites", m["returned"], "partial", m["partial"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
