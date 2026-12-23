#!/usr/bin/env python3
"""Check WaterConnect's monthly summary fixture and public JSON feed."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "summary.json"
TODAY = date(2026, 12, 23)


def check_fixture():
    data = cli.classify(json.loads(SAMPLE.read_text(encoding="utf-8")))
    rows = cli.read_season(data[2026], 2026, TODAY)
    assert len(rows) == 6 and rows[0]["month"] == "2026-07"
    assert rows[-1]["partial"] and rows[-1]["month"] == "2026-12"
    assert rows[0]["net_into_ml"] == 15461 and rows[-1]["volume_ml"] == 126554
    assert rows[4]["median_aud_per_ml"] == 296 and rows[4]["vwap_aud_per_ml"] == 613


def main():
    check_fixture()
    print("[PASS] fixture: counts, volumes and prices")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert 1 <= len(data["results"]) == data["meta"]["total_elapsed_months"] <= 12
    assert data["results"][-1]["partial"]
    print(f"[PASS] live: {len(data['results'])} months through {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
