#!/usr/bin/env python3
"""Fixture checks, then the newest report read live, once for each command."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture KPIs, measures, faults and input errors")
    kpis = live("KPIs", "kpis")
    if kpis:
        assert len(kpis["results"]) >= 10 and "partial" not in kpis["meta"], kpis
        print(f"[PASS] live KPIs, {kpis['meta']['latest_data']}: {len(kpis['results'])}")
    measures = live("measures", "measures")
    if measures:
        assert len(measures["results"]) >= 50 and "partial" not in measures["meta"], measures["meta"].get("warnings")
        print(f"[PASS] live measures: {len(measures['results'])}, the number the report counts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
