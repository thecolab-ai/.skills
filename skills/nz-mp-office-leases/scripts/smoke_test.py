#!/usr/bin/env python3
"""Fixture checks, then the newest and the oldest disclosure live."""
from checks import smoke
from test_contract import offline

if __name__ == "__main__":
    raise SystemExit(smoke(
        offline,
        (("list",), lambda d: d["meta"]["latest_data"] >= "2026-06-30" and any(r["actual_paid_per_month"] for r in d["results"])),
        (("list", "--as-at", "2022-09-30"), lambda d: len(d["results"]) == 7),
    ))
