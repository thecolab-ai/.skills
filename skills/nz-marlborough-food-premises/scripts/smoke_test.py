#!/usr/bin/env python3
"""Check the saved records, then one live search."""
from contextlib import redirect_stdout
import io
import json

import cli
from offline import Layer, ask, saved

RECORDS = json.loads(saved("layer.json"))


def fixture():
    data = ask(cli, Layer(RECORDS), "search", "bakery")
    assert [(r["name"], r["address"], r["registration"]) for r in data["results"]] == [
        ("Brumby's Bakery", "65 Queen Street Blenheim", "Food Control Plan"), ("Redwood Bakery", "75 Cleghorn Street Blenheim", "Food Control Plan")]
    assert data["meta"]["other_licence_types"] == {"Camping Ground": 1, "Funeral Director": 1} and not data["meta"]["partial"]


def main():
    fixture()
    print("[PASS] fixture bakery search")
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main(["search", "--address", "Picton", "--json"])
    data = json.loads(out.getvalue())
    if "error" in data:
        outage = data["error"]["message"].startswith("network error")
        print("[SKIP]" if outage else "[FAIL] live", data["error"]["message"])
        return 0 if outage else 1
    assert data["meta"]["food_records"] > 150 and data["meta"]["matched"] > 5
    assert all("picton" in r["address"].lower() for r in data["results"])
    print("[PASS] live", data["meta"]["matched"], "of", data["meta"]["food_records"], "food records have a Picton address")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
