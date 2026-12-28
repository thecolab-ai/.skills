#!/usr/bin/env python3
"""Probe the current gas catalogue of one energy retailer."""
import io
import json
from contextlib import redirect_stdout

import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture AER paging and plan detail")
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["search", "agl", "gas", "2000", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert code == 0, data.get("error")
    meta = data["meta"]
    assert meta["complete"] and meta["scanned"] >= len(data["results"]) > 0
    assert all(r["postcode"] == "2000" and r["fuelType"] == "GAS" for r in data["results"])
    print("[PASS] live AER gas plan lookup", meta["returned"], "of", meta["scanned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
