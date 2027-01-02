#!/usr/bin/env python3
"""Offline checks of the street parking lookup."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def main() -> int:
    reader_checks()
    fixtures()
    common_checks(cli, [], URL, required="Control")

    # An area code is matched whole: C1 is not C11, and A1 is not A13.
    _, server = ask(cli, ["--area", "a1"], 0, match=lambda a, f: "PayMyParkAreaCode IN" not in a.get("where", ""))
    assert any("PayMyParkAreaCode IN ('A1')" in a.get("where", "") for a in server.asked)
    for bad in (["--area", "I"], ["--area", "Z9"], ["--area", ""], ["--control", "free"], ["--summary", "--format", "geojson"]):
        assert "I4" in ask(cli, bad, 2)[0]["error"]["message"] or bad[0] != "--area" or not bad[1]

    metered, _ = ask(cli, ["--control", "metered"])
    assert {r["segment_id"] for r in metered["results"]} == {20, 139, 877, 1585, 2770, 2810}
    data, _ = ask(cli, ["--summary"])
    assert sum(r["segments"] for r in data["results"]) == data["meta"]["segments_matched"] == 8
    # Kerbs that differ only in being unavailable stay apart.
    assert {r["service_status"] for r in data["results"] if r["paymypark_area"] == "I4"} == {"Active", "Temporarily unavailable"}

    near, server = ask(cli, ["--lat", "-43.5334", "--lon", "172.6386", "--radius", "150"])
    distances = [r["distance_m"] for r in near["results"]]
    assert distances == sorted(distances) and near["results"][0]["paymypark_area"] == "I4"
    assert near["meta"]["search_area"] == {"latitude": -43.5334, "longitude": 172.6386, "radius_m": 150}
    shapes, _ = ask(cli, ["--format", "geojson"])
    assert shapes["type"] == "FeatureCollection" and shapes["features"][0]["geometry"]["type"] == "MultiLineString"

    # A negative or non-numeric price is never shown as a price.
    def bad_price(layers):
        layers[URL]["features"][0]["attributes"]["HourlyRate"] = -5.2
        layers[URL]["features"][1]["geometry"] = {"paths": []}
    data, _ = ask(cli, [], change=bad_price)
    assert data["results"][0]["hourly_rate_nzd"] is None and data["results"][0]["source_errors"] == {"hourly_rate_nzd": "-5.2"}
    assert data["results"][1]["source_errors"] == {"location": "unusable coordinates"} and len(data["results"]) == 8
    shown = text(cli, [])
    assert "Metered, $5.20 an hour, P60" in shown and "Metered, no rate recorded" in shown and "$0.00 an hour" in shown
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
