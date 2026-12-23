#!/usr/bin/env python3
"""Check signed readings and a single unpaged well download."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

BODY = (Path(__file__).parents[1] / "tests/fixtures/well.csv").read_text()
WELL = "X99/9999"


def fixtures():
    reference, rows, omitted = cli.parse(BODY, WELL, date(2025, 10, 30))
    assert reference.endswith("0.75m below MP") and not omitted
    assert [r["level_m"] for r in rows] == [0.12, 0, -1.1, -1.23]
    assert rows[-1]["date"] == "2024-02-29" and rows[-1]["stale"]
    assert rows[0]["age_days"] == 45 and not rows[0]["stale"]
    assert rows[1]["date"] == rows[0]["date"] and rows[1]["measurement_type"] == "Manual"
    with patch.object(cli.nzfetch, "fetch_text", return_value=BODY) as fetch:
        data = cli.lookup([WELL.lower(), "--limit", "2"])
        assert data["meta"]["total"] == 4 and data["meta"]["returned"] == 2
        assert data["meta"]["limited"] and not data["meta"]["partial"]
        assert data["meta"]["latest_data"] == "2025-09-15"
        assert fetch.call_args.args[0].endswith("/downloadwelldata/X99_9999")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture, dates, methods and signs")
    data = cli.lookup(["M35/2960", "--limit", "1"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        row, = data["results"]
        assert row["date"] == data["meta"]["latest_data"] and isinstance(row["level_m"], float)
        assert not data["meta"]["partial"]
        print("[PASS] live water level download")
