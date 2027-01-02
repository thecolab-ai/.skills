#!/usr/bin/env python3
"""Check the saved records, then look one mooring up live."""
from contextlib import redirect_stdout
import io
import json

import cli
from offline import Layer, ask, saved

RECORDS = json.loads(saved("layer.json"))


def fixture():
    row, = ask(cli, Layer(RECORDS), "lookup", "1669")["results"]
    assert row == {
        "mooring_number": "1669", "consent_number": "071149.01", "decision": "Granted", "consent_status": "Active", "expiry_date": "2028-01-31",
        "depth_at_mean_high_water_m": 18, "depth_at_mean_low_water_springs_m": 16, "vessel_length_m": 18, "tackle_length_m": 26,
        "swing_circle_radius_m": 38, "block_weight_kg": 5000, "stern_tie": False, "club_mooring": True, "lon": 174.276519, "lat": -41.163323}


def main():
    fixture()
    print("[PASS] fixture mooring 1669")
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main(["search", "--club", "--status", "active", "--json"])
    data = json.loads(out.getvalue())
    if "error" in data:
        outage = data["error"]["message"].startswith("network error")
        print("[SKIP]" if outage else "[FAIL] live", data["error"]["message"])
        return 0 if outage else 1
    assert data["meta"]["matched"] > 10 and not data["meta"]["incomplete"]
    assert all(r["club_mooring"] and r["consent_status"] == "Active" and r["lon"] for r in data["results"])
    print("[PASS] live", data["meta"]["matched"], "active club moorings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
