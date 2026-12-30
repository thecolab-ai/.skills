#!/usr/bin/env python3
"""One bounded GeoNet historical query."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture UTC origin, local day, GeoJSON, unknowns and non-earthquakes")
    data = cli.run(["2016-11-14", "--min-mag", "7", "--json"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error:", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    assert any(r["public_id"] == "2016p858000" and r["magnitude"] >= 7 and
               r["origin_nz"].startswith("2016-11-14") for r in data["results"])
    print("[PASS] live Kaikōura earthquake on NZ date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
