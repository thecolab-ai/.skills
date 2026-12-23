#!/usr/bin/env python3
"""Check the real trimmed fixture, then read a single live collection."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json"
NOW = datetime.fromisoformat("2026-12-23T21:40:00+11:00")


def check_fixture():
    rows = cli.parse_feed(json.loads(SAMPLE.read_text()), NOW)
    sites = {r["site"]: r for r in rows}
    assert len(sites) == 3
    assert sites["Newcastle Beach"]["pollution_forecast"] == "Unlikely"
    beach = sites["Terrigal Beach"]
    assert beach["pollution_forecast"] == "Possible" and beach["sample_result"] == "Good"
    assert beach["sample_observed"].startswith("2026-12-21")
    missing = sites["Shelley Beach (Moruya Heads)"]
    assert missing["forecast_state"] == "unavailable" and missing["forecast_timestamp"] is None
    print("[PASS] fixture separates forecast, missing forecast and dated sample")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--site", "Newcastle Beach", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live Beachwatch exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live Beachwatch exit code {code}: {data['error']['message']}")
        return 1
    row = data["results"][0]
    assert row["site"] == "Newcastle Beach" and row["sample_observed"]
    assert data["meta"]["latest_data"] and data["meta"]["feed_count"] > 1
    assert row["forecast_state"] in ("current", "unavailable", "stale")
    print("[PASS] live Newcastle Beach with dated sample and explicit forecast state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
