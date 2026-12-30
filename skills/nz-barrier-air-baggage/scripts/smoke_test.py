#!/usr/bin/env python3
"""Check route bands and both equipment tables."""
from pathlib import Path
import cli


def fixture():
    template = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()
    groups = ("10kg checked-in baggage (Great Barrier Island, North Shore, Tauranga &amp; Whitianga flights) "
              "or 15kg checked-in baggage (Kaitaia &amp; Kerikeri flights)")
    price = ("For each fare paying passenger a luggage allowance of {0}kg is permitted (excluding Seat Only fares). "
             "Excess luggage may be carried at a discretionary extra charge, applied to luggage "
             "{0}kg and over at a rate of NZ${1} per kg, space available.")
    return template.format(groups=groups, first=price.format(10, "3.25"), second=price.format(15, "7.00"))


def check(page, kind_of_probe):
    for kind in ("bags", "equipment"):
        rows, meta = cli.parse(page, kind)
        assert meta["total"] == len(rows) == (2 if kind == "bags" else 3) and meta["latest_data"]
        print("[PASS]", kind_of_probe, kind, meta["total"], meta["latest_data"])


if __name__ == "__main__":
    check(fixture(), "fixture")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={"www.barrierair.co.nz"}, timeout=16, max_bytes=500_000)
    except cli.nzfetch.FetchError:
        print("[SKIP] Source unavailable")
    else:
        check(page, "live")
