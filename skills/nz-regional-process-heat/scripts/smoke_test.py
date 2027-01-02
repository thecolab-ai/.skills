#!/usr/bin/env python3
"""Fixture checks, then the whole live file."""
import cli
from live import probe
from test_contract import checks


def whole(answer):
    assert not answer["meta"]["partial"], answer["meta"]["skipped"]
    assert answer["meta"]["total"] >= 100 and len({r["region"] for r in answer["results"]}) >= 14
    assert answer["meta"]["latest_data"] and answer["meta"]["data_collected"]


if __name__ == "__main__":
    checks()
    print("[PASS] fixture rows, hidden counts, filters and failures")
    raise SystemExit(probe(cli, ["find", "--limit", "500"], whole))
