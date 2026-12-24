#!/usr/bin/env python3
"""Check the real sample and reconcile a live citywide breakdown."""
import cli
from test_contract import ROWS


if __name__ == "__main__":
    groups, skipped, count = cli.registration_groups(ROWS, 490)
    assert len(groups) == 6 and not skipped and count == 490
    print("[PASS] fixture separates dog permits and registrations")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    m = data["meta"]
    assert m["paging_complete"] and not m["skipped_count"]
    assert sum(r["registrations"] for r in data["results"]) == m["registrations"] > 0
    print("[PASS]", m["latest_data"], m["registrations"], "registrations", m["returned"], "breed groups")
