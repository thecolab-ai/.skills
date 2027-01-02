#!/usr/bin/env python3
"""Fixture checks, then live reads of the district and age figures."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture rates and failures")
    out = live("district rates", "district")
    if out:
        assert len(out["results"]) >= 20 and all(10 < x["rate_per_1000"] < 200 for x in out["results"])
    out = live("age groups", "age")
    if out:
        assert out["results"][0]["year"] == 2014 and out["meta"]["latest_data"] >= "2024-12-31"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
