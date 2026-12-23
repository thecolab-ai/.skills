#!/usr/bin/env python3
"""Check trimmed report tables and fetch the latest edition."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")
REPORT = (ROOT / "report.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 23)
SUBSET = {key: cli.REQUIRED[key] for key in [("Australia", "winter"), ("New South Wales", "summer")]}


def check_fixture():
    url, edition = cli.latest(INDEX, TODAY)
    assert edition == "December 2026" and url.endswith("/december-2026")
    with patch.object(cli, "REQUIRED", SUBSET):
        updated, rows = cli.parse(REPORT, edition, TODAY)
    assert len(rows) == 9 and updated.endswith("+11:00")
    assert rows[0]["area_thousand_ha"] == 10573 and rows[0]["production_kt"] == 31959
    assert rows[5]["crop"] == "Grain sorghum" and rows[5]["yield_t_per_ha"] == 4.1
    assert rows[6]["area_change_pct"] == -34.8 and rows[6]["production_change_pct"] == -35.8
    assert "estimates" in rows[-1]["table"] and "area harvested" in rows[-1]["note"]


def main():
    check_fixture()
    print("[PASS] fixture: wheat, grain sorghum, cotton and rice")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert len(data["results"]) == data["meta"]["total_rows"] >= 26
    assert {row["season"] for row in data["results"]} == {"summer", "winter"}
    print(f"[PASS] live: {len(data['results'])} rows for {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
