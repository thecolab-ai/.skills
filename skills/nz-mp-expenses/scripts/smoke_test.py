#!/usr/bin/env python3
"""Fixture checks, then the newest quarter live."""
from checks import smoke
from test_contract import offline

if __name__ == "__main__":
    raise SystemExit(smoke(
        offline,
        (("totals",), lambda d: d["results"][0]["parliamentary_service_total"] > 100_000 and d["results"][0]["members_listed"] >= 100),
        (("quarters",), lambda d: len(d["results"]) >= 70),
    ))
