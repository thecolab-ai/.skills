#!/usr/bin/env python3
"""Check the saved pages, then the topic list and the vehicle rate table live."""
from contextlib import redirect_stdout
import io
import json

import cli
from offline import ask, saved

PROOF = cli.FOLDER + "proof-of-transport-costs-01.html"
RENTAL = cli.FOLDER + "rental-equipment-01.html"
PAGES = {cli.INDEX: saved("contents.html"), PROOF: saved("transport-proof.html"), RENTAL: saved("rental.html")}


def fixture():
    row, = ask(cli, PAGES, "read", "proof of transport costs", "--section", "private vehicle")["results"]
    table, = row["sections"][0]["tables"]
    assert table == [["cc rating", "paid per kilometre"], ["Up to 1000", "29 cents per km"], ["1000-1350", "30 cents per km"],
                     ["1351-2000", "35 cents per km"], ["Over 2000", "40 cents per km"]]


def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


def main():
    fixture()
    print("[PASS] fixture vehicle rates")
    listing = live("topics")
    if "error" not in listing:
        assert len(listing["results"]) > 40, len(listing["results"])
        print("[PASS] live topic list", len(listing["results"]))
        listing = live("read", "proof-of-transport-costs-01")
    if "error" in listing:
        outage = listing["error"]["code"] in (4, 5)
        print("[SKIP]" if outage else "[FAIL] live", listing["error"]["message"])
        return 0 if outage else 1
    tables = [t for s in listing["results"][0]["sections"] for t in s["tables"]]
    assert any("per k" in c for t in tables for row in t for c in row), tables
    print("[PASS] live vehicle rates, page changed", listing["meta"].get("latest_data"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
