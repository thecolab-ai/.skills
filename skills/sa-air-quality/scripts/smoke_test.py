#!/usr/bin/env python3
"""Check a recorded EPA hour and the live latest report."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/hour.xml").read_text()
NOW = datetime.fromisoformat("2026-12-23T21:40:00+10:30")


def fixture():
    local, link, rows = cli.parse(PAGE, NOW)
    assert local.isoformat() == "2026-12-23T21:00:00+10:30" and len(rows) == 10
    assert "2026-12-23+21" in link
    sites = {r["site"]: r for r in rows}
    assert sites["CBD"]["pm10_24h_ug_m3"] == 18.5
    assert sites["CBD"]["co_8h_ppm"] == -0.01
    assert sites["North Haven"]["pm2_5_1h_ug_m3"] == 0
    assert sites["Oliver St"]["pm2_5_1h_ug_m3"] is None
    assert sites["North Haven"]["o3_4h_ppm"] == 0.017
    print("[PASS] fixture hourly and rolling concentrations, zero, negative and missing values")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    assert len(data["results"]) == data["meta"]["total_stations"] == 10
    print("[PASS] live EPA stations at", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
