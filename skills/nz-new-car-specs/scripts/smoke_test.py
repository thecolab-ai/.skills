#!/usr/bin/env python3
"""Check reduced guide markup and one live make."""
from datetime import date
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/guide.html").read_text(encoding="utf-8")


def fixtures():
    (ev, van, hybrid), period, skipped = cli.parse(SAMPLE, date(2026, 12, 31))
    assert ev["rrp_nzd"] == 38111 and ev["offer_nzd"] == 34123
    assert ev["offer_label"] == "OFFER · ends 31 Dec" and ev["consumption_unit"] == "kWh/100km"
    assert ev["co2_g_km"] == "0" and ev["seconds_0_100_kmh"] is None
    assert van["price_as_shown"] == "POA" and van["rrp_nzd"] is van["fuel"] is van["wltp_combined"] is None
    assert hybrid["consumption_unit"] == "L/100km" and hybrid["power_kw"] == "110/152"


def main():
    fixtures()
    print("[PASS] fixture offers, POA and consumption units")
    result = cli.read(["Toyota"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["guide_total"] >= len(result["results"]) > 0
    assert all(car["make"] == "Toyota" for car in result["results"])
    print("[PASS] live guide totals and Toyota variants")


if __name__ == "__main__":
    raise SystemExit(main())
