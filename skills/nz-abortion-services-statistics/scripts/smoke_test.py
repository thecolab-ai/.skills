#!/usr/bin/env python3
"""Fixture checks, then two live reads of the newest report."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture tables, suppressed cells and failures")
    out = live("districts of service", "service")
    if out:
        assert len(out["results"]) >= 15 and out["meta"]["latest_data"] >= "2025-12-31"
    out = live("national telehealth", "channels")
    if out:
        assert out["results"][0]["year"] == 2022 and out["results"][-1]["total"] > 5000
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
