#!/usr/bin/env python3
"""Check a trimmed series and live monthly region coverage."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path

import cli

SKILL = Path(__file__).resolve().parents[1]
BODY = (SKILL / "tests/fixtures/offences.csv").read_bytes()
MONTH = cli.month_number(2023, 12)


def fixture():
    stamp, n, rows, warning, partial = cli.read_series(BODY, dict(latest=MONTH), date(2026, 12, 23), MONTH, None, "02")
    assert not warning and not partial
    assert stamp == date(2026, 12, 1) and n == 15
    groups = {r["region"]: r for r in rows}
    assert groups["Darwin"]["offences"] == 70 and len(groups["Darwin"]["breakdown"]) == 2
    assert groups["NT Balance"]["offences"] == 7 and len(groups["NT Balance"]["breakdown"]) == 1
    print("[PASS] fixture region aggregation and joint assault involvement")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    meta = data["meta"]
    assert meta["month"] == meta["latest_data"] and meta["provisional"]
    assert {r["region"] for r in data["results"]} == set(cli.REGIONS)
    assert meta["recorded_offences"] == sum(r["offences"] for r in data["results"])
    print("[PASS] live NT release, totals and seven regions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
