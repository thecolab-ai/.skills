#!/usr/bin/env python3
"""Check live grid structure and a point near Hobart."""
from test_contract import POINT, cli, fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: OVATION grid and date line")
    result = cli.query([*POINT, "--format", "geojson"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            raise SystemExit(0)
        raise SystemExit("[FAIL] live: " + error["message"])
    assert result["meta"]["total"] == len(result["features"]) == 1
    assert result["features"][0]["geometry"]["coordinates"] == [147, -43]
    print("[PASS] live: NOAA forecast", result["meta"]["forecast_time"])
