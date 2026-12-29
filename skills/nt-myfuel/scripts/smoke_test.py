#!/usr/bin/env python3
"""Check an example fuel map and the live All NT response."""
from contextlib import redirect_stdout
import html
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]


def sample():
    data = json.loads((SKILL / "tests/fixtures/map.json").read_text())
    first = data["FuelOutlet"][0]
    for i in range(2, 10):
        data["FuelOutlet"].append(dict(first, FuelOutletId=i, RegionId=i, OutletName=f"Sample {i}",
                                        Suburb="Elsewhere", Postcode="0870", AvailableFuels=[]))
    return data


def page(data):
    payload = html.escape(json.dumps(data))
    return f'<html><input type="hidden" id="serverJson" value="{payload}" /></html>'


def fixture():
    rows, inactive, skipped = cli.parse(page(sample()))
    assert inactive == 0 and not skipped
    assert len(rows) == 9 and rows[0]["outlet"] == "Example Fuel & Shop"
    u91, diesel = rows[0]["fuels"]
    assert u91["price_cents_per_litre"] == 195.1 and u91["listed_available"]
    assert diesel["price_cents_per_litre"] is None and not diesel["listed_available"]
    assert rows[-1]["fuels"] == []
    print("[PASS] fixture map, scheduled price exclusion and unavailable fuel")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--postcode", "0800", "--fuel", "U91", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert data["meta"]["map_outlets"] > 100 and data["meta"]["returned_fuels"] > 0
    assert all(r["postcode"] == "0800" and r["fuels"][0]["code"] == "U91" for r in data["results"])
    print("[PASS] live map and Darwin U91 selection")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
