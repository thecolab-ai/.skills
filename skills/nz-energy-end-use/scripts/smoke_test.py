#!/usr/bin/env python3
"""Fixture checks, then one live question."""
import cli
from live import probe
from test_contract import checks


def ev(answer):
    assert not answer["meta"]["partial"] and len(answer["results"]) >= 9
    assert all(r["sector"] == "Road Transport" and r["fuel"] == "Electricity" for r in answer["results"])
    assert 100 < answer["meta"]["totals_by_year"][-1]["sum_tj"] < 100_000


if __name__ == "__main__":
    checks()
    print("[PASS] fixture rows, absent figures, filters and failures")
    raise SystemExit(probe(cli, ["electric-vehicles"], ev))
